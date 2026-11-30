"""Host-only single-prefix KV handoff with a dedicated b10938 llama.cpp slot."""
import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import struct
import sys
import subprocess
import tempfile
import time

from resident_checkpoint import context, receive, send

LIMIT = 64 * 1024 * 1024
CAPACITY = 2048
BUILD = 'f1e44dcc1'
PROFILE = 'cxf-seq-v1-b10938-f16-f16-fa-off-ctx2048'
now = time.perf_counter


def digest(path):
    h = sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def identity(model_hash, tokens):
    if not 0 < len(tokens) < CAPACITY:
        raise ValueError('prefix token count outside slot budget')
    if any(type(token) is not int or not 0 <= token < 2**31 for token in tokens):
        raise ValueError('invalid canonical token')
    raw = b''.join(struct.pack('!I', token) for token in tokens)
    return dict(profile=PROFILE, build=BUILD, gguf=model_hash, count=len(tokens),
                prefix_sha256=sha256(raw).hexdigest())


def take_image(stream, expected, dest):
    manifest = receive(stream)
    if not isinstance(manifest, dict) or set(manifest) != {'identity', 'size', 'sha256'}:
        raise ValueError('invalid image manifest')
    size = manifest['size']
    if (manifest['identity'] != expected or type(size) is not int or not 0 < size <= LIMIT
            or not isinstance(manifest['sha256'], str) or not re.fullmatch('[0-9a-f]{64}', manifest['sha256'])):
        raise ValueError('incompatible image or size')
    with dest.open('xb') as f:
        try:
            left = size
            h = sha256()
            while left:
                chunk = stream.recv(min(left, 1 << 16))
                if not chunk:
                    raise EOFError('incomplete KV image')
                f.write(chunk)
                h.update(chunk)
                left -= len(chunk)
            if h.hexdigest() != manifest['sha256']:
                raise ValueError('invalid KV payload digest')
        except BaseException:
            f.close()
            dest.unlink()
            raise
    return size


class Slot:
    def __init__(self, port, key, folder):
        self.port = port
        self.headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
        self.image = folder / 'prefix.bin'

    @contextmanager
    def response(self, route, data=None):
        with closing(http.client.HTTPConnection('127.0.0.1', self.port, timeout=120)) as conn:
            conn.request('GET' if data is None else 'POST', route,
                         None if data is None else json.dumps(data), self.headers)
            with conn.getresponse() as r:
                if r.status != 200:
                    raise RuntimeError(f'llama-server {route} returned {r.status}')
                yield r

    def call(self, route, data=None):
        with self.response(route, data) as r:
            return json.load(r)

    def tokens(self, text):
        return self.call('/tokenize', dict(content=text, add_special=True))['tokens']

    def action(self, action):
        return self.call('/slots/0?action=' + action, dict(filename=self.image.name))

    def generate(self, tokens, count):
        start = now()
        ids = []
        first = None
        with self.response('/completion', dict(prompt=tokens, id_slot=0, cache_prompt=True,
                           n_predict=count, temperature=0, stream=True, return_tokens=True)) as r:
            for line in r:
                if not line.startswith(b'data:'):
                    continue
                event = json.loads(line[5:])
                if event.get('stop'):
                    if first is None or event['truncated']:
                        raise ValueError('missing generated token or truncated prompt')
                    return dict(ids=ids, cached=event['timings']['cache_n'],
                                first_ms=(first-start)*1000, done_ms=(now()-start)*1000)
                if event.get('tokens'):
                    if first is None:
                        first = now()
                    ids.extend(event['tokens'])
        raise EOFError('missing completion frame')


@contextmanager
def engine(args, folder):
    binary = args.server.resolve(strict=True)
    model = args.model.resolve(strict=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith('LLAMA_ARG_')}
    env['LD_LIBRARY_PATH'] = str(binary.parent) + os.pathsep + env.get('LD_LIBRARY_PATH', '')
    version = subprocess.check_output([str(binary), '--version'], env=env, stderr=subprocess.STDOUT, timeout=30)
    if not re.search(rb'build 10938, commit f1e44dcc1\b', version):
        raise ValueError('expected pinned llama.cpp b10938')
    backend = 'none'
    if args.device == 'gpu':
        devices = subprocess.check_output([str(binary), '--list-devices'], env=env,
                                          stderr=subprocess.STDOUT, timeout=30)
        matches = re.findall(rb'^  ((?:Metal|MTL|CUDA)\d*):', devices, re.M | re.I)
        if not matches:
            raise ValueError('no supported Metal or CUDA device in pinned runtime')
        backend = matches[0].decode('ascii')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    key = secrets.token_hex(32)
    keyfile = folder / 'auth'
    keyfile.write_text(key + '\n')
    slot = Slot(port, key, folder)
    argv = [str(binary), '-m', str(model), '--host', '127.0.0.1', '--port', str(port),
            '--api-key-file', str(keyfile), '--slot-save-path', str(folder), '--parallel', '1',
            '--ctx-size', str(CAPACITY), '--cache-ram', '0', '-fa', 'off', '-ctk', 'f16',
            '-ctv', 'f16', '--device', backend, '-ngl', '0' if args.device == 'cpu' else '99', '-t', '4',
            '--no-webui', '--no-warmup', '-lv', '4']
    with subprocess.Popen(argv, env=env, stdout=subprocess.DEVNULL, stderr=args.engine_log) as proc:
        try:
            deadline = now() + 120
            while now() < deadline and proc.poll() is None:
                try:
                    slot.call('/props')
                    break
                except (OSError, RuntimeError):
                    time.sleep(.1)
            else:
                raise RuntimeError('dedicated llama-server failed to become ready')
            yield slot
        finally:
            proc.terminate()
            try:
                proc.wait(8)
            except subprocess.TimeoutExpired:
                proc.kill()


def send_image(stream, client_pin, manifest, image):
    if sha256(stream.getpeercert(binary_form=True)).hexdigest() != client_pin:
        raise ValueError('unauthorized peer')
    if receive(stream) != manifest['identity']:
        raise ValueError('requested prefix differs')
    send(stream, manifest)
    with image.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            stream.sendall(chunk)


def publish(args, slot, key, prefix, tls):
    slot.call('/completion', dict(prompt=prefix, id_slot=0, cache_prompt=True, n_predict=0))
    started = now()
    saved = slot.action('save')
    size = slot.image.stat().st_size
    if saved['n_saved'] != len(prefix) or not 0 < size <= LIMIT:
        raise ValueError('exported prefix or image size mismatch')
    manifest = dict(identity=key, size=size, sha256=digest(slot.image))
    exported = (now()-started)*1000
    ctx = context(tls, True)
    with socket.socket() as listener:
        listener.bind((args.host, args.port))
        listener.listen(1)
        listener.settimeout(120)
        print(json.dumps(dict(ready=listener.getsockname()[1], export_ms=exported)), flush=True)
        for number in range(1, args.transfers + 1):
            conn, _ = listener.accept()
            with conn:
                conn.settimeout(120)
                with ctx.wrap_socket(conn, server_side=True) as stream:
                    send_image(stream, tls['client_sha256'], manifest, slot.image)
            if args.transfers > 1:
                print(json.dumps(dict(sent=number, bytes=size, identity=key)), flush=True)


def canonical_request(slot, text, suffix, prefix, predict):
    full = slot.tokens(text + suffix)
    if full[:len(prefix)] != prefix or not len(prefix) < len(full) <= CAPACITY - predict:
        raise ValueError('unstable prefix boundary or suffix outside budget')
    return full


def fetch_prefix(args, slot, key, tls):
    ctx = context(tls, False)
    start = now()
    with socket.create_connection((args.host, args.port), timeout=120) as conn:
        with ctx.wrap_socket(conn, server_hostname=tls['server_name']) as stream:
            send(stream, key)
            size = take_image(stream, key, slot.image)
    received = now()
    restored = slot.action('restore')
    imported = now()
    if restored['n_restored'] != key['count']:
        raise ValueError('restored token count mismatch')
    return dict(bytes=size, receive_ms=(received-start)*1000, import_ms=(imported-received)*1000)


class ResidentPrefix:
    """One trusted host, one immutable prefix, one exclusively owned serial slot."""
    def __init__(self, args, slot, text, prefix, key, tls):
        self.args = args
        self.slot = slot
        self.text = text
        self.prefix = tuple(prefix)
        self.key = key
        self.tls = tls
        self.ready = False
        self.failed = False

    def complete(self, suffix):
        if self.failed:
            raise RuntimeError('resident slot unavailable after failed request')
        start = now()
        full = canonical_request(self.slot, self.text, suffix, list(self.prefix), self.args.predict)
        hit = self.ready
        stats = dict(bytes=0, receive_ms=0, import_ms=0)
        try:
            if not hit:
                stats = fetch_prefix(self.args, self.slot, self.key, self.tls)
                self.slot.image.unlink()
            inference_start = now()
            result = self.slot.generate(full, self.args.predict)
            if not len(self.prefix) <= result['cached'] <= len(full):
                raise ValueError('engine did not retain required prefix')
            self.ready = True
            return dict(hit=hit, transfers=int(not hit), imports=int(not hit), **stats,
                        ids=result['ids'], cached=result['cached'],
                        first_ms=(inference_start-start)*1000+result['first_ms'],
                        task_ms=(now()-start)*1000)
        except BaseException:
            self.failed = True
            raise


def resident_requests(args, slot, text, prefix, key, tls):
    resident = ResidentPrefix(args, slot, text, prefix, key, tls)
    print(json.dumps(dict(ready=True, identity=key)), flush=True)
    while True:
        line = sys.stdin.buffer.readline(65537)
        if not line:
            return
        if len(line) > 65536:
            raise ValueError('resident request exceeds 64 KiB')
        request = json.loads(line)
        if (not isinstance(request, dict) or set(request) != {'session', 'suffix'}
                or not isinstance(request['session'], str) or not 0 < len(request['session']) <= 128
                or not isinstance(request['suffix'], str)):
            raise ValueError('expected a session label and UTF-8 suffix')
        result = resident.complete(request['suffix'])
        print(json.dumps(dict(session=request['session'], **result)), flush=True)


def resume(args, slot, key, prefix, tls):
    full = canonical_request(slot, args.prefix.read_text(encoding='utf8'),
                             args.suffix.read_text(encoding='utf8'), prefix, args.predict)
    start = now()
    transfer = fetch_prefix(args, slot, key, tls)
    imported = now()
    warm = slot.generate(full, args.predict)
    if warm['cached'] != len(prefix):
        raise ValueError(f"expected {len(prefix)} cached tokens, observed {warm['cached']}")
    result = dict(identity=key, **transfer, warm=warm,
                  request_to_first_ms=(imported-start)*1000+warm['first_ms'])
    if args.verify_cold:
        slot.action('erase')
        cold = slot.generate(full, args.predict)
        result['cold'] = cold
        result['matches'] = cold['cached'] == 0 and cold['ids'] == warm['ids']
    print(json.dumps(result), flush=True)
    if result.get('matches') is False:
        raise ValueError('cold comparison failed')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('role', choices=['publish', 'resume', 'resident'])
    ap.add_argument('--server', required=True, type=Path)
    ap.add_argument('--model', required=True, type=Path)
    ap.add_argument('--prefix', required=True, type=Path)
    ap.add_argument('--suffix', type=Path)
    ap.add_argument('--tls', required=True, type=Path)
    ap.add_argument('--host', required=True)
    ap.add_argument('--port', required=True, type=int)
    ap.add_argument('--device', choices=['cpu', 'gpu'], default='cpu')
    ap.add_argument('--predict', type=int, default=8)
    ap.add_argument('--transfers', type=int, default=1, help='explicit publisher transfer limit (1..256)')
    ap.add_argument('--verify-cold', action='store_true')
    ap.add_argument('--engine-log', type=argparse.FileType('w'))
    args = ap.parse_args()
    if args.role == 'resume' and (not args.suffix or not 0 < args.predict <= 256):
        ap.error('resume needs --suffix and a generation budget of 1..256')
    if not 1 <= args.transfers <= 256 or not 1 <= args.predict <= 256:
        ap.error('transfer and generation limits are 1..256')
    def stop(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    tls = json.loads(args.tls.read_text())
    model_hash = digest(args.model)
    with tempfile.TemporaryDirectory(prefix='cxf-kv-') as tmp, engine(args, Path(tmp)) as slot:
        text = args.prefix.read_text(encoding='utf8')
        prefix = slot.tokens(text)
        key = identity(model_hash, prefix)
        if args.role == 'publish':
            publish(args, slot, key, prefix, tls)
        elif args.role == 'resident':
            resident_requests(args, slot, text, prefix, key, tls)
        else:
            resume(args, slot, key, prefix, tls)


if __name__ == '__main__':
    main()
