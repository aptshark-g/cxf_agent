"""Versioned, append-only body replay on one mTLS channel, leases and receipts on another."""
from contextlib import closing
from hashlib import sha256
import hmac
import http.client
import json
from pathlib import Path
import socket
import sqlite3
import sys
import threading
import time

from resident_checkpoint import context, receive, send
from windows_summary import hex_id

LEASE_NS = 2_000_000_000
MAX_BYTES = 12000
MAX_FRAMES = 4096


class BodyView:
    def __init__(self, op):
        self.op = op
        self.version = 0
        self.size = 0
        self.text = ''
        self.digest = sha256()
        self.complete = False

    def accept(self, frame):
        if self.complete or frame.get('op') != self.op or type(frame.get('version')) is not int:
            raise ValueError('unexpected body identity or terminal state')
        version = frame['version']
        if frame.get('type') == 'end':
            if not version or version != self.version or frame.get('sha256') != self.digest.hexdigest():
                raise ValueError('incomplete body')
            self.complete = True
            return
        delta = frame.get('text')
        if (frame.get('type') != 'delta' or version != self.version + 1 or version > MAX_FRAMES
                or not isinstance(delta, str) or not delta or '\x00' in delta):
            raise ValueError('invalid body version or delta')
        raw = delta.encode()
        if self.size + len(raw) > MAX_BYTES:
            raise ValueError('body too long')
        self.size += len(raw)
        self.text += delta
        self.digest.update(raw)
        self.version = version


class Source:
    def __init__(self, root, replay, model=None):
        self.root = root
        self.db = root / 'source.sqlite3'
        self.replay = replay
        self.model = model
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS ops(op TEXT PRIMARY KEY, beat INTEGER, receipt TEXT)')

    def control(self, req):
        op = req['op']
        if not hex_id(op, 64) or set(req) != {'op', 'action'}:
            raise ValueError('invalid control request')
        with closing(sqlite3.connect(self.db)) as db, db:
            if req['action'] == 'heartbeat':
                now = time.monotonic_ns()
                count = db.execute('UPDATE ops SET beat=? WHERE op=? AND beat<=? AND beat>?',
                                   (now, op, now, now-LEASE_NS)).rowcount
                return dict(op=op, status='renewed' if count else 'expired')
            if req['action'] != 'id':
                raise ValueError('unknown control action')
            row = db.execute('SELECT receipt FROM ops WHERE op=?', (op,)).fetchone()
            return json.loads(row[0]) if row and row[0] else dict(op=op, status='unknown')

    def timeline(self, req, started, metadata):
        if req['action'] == 'generate':
            from bonsai_stream import generate
            usage = metadata if 'generation_limit' in self.model else None
            yield from generate(self.model, req['prompt'], started, usage)
        elif req['action'] == 'replay':
            parent = req['parent']
            receipt = self.control(dict(action='id',op=parent))
            if receipt['status'] != 'confirmed':
                raise ValueError('original body unconfirmed')
            if 'completion_tokens' in receipt:
                metadata['completion_tokens'] = receipt['completion_tokens']
            view = BodyView(parent)
            with (self.root/(parent+'.jsonl')).open(encoding='utf-8') as f:
                for line in f:
                    frame = json.loads(line)
                    view.accept(frame)
                    yield frame['offset_ns'],frame['text']
            if view.version!=receipt['version'] or view.digest.hexdigest()!=receipt['sha256']:
                raise ValueError('source journal differs from receipt')
            yield receipt['end_ns'],None
        else:
            yield from self.replay['frames']
            yield self.replay['end_ns'],None

    def transmit(self, sock, req, fault=None):
        op = req['op']
        action = req['action']
        valid = ((action == 'body' and self.replay is not None and set(req)=={'op','action'}) or
                 (action == 'generate' and self.model and set(req)=={'op','action','prompt'} and
                  isinstance(req['prompt'],str) and 0 < len(req['prompt'].encode()) <= 4096) or
                 (action == 'replay' and self.model and set(req)=={'op','action','parent'} and hex_id(req['parent'],64)))
        if not hex_id(op, 64) or not valid:
            raise ValueError('invalid body request')
        with closing(sqlite3.connect(self.db)) as db:
            with db:
                claimed = db.execute('INSERT OR IGNORE INTO ops VALUES(?,?,NULL)',
                                     (op, time.monotonic_ns())).rowcount
            if not claimed:
                send(sock, self.control(dict(op=op, action='id')))
                return
            view = BodyView(op)
            started = time.monotonic_ns()
            if action != 'body':
                send(sock,dict(type='accepted',op=op))
            with (self.root / (op + '.jsonl')).open('x', encoding='utf-8') as journal:
                metadata = {}
                for version, (offset, delta) in enumerate(self.timeline(req,started,metadata), 1):
                    time.sleep(max(0, (started + offset - time.monotonic_ns()) / 1e9))
                    if delta is None:
                        break
                    frame = dict(op=op, version=version, type='delta', text=delta)
                    view.accept(frame)
                    send(sock, frame)
                    if action != 'body':
                        frame['offset_ns'] = offset
                    journal.write(json.dumps(frame, ensure_ascii=False) + '\n')
                    if fault == 'partial' and version == 2:
                        raise ConnectionError('injected body disconnect')
            if not view.version:
                raise ValueError('empty body')
            receipt = dict(op=op, status='confirmed', version=view.version, sha256=view.digest.hexdigest())
            if action != 'body':
                receipt.update(end_ns=offset, action=action, **metadata)
            with db:
                db.execute('UPDATE ops SET receipt=? WHERE op=?', (json.dumps(receipt), op))
            if fault == 'lost-end':
                raise ConnectionError('injected lost terminal frame')
            send(sock, dict(type='end', op=op, version=view.version, sha256=receipt['sha256']))


def channel(cfg, lane, stop, source):
    tls = context(cfg, True)
    while not stop.is_set():
        try:
            with socket.create_connection(tuple(cfg[lane]), timeout=3) as raw:
                raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                with tls.wrap_socket(raw, server_side=True) as sock:
                    if not hmac.compare_digest(sha256(sock.getpeercert(True)).hexdigest(), cfg['client_sha256']):
                        continue
                    sock.settimeout(90)
                    while not stop.is_set():
                        req = receive(sock)
                        if lane == 'control':
                            send(sock, source.control(req))
                        else:
                            source.transmit(sock, req, cfg.get('faults', {}).get(req['op']))
        except (OSError, EOFError, ValueError, KeyError, TypeError, http.client.HTTPException):
            stop.wait(.1)


def main():
    root = Path(__file__).resolve().parent
    cfg = json.loads((root / 'lan.json').read_bytes())
    for field in ('ca','cert','key'):
        cfg[field] = str(root / cfg[field])
    source = Source(root,None if 'model_service' in cfg else json.loads((root/'replay.json').read_bytes()),cfg.get('model_service'))
    stop = threading.Event()
    for lane in ('control', 'body'):
        threading.Thread(target=channel, args=(cfg, lane, stop, source), daemon=True).start()
    print('ready', flush=True)
    sys.stdin.buffer.readline()
    stop.set()


if __name__ == '__main__':
    main()
