"""Fault witness for the scoped Windows WSL2 node worker, started only by the live test."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import threading
from types import SimpleNamespace


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('deployment', type=Path)
    p.add_argument('listen')
    p.add_argument('case', choices=['read', 'analysis', 'link-only'])
    args = p.parse_args()
    os.umask(0o077)
    base = args.deployment.resolve(strict=True)
    sys.path.insert(0, str(base/'tools'))
    from node_files import Handler, Server, Source, operation, tls

    with closing(sqlite3.connect((base/'state/node-receipts.sqlite3').as_uri()+'?mode=ro', uri=True)) as db:
        policy, node, root, _, files, cert_pin = json.loads(db.execute('SELECT value FROM binding WHERE id=1').fetchone()[0])
    if (policy, node, Path(root)) != ('node-files/v1', 'windows', base/'source'):
        raise ValueError('incompatible deployment')
    cfg = SimpleNamespace(root=Path(root), state=base/'state', executor=base/'worker-read',
                          allow_file=files, allow_client_sha256=cert_pin, ca=base.parent/'ca.pem',
                          cert=base.parent/'worker.pem', key=base.parent/'worker.key')
    source = Source(cfg)
    context = threading.local()
    journal = Path(__file__).parent/'windows-witness.jsonl'
    lock = threading.Lock()

    def emit(event, **fields):
        line = json.dumps(dict(event=event, **fields))
        with lock:
            with journal.open('a') as log:
                log.write(line+'\n')
                log.flush()
                os.fsync(log.fileno())
            print(line, flush=True)

    def audit(event, values):
        if event == 'subprocess.Popen' and values[0] == str(source.executor):
            action = 'list' if '--list' in values[1] else 'read'
            emit('executor', action=action, op=context.op)

    sys.addaudithook(audit)

    def forward(raw):
        req = json.loads(raw)
        context.action = req['action']
        context.op = req.get('op') or operation(req['task'], req['action'], req['path'])
        emit('request', action=context.action, op=context.op)
        return source(raw)

    class WitnessHandler(Handler):
        def result(self, status, body):
            if (args.case == 'read' and status == 200 and getattr(context, 'action', None) == 'read'
                    and json.loads(body)['status'] == 'confirmed'):
                row = source.book.lookup(context.op)
                if row != json.loads(body):
                    raise RuntimeError('commit differs from response')
                emit('read_committed_before_reply', op=context.op, sha256=row['sha256'])
                # No HTTP response bytes. The controller test closes its actual LAN tunnel.
                self.close_connection = True
                self.connection.settimeout(90)
                try:
                    if self.connection.recv(1):
                        raise RuntimeError('unexpected bytes while waiting for tunnel EOF')
                except (ConnectionError, socket.timeout) as exc:
                    emit('peer_close', detail=type(exc).__name__)
                else:
                    emit('peer_close', detail='EOF')
                return
            super().result(status, body)

    with Server((args.listen, 0), forward, tls(cfg, True), [cert_pin], handler=WitnessHandler) as server:
        modules = ['node_files.py', 'operation_receipt.py', 'linux_worker.py', 'inference_gateway.py', 'file_ownership.py']
        emit('ready', port=server.server_port, policy=source.policy,
             executor_sha256=hashlib.sha256(source.executor.read_bytes()).hexdigest(),
             modules={n: hashlib.sha256((base/'tools'/n).read_bytes()).hexdigest() for n in modules})
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        sys.stdin.readline()  # Stop this listener alone, including on loss of the SSH control channel.
        server.shutdown()
        thread.join()


if __name__ == '__main__':
    main()
