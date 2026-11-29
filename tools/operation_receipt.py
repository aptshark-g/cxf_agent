"""Create explicitly authorized deliverables and look up their worker-owned receipts."""
import argparse
from contextlib import closing
import hashlib
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import sqlite3
import ssl
import sys
import tempfile

from file_ownership import Owner, identity
from inference_gateway import (Handler, PrivateHTTPS, Reject, Server, exchange, json_bytes,
                               listener_port, pin, port, strict_json, tls_credentials)
from linux_worker import private_dir

ROUTE = '/v1/deliverable-operations'
POLICY = 'deliverable.create/v1'
MAX_BYTES = 32 * 1024
PAGE = 32
CAPACITY = 4096


def digest(data):
    return hashlib.sha256(data).hexdigest()


def label(value):
    return isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}', value)


def filename(value):
    # One canonical spelling also on case-insensitive macOS filesystems.
    return label(value) and value == value.lower()


def check_request(req):
    if not isinstance(req, dict):
        raise Reject(400, 'expected an operation')
    kind = req.get('action')
    if kind == 'path':
        if (req.keys() != {'action', 'path', 'after'} or not filename(req['path'])
                or type(req['after']) is not int or not 0 <= req['after'] < 2**63):
            raise Reject(400, 'invalid path lookup')
    elif kind == 'id':
        if req.keys() != {'action', 'op_id'} or not label(req['op_id']):
            raise Reject(400, 'invalid ID lookup')
    elif kind == 'create':
        if (req.keys() != {'action', 'op_id', 'task_id', 'path', 'content'}
                or not label(req['op_id']) or not label(req['task_id']) or not filename(req['path'])
                or not isinstance(req['content'], str) or len(req['content'].encode()) > MAX_BYTES):
            raise Reject(400, 'invalid create')
    else:
        raise Reject(400, 'unknown action')


def request_hash(req):
    return digest(json_bytes([req['task_id'], req['path'], req['content']]))


def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute('PRAGMA synchronous=FULL')
    db.row_factory = sqlite3.Row
    return db


def first_dispatch(directory, endpoint, req):
    """A committed controller intent is consumed even if sending fails."""
    with closing(connect(private_dir(directory) / 'dispatch.sqlite3')) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS dispatch(op_id TEXT PRIMARY KEY, target BLOB, request_hash TEXT)')
        args = (endpoint, request_hash(req))
        existing = db.execute('SELECT target,request_hash FROM dispatch WHERE op_id=?', (req['op_id'],)).fetchone()
        if existing is not None:
            if tuple(existing) != args:
                raise Reject(409, 'operation ID conflicts with stored dispatch')
            return False
        if db.execute('SELECT count(*) FROM dispatch').fetchone()[0] >= CAPACITY:
            raise Reject(507, 'controller dispatch ledger full')
        db.execute('INSERT INTO dispatch VALUES(?,?,?)', (req['op_id'], *args))
        return True


class Worker:
    def __init__(self, args, root_fd):
        self.root_fd = root_fd
        self.root = args.root.resolve(strict=True)
        self.state = private_dir(args.state)
        self.path = self.state / 'operations.sqlite3'
        self.node = args.node
        self.controller = args.allow_client_sha256
        self.allowed = frozenset(args.allow_file)
        if not label(self.node) or not all(map(filename, self.allowed)):
            raise ValueError('invalid node or allowed filename')
        root_id = identity(os.fstat(root_fd))
        if root_id != identity(self.root.stat()) or root_id[0] != self.state.stat().st_dev:
            raise ValueError('delivery and state directories must be on the same filesystem')
        for asset in (self.state, args.ca, args.key, args.cert):
            target = asset.resolve(strict=True)
            if self.root == target or self.root in target.parents or target in self.root.parents:
                raise ValueError('place delivery root apart from worker state and credentials')
        binding = json_bytes([self.node, self.controller, str(self.root), root_id])
        policy = json_bytes(dict(version=POLICY, max_bytes=MAX_BYTES, controller_sha256=self.controller,
                                 root_identity=root_id, allow_files=sorted(self.allowed)))
        self.policy_hash = digest(policy)
        with closing(connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS deployment(id INTEGER PRIMARY KEY CHECK(id=1), binding BLOB)')
            db.execute('INSERT OR IGNORE INTO deployment VALUES(1,?)', (binding,))
            if db.execute('SELECT binding FROM deployment').fetchone()[0] != binding:
                raise ValueError('ledger belongs to a different deployment')
            db.execute('CREATE TABLE IF NOT EXISTS policies(sha256 TEXT PRIMARY KEY, snapshot BLOB NOT NULL)')
            db.execute('INSERT OR IGNORE INTO policies VALUES(?,?)', (self.policy_hash, policy))
            db.execute('''CREATE TABLE IF NOT EXISTS operations(
                seq INTEGER PRIMARY KEY, op_id TEXT UNIQUE NOT NULL, path TEXT NOT NULL,
                request_hash TEXT NOT NULL, receipt BLOB NOT NULL)''')
            db.execute('CREATE INDEX IF NOT EXISTS by_path ON operations(path,seq)')

    def __call__(self, body):
        try:
            req = strict_json(body)
            check_request(req)
        except (ValueError, RecursionError) as error:
            raise Reject(400, 'invalid operation') from error
        with closing(connect(self.path)) as db:
            if req['action'] == 'path':
                rows = db.execute('SELECT seq,receipt FROM operations WHERE path=? AND seq>? ORDER BY seq LIMIT ?',
                                  (req['path'], req['after'], PAGE + 1)).fetchall()
                return json_bytes({'receipts': [json.loads(r['receipt']) for r in rows[:PAGE]],
                                   'next_after': rows[PAGE - 1]['seq'] if len(rows) > PAGE else None})
            if req['action'] == 'id':
                row = db.execute('SELECT receipt FROM operations WHERE op_id=?', (req['op_id'],)).fetchone()
                return row[0] if row else json_bytes({'op_id': req['op_id'], 'status': 'not_found'})
            return self.create(db, req)

    def create(self, db, req):
        name, op = req['path'], req['op_id']
        data = req['content'].encode()
        fingerprint = request_hash(req)
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT request_hash,receipt FROM operations WHERE op_id=?', (op,)).fetchone()
            if row:
                if row['request_hash'] != fingerprint:
                    raise Reject(409, 'operation ID conflict')
                return row['receipt']
            if name not in self.allowed:
                raise Reject(403, 'file outside worker policy')
            if db.execute('SELECT count(*) FROM operations').fetchone()[0] >= CAPACITY:
                raise Reject(507, 'worker ledger full')
            receipt = dict(op_id=op, task_id=req['task_id'], path=name, node=self.node,
                           controller_sha256=self.controller, policy_version=POLICY,
                           policy_sha256=self.policy_hash, decision='allow', status='unknown',
                           requested_sha256=digest(data), requested_bytes=len(data), change=None)
            db.execute('INSERT INTO operations(op_id,path,request_hash,receipt) VALUES(?,?,?,?)',
                       (op, name, fingerprint, json_bytes(receipt)))
        # Only the successful claimant gets past the committed intent. No crash recovery re-enters here.
        with tempfile.NamedTemporaryFile(dir=self.state, prefix=f'stage-{op}-') as staged:
            staged.write(data)
            staged.flush()
            os.fsync(staged.fileno())
            st = os.fstat(staged.fileno())
            try:
                os.link(staged.name, name, dst_dir_fd=self.root_fd, follow_symlinks=False)
            except FileExistsError:
                receipt.update(status='refused', reason='destination_exists')
            else:
                os.fsync(self.root_fd)
                with Owner('delivery-worker') as owner:
                    owner.record('keep', self.root / name, expected=st)
                receipt.update(status='confirmed', change={
                    'kind': 'created', 'before': None, 'after': {
                        'sha256': digest(data), 'bytes': st.st_size, 'dev': st.st_dev, 'ino': st.st_ino}})
        result = json_bytes(receipt)
        with db:
            db.execute('UPDATE operations SET receipt=? WHERE op_id=?', (result, op))
        return result


class OperationHandler(Handler):
    post_route = ROUTE

    def do_GET(self):
        self.result(405, b'{}')


def tls(args, server):
    if server:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(cafile=str(args.ca))
    else:
        ctx = ssl.create_default_context(cafile=str(args.ca))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(args.cert, args.key)
    return ctx


def serve(args):
    fd = os.open(args.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        worker = Worker(args, fd)
        with Server((str(args.listen), args.port), worker, tls(args, True),
                    [worker.controller], handler=OperationHandler) as server:
            print('worker ready', server.server_port, flush=True)
            server.serve_forever()
    finally:
        os.close(fd)


def run_client(args):
    if args.mode == 'write':
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('content exceeds worker limit')
        req = dict(action='create', op_id=args.op, task_id=args.task, path=args.path, content=data.decode())
    elif args.path is not None:
        req = dict(action='path', path=args.path, after=args.after)
    else:
        req = dict(action='id', op_id=args.op)
    check_request(req)
    context = tls(args, False)
    if args.mode == 'write':
        endpoint = json_bytes([args.server_name.lower(), digest(args.ca.read_bytes()), digest(args.cert.read_bytes())])
        if not first_dispatch(args.state, endpoint, req):
            req = dict(action='id', op_id=args.op)
    conn = PrivateHTTPS(args.host, args.port, args.server_name, context, None)
    try:
        status, data = exchange(conn, ROUTE, json_bytes(req))
    except Reject:
        print(json.dumps({'op_id': args.op, 'status': 'unknown', 'reason': 'reply_unavailable'}))
        return 2
    if status in (500, 502, 503, 504):
        print(json.dumps({'op_id': args.op, 'status': 'unknown', 'reason': 'worker_unavailable'}))
        return 2
    if status != 200:
        raise Reject(status, f'worker rejected request (HTTP {status})')
    result = strict_json(data)
    print(json.dumps(result, ensure_ascii=False))
    if result.get('status') in ('unknown', 'not_found'):
        return 2
    return 1 if result.get('status') == 'refused' else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    worker = modes.add_parser('serve')
    worker.add_argument('--listen', type=IPv4Address, default='127.0.0.1')
    worker.add_argument('--port', type=listener_port, default=7446)
    worker.add_argument('--allow-client-sha256', type=pin, required=True)
    worker.add_argument('--node', required=True)
    worker.add_argument('--root', type=Path, required=True)
    worker.add_argument('--state', type=Path, required=True)
    worker.add_argument('--allow-file', action='append', required=True)
    write = modes.add_parser('write')
    write.add_argument('--state', type=Path, required=True, help='private controller dispatch directory')
    write.add_argument('--op', required=True)
    write.add_argument('--task', required=True)
    write.add_argument('--path', required=True)
    trace = modes.add_parser('trace')
    by = trace.add_mutually_exclusive_group(required=True)
    by.add_argument('--op')
    by.add_argument('--path')
    trace.add_argument('--after', type=int, default=0, help='path history cursor')
    for cmd in (worker, write, trace):
        tls_credentials(cmd)
        if cmd is not worker:
            cmd.add_argument('--host', default='127.0.0.1')
            cmd.add_argument('--server-name', required=True)
            cmd.add_argument('--port', type=port, default=7446)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        return serve(args) if args.mode == 'serve' else run_client(args)
    except Reject as error:
        print(str(error), file=sys.stderr)
        return 1
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f'operation receipt: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
