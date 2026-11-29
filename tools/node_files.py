"""Window-scoped file operations. A source worker retains checked, immutable read snapshots."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

from inference_gateway import Reject, Server, json_bytes, listener_port, pin, strict_json, tls_credentials
from linux_worker import private_dir
from operation_receipt import CAPACITY, OperationHandler, connect, tls

ROUTE = '/v1/node-files'
POLICY = 'node-files/v1'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def task_id(task):
    return isinstance(task, str) and re.fullmatch(r'[0-9a-f]{32}-[1-9][0-9]{0,9}', task)


def leaf(name):
    return (isinstance(name, str) and 0 < len(name.encode()) <= 160 and name.isprintable()
            and not name.startswith('.') and not any(c in name for c in '/\\:'))


def operation(task, action, name):
    return sha(json_bytes([task, action, name]))


class Book:
    def __init__(self, directory, binding):
        self.path = private_dir(directory) / 'node-receipts.sqlite3'
        with closing(connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS binding(id INTEGER PRIMARY KEY CHECK(id=1), value BLOB)')
            db.execute('INSERT OR IGNORE INTO binding VALUES(1,?)', (json_bytes(binding),))
            if db.execute('SELECT value FROM binding').fetchone()[0] != json_bytes(binding):
                raise ValueError('receipt directory belongs to a different deployment')
            db.execute('''CREATE TABLE IF NOT EXISTS ops(op TEXT PRIMARY KEY,task TEXT NOT NULL,
                       status TEXT NOT NULL,receipt BLOB NOT NULL,snapshot BLOB)''')
            db.execute('CREATE INDEX IF NOT EXISTS by_task ON ops(task)')

    def begin(self, task, action, name, node, policy, *, stop_on_unknown=False):
        op = operation(task, action, name)
        row = dict(task=task, op=op, action=action, path=name, node=node, policy=policy, status='unknown')
        with closing(connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT receipt FROM ops WHERE op=?', (op,)).fetchone()
            if old:
                return False, json.loads(old[0])
            if stop_on_unknown:
                pending = db.execute("SELECT receipt FROM ops WHERE status='unknown' LIMIT 1").fetchone()
                if pending:
                    raise RuntimeError('未决操作，先 /receipts '+json.loads(pending[0])['task'])
            if db.execute('SELECT count(*) FROM ops').fetchone()[0] >= CAPACITY:
                raise ValueError('receipt ledger full')
            db.execute('INSERT INTO ops VALUES(?,?,?,?,NULL)', (op, task, 'unknown', json_bytes(row)))
        return True, row

    def finish(self, row, snapshot=None):
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE ops SET status=?,receipt=?,snapshot=? WHERE op=? AND status='unknown'",
                       (row['status'], json_bytes(row), snapshot, row['op']))
        return row

    def lookup(self, op, *, snapshot=False):
        with closing(connect(self.path)) as db:
            row = db.execute('SELECT receipt,snapshot FROM ops WHERE op=?', (op,)).fetchone()
        if not row:
            return {'op': op, 'status': 'not_found'}
        receipt = json.loads(row[0])
        if snapshot and row[1] is not None:
            receipt['content'] = bytes(row[1]).decode()
        return receipt

    def history(self, task=None):
        with closing(connect(self.path)) as db:
            if task is None:
                last = db.execute('SELECT task FROM ops ORDER BY rowid DESC LIMIT 1').fetchone()
                if not last:
                    return []
                task = last[0]
            return [json.loads(r[0]) for r in db.execute('SELECT receipt FROM ops WHERE task=? ORDER BY rowid', (task,))]


class Source:
    def __init__(self, args):
        self.root = args.root.resolve(strict=True)
        self.executor = args.executor.resolve(strict=True)
        self.allowed = set(args.allow_file)
        if not self.allowed or len(self.allowed) > 32 or not all(map(leaf, self.allowed)):
            raise ValueError('grant 1–32 plain filenames')
        for asset in (args.state, self.executor, args.cert, args.key, args.ca):
            asset = asset.resolve(strict=True)
            if self.root == asset or self.root in asset.parents:
                raise ValueError('keep worker assets outside the source root')
        stat = self.root.stat()
        self.root_id = (stat.st_dev, stat.st_ino)
        binding = [POLICY, 'windows', str(self.root), self.root_id, sorted(self.allowed), args.allow_client_sha256]
        self.policy = sha(json_bytes(binding))
        self.book = Book(args.state, binding)

    def invoke(self, req):
        if not isinstance(req, dict):
            raise Reject(400, 'invalid request')
        action = req.get('action')
        if action in ('id','fetch'):
            op = req.get('op')
            if set(req) != {'action','op'} or not isinstance(op, str) or not re.fullmatch('[0-9a-f]{64}',op):
                raise Reject(400, 'invalid lookup')
            return self.book.lookup(op, snapshot=action=='fetch')
        if set(req) != {'action','task','path'} or not task_id(req['task']):
            raise Reject(400,'invalid dispatch')
        task, name = req['task'], req['path']
        if not ((action == 'list' and name == '.') or (action == 'read' and leaf(name) and name in self.allowed)):
            raise Reject(403,'outside source grant')
        if action == 'read':
            prior = self.book.lookup(operation(task,'list','.'))
            if prior['status'] != 'confirmed' or name not in prior['files']:
                raise Reject(409,'requires confirmed listing for this task')
        new,row = self.book.begin(task,action,name,'windows',self.policy)
        if not new:
            return row
        st = self.root.stat()
        if (st.st_dev,st.st_ino) != self.root_id:
            raise RuntimeError('source root changed')
        cmd = [str(self.executor),str(self.root)] + (['--list'] if action=='list' else [])
        r = subprocess.run(cmd,input=name.encode(),capture_output=True,env={},timeout=5)
        if r.returncode == 1:
            return self.book.finish(dict(row,status='refused',reason='file policy'))
        if r.returncode:
            return row
        try:
            text = r.stdout.decode()
        except UnicodeDecodeError:
            return self.book.finish(dict(row,status='refused',reason='UTF-8 required'))
        if action == 'list':
            names = [s[2:] for s in text.split('\n') if s.startswith('f ') and s[2:] in self.allowed]
            return self.book.finish(dict(row,status='confirmed',files=names))
        header, sep, content = r.stdout.partition(b'\n')
        if not sep or not header.endswith(b' next=-1') or len(content)>4096:
            return self.book.finish(dict(row,status='refused',reason='requires complete text up to 4096 bytes'))
        return self.book.finish(dict(row,status='confirmed',sha256=sha(content),bytes=len(content)),content)

    def __call__(self, body):
        try:
            return json_bytes(self.invoke(strict_json(body)))
        except Reject:
            raise
        except (ValueError,TypeError):
            raise Reject(400,'invalid request') from None
        except (RuntimeError,OSError,sqlite3.Error,subprocess.SubprocessError):
            raise Reject(503,'operation unconfirmed') from None


class Handler(OperationHandler):
    post_route = ROUTE


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for field in ('state','root','executor'):
        p.add_argument('--'+field, type=Path, required=True)
    p.add_argument('--allow-file', action='append', required=True)
    p.add_argument('--allow-client-sha256',type=pin,required=True)
    p.add_argument('--listen',default='127.0.0.1')
    p.add_argument('--port',type=listener_port,default=0)
    tls_credentials(p)
    args=p.parse_args()
    os.umask(0o077)
    source = Source(args)
    with Server((args.listen,args.port),source,tls(args,True),[args.allow_client_sha256],handler=Handler) as server:
        print('node files ready',server.server_port,source.policy,flush=True)
        server.serve_forever()
