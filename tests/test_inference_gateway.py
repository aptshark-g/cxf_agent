#!/usr/bin/env python3
"""Exercise cxf through real client bridges and a simulated inference provider."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
from threading import Thread

from test_linux_worker import certificates, run

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from inference_gateway import MODEL, ROUTE, REQUEST_LIMIT, REPLY_LIMIT, proxy_connect
from run_inference_gateway import DEMO_REPLY

FAKE = '-'.join(('fake', 'model', 'fixture', 'credential'))
TASK = {'model': MODEL, 'messages': [{'role': 'user', 'content': 'Fixture'}]}


def fingerprint(cert):
    return sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()


def request(port, value=None, context=None, headers=None, path=ROUTE, timeout=5):
    cls = http.client.HTTPSConnection if context else http.client.HTTPConnection
    conn = cls('127.0.0.1', port, timeout=timeout, **({'context': context} if context else {}))
    try:
        body = json.dumps(TASK if value is None else value)
        conn.request('POST', path, body, headers or {'Content-Type': 'application/json'})
        with conn.getresponse() as resp:
            return resp.status, resp.read()
    finally:
        conn.close()


@contextmanager
def daemon(work, name, *args, key=None):
    process = subprocess.Popen([sys.executable, str(ROOT/'tools/inference_gateway.py'), name,
                                '--port', '0', *args], cwd=work, env={}, text=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        if key is not None:
            process.stdin.write(key + '\n')
        process.stdin.close()
        process.stdin = None
        readable, _, _ = select.select([process.stdout], [], [], 15)
        line = process.stdout.readline().split() if readable else []
        assert len(line) == 3 and line[:2] == [name, 'ready'], line
        yield int(line[2])
    finally:
        process.terminate()
        _, stderr = process.communicate(timeout=5)
        assert FAKE not in stderr
        assert 'Traceback' not in stderr, stderr


def creds(name):
    return ('--ca', 'ca.pem', '--cert', name + '.pem', '--key', name + '.key')


def cli(work, port, egress):
    env = {'CXF_LLM_URL': f'http://127.0.0.1:{port}{ROUTE}', 'CXF_LLM_MODEL': MODEL}
    return run([ROOT/'build/agentctl', '--config', work/'empty.json', '--root', work,
                '--model-scope', 'cloud', '--cloud-egress', egress],
               cwd=work, env=env, input='Fixture text only.\n', text=True)


def suite(work):
    certificates(work)
    (work/'empty.json').write_text('{}')
    (work/'ext').write_text('basicConstraints=CA:FALSE\nextendedKeyUsage=clientAuth\n')
    run(['openssl', 'req', '-new', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=rogue',
         '-keyout', 'rogue.key', '-out', 'rogue.csr'], cwd=work, check=True)
    run(['openssl', 'x509', '-req', '-in', 'rogue.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key',
         '-CAcreateserial', '-days', '2', '-extfile', 'ext', '-out', 'rogue.pem'], cwd=work, check=True)
    calls = []
    choices = {'choices': [{'message': {'role': 'assistant', 'content': 'gateway fixture reply'},
                            'finish_reason': 'stop'}]}

    class Provider(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            calls.append((self.path, self.headers.get('Authorization'), body))
            prompt = body['messages'][-1]['content']
            code, payload = 200, json.dumps(choices).encode()
            if prompt == 'leak':
                payload = json.dumps({'choices': [{'text': FAKE}]}).encode().replace(b'fake', b'\\u0066ake')
            if prompt == 'oversize':
                payload = b'x' * (REPLY_LIMIT + 1)
            if prompt == 'redirect':
                code, payload = 302, FAKE.encode()
            if prompt == 'limited':
                code, payload = 429, FAKE.encode()
            self.send_response(code)
            self.send_header('Location', '/should-never-follow')
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with HTTPServer(('127.0.0.1', 0), Provider) as provider, ExitStack() as stack:
        thread = Thread(target=provider.serve_forever, daemon=True)
        thread.start()
        stack.callback(provider.shutdown)
        gateway = stack.enter_context(daemon(work, 'serve', *creds('server'),
            '--allow-client-sha256', fingerprint(work/'controller.pem'),
            '--allow-client-sha256', fingerprint(work/'other.pem'), '--max-tokens', '32',
            '--mock-upstream-port', str(provider.server_port), '--key-stdin', key=FAKE))

        def bridge(name, san='worker.example.com'):
            return stack.enter_context(daemon(work, 'bridge', *creds(name), '--gateway', '127.0.0.1',
                '--gateway-port', str(gateway), '--server-name', san))

        def health(port):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            try:
                conn.request('GET', '/health')
                with conn.getresponse() as response:
                    return response.status, json.loads(response.read())
            finally:
                conn.close()

        first, second = bridge('controller'), bridge('other')
        assert health(first) == (200, {'gateway':'ready', 'model':MODEL})
        assert not calls
        for port in (first, second):
            result = cli(work, port, 'task')
            assert result.returncode == 0 and 'gateway fixture reply' in result.stdout, result.stderr
        assert len(calls) == 2 and all(path == '/chat/completions' and auth == 'Bearer ' + FAKE
                                      for path, auth, _ in calls)
        assert all(body['max_tokens'] == 32 and body['thinking'] == {'type':'disabled'}
                   and body['stream'] is False for _, _, body in calls)
        assert cli(work, first, 'deny').returncode != 0 and len(calls) == 2
        print('PASS two real keyless agentctl sessions and default cloud-egress denial', flush=True)

        same_ca = bridge('rogue')
        wrong_san = bridge('controller', 'wrong.example.com')
        assert health(same_ca)[0] == health(wrong_san)[0] == 502
        assert len(calls) == 2
        assert request(same_ca)[0] == request(wrong_san)[0] == 502
        no_cert = ssl.create_default_context(cafile=str(work/'ca.pem'))
        no_cert.check_hostname = False  # Isolate the client-certificate check in this probe.
        try:
            request(gateway, context=no_cert)
        except (ssl.SSLError, ConnectionError, http.client.HTTPException):
            pass
        else:
            raise AssertionError('gateway accepted a device without client certificate')
        assert len(calls) == 2
        print('PASS unauthorized CA-signed device, missing cert and wrong server SAN rejected before upstream', flush=True)

        for diff in ({'model':'other-model'}, {'stream':True}, {'max_tokens':33},
                     {'tools':[{'type':'deepseek_web_search'}]}, {'url':'arbitrary'},
                     {'messages':[{'role':'user','content':[{'type':'image_url'}]}]}):
            assert request(first, dict(TASK, **diff))[0] == 400
        h = {'Content-Type':'application/json', 'Authorization':'placeholder'}
        assert request(first, headers=h)[0] == 400
        assert request(first, path='/not-a-proxy')[0] == 404
        assert request(first, dict(TASK, messages=[{'role':'user','content':'x'*REQUEST_LIMIT}]))[0] == 413
        assert len(calls) == 2
        for case, expected in (('leak',502), ('redirect',502), ('oversize',502), ('limited',429)):
            status, payload = request(first, dict(TASK, messages=[{'role':'user','content':case}]))
            assert status == expected and FAKE.encode() not in payload
        assert len(calls) == 6 and all(path == '/chat/completions' for path, _, _ in calls)
        print('PASS request and response bounds, upstream errors, no redirects or secret echo', flush=True)


def local_launcher(work):
    launch = [str(ROOT / 'cxf.sh'), 'gateway']
    env = dict(os.environ, TMPDIR=str(work), CXF_LLM_KEY=FAKE,
               CXF_LLM_URL='http://127.0.0.1:1/v1/chat/completions', CXF_CONFIG='absent.json')

    def stopped(output):
        match = re.search(r'网关 (\d+)，bridge (\d+)', output)
        assert match, output
        for port in map(int, match.groups()):
            with socket.socket() as client:
                client.settimeout(1)
                assert client.connect_ex(('127.0.0.1', port)) != 0
        assert not list(work.glob('cxf-gateway-*'))

    result = run([*launch, '--demo'], cwd=work, env=env, input='Check the demo.\n/quit\n', text=True)
    assert result.returncode == 0 and DEMO_REPLY in result.stdout, result.stderr
    stopped(result.stdout)

    with subprocess.Popen([*launch, '--demo'], cwd=work, env=env, text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            readable, _, _ = select.select([process.stdout], [], [], 15)
            line = process.stdout.readline() if readable else ''
            assert '模拟上游' in line
            process.terminate()
            output, stderr = process.communicate(timeout=8)
            assert process.returncode == 128 + signal.SIGTERM, stderr
            stopped(line + output)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=8)

    unsafe = work / 'unsafe.secret'
    unsafe.write_text(FAKE)
    unsafe.chmod(0o644)
    result = run([*launch, '--key-file', str(unsafe)], cwd=work, env=env, input='', text=True)
    assert result.returncode == 1 and 'serve 未能启动' in result.stderr
    assert FAKE not in result.stderr and not list(work.glob('cxf-gateway-*'))
    print('PASS one-command demo, config isolation, normal/signal cleanup and invalid key file', flush=True)


def socks5_negotiation():
    def handshake(server, reply):
        with server.makefile('rb') as stream:
            assert stream.read(3) == b'\x05\x01\x00'
            server.sendall(b'\x05\x00')
            target = stream.read(10)
            for byte in reply:
                server.sendall(bytes([byte]))
        server.shutdown(socket.SHUT_WR)
        return target

    replies = (
        (b'\x05\x00\x00\x01' + b'\x00' * 6, True),
        (b'\x05\x00\x00\x03\x01a\x00\x00', True),
        (b'\x05\x00\x00\x04' + b'\x00' * 18, True),
        (b'\x05\x05\x00\x01', False),
        (b'\x05\x00\x00\x01\x00', False),
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        for reply, valid in replies:
            client, server = socket.socketpair()
            with client, server:
                client.settimeout(3)
                server.settimeout(3)
                seen = pool.submit(handshake, server, reply)
                try:
                    proxy_connect(client, '192.0.2.15', 7445)
                except ConnectionError:
                    assert not valid
                else:
                    assert valid
                assert seen.result(timeout=3) == b'\x05\x01\x00\x01\xc0\x00\x02\x0f\x1d\x15'
    print('PASS SOCKS5 numeric target and fragmented, rejected or incomplete replies', flush=True)


def remote_suite(work):
    parser = argparse.ArgumentParser(description='Check a remote gateway attached to a dedicated mock provider.')
    parser.add_argument('--remote', type=IPv4Address, required=True, metavar='IPV4')
    parser.add_argument('--gateway-port', type=int, default=7445)
    parser.add_argument('--socks5-port', type=int)
    parser.add_argument('--server-name', required=True)
    for field in ('ca', 'cert', 'key', 'unapproved-cert', 'unapproved-key'):
        parser.add_argument('--' + field, type=Path, required=True)
    parser.add_argument('--expect', required=True, help='mock reply marker')
    args = parser.parse_args()
    (work/'empty.json').write_text('{}\n')
    route = ['--gateway', str(args.remote), '--gateway-port', str(args.gateway_port),
             '--ca', args.ca.resolve(strict=True)]
    if args.socks5_port is not None:
        route.extend(('--socks5-port', str(args.socks5_port)))

    def bridge(cert, key, name):
        return daemon(work, 'bridge', *route, '--server-name', name,
                      '--cert', cert.resolve(strict=True), '--key', key.resolve(strict=True))

    with bridge(args.cert, args.key, args.server_name) as port:
        result = cli(work, port, 'task')
        assert result.returncode == 0 and args.expect in result.stdout, result.stderr
        print('PASS authorized keyless agentctl reached the remote mock', flush=True)
    with bridge(args.unapproved_cert, args.unapproved_key, args.server_name) as port:
        assert request(port, timeout=30)[0] == 502
        print('PASS remote gateway refused the unapproved client certificate', flush=True)
    with bridge(args.cert, args.key, 'unmatched.test.invalid') as port:
        assert request(port, timeout=30)[0] == 502
        print('PASS remote bridge refused a mismatched gateway certificate name', flush=True)


if __name__ == '__main__':
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='cxf-inference-gateway-') as directory:
        if len(sys.argv) > 1:
            remote_suite(Path(directory))
        else:
            socks5_negotiation()
            suite(Path(directory))
            local_launcher(Path(directory))
