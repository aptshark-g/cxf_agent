#!/usr/bin/env python3
"""Launch a local cxf REPL, mTLS bridge and inference gateway as one session."""
import argparse
from contextlib import ExitStack, contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import json
from pathlib import Path
import secrets
import select
import signal
import ssl
import subprocess
import sys
import tempfile
from threading import Thread

from inference_gateway import MODEL, REQUEST_LIMIT, ROUTE, json_bytes, provider_host

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = ROOT / 'tools/inference_gateway.py'
SAN = 'cxf-single-host.test'
DEMO_REPLY = '本地演示链路正常（模拟回复）'


def certificates(folder, env):
    def openssl(*args):
        subprocess.run(['openssl', *args], cwd=folder, env=env, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=cxf-local-ca', '-keyout', 'ca.key', '-out', 'ca.pem')
    for name, purpose in (('server', f'serverAuth\nsubjectAltName=DNS:{SAN}'),
                          ('client', 'clientAuth')):
        (folder / 'cert.ext').write_text(f'basicConstraints=CA:FALSE\nextendedKeyUsage={purpose}\n')
        openssl('req', '-new', '-newkey', 'rsa:2048', '-nodes', '-subj', f'/CN={name}',
                '-keyout', name + '.key', '-out', name + '.csr')
        openssl('x509', '-req', '-in', name + '.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key',
                '-CAcreateserial', '-days', '1', '-extfile', 'cert.ext', '-out', name + '.pem')
    return sha256(ssl.PEM_cert_to_DER_cert((folder / 'client.pem').read_text())).hexdigest()


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def daemon(stack, folder, env, mode, cert, *args, token=None):
    command = [sys.executable, str(GATEWAY), mode, '--port', '0', '--ca', 'ca.pem',
               '--cert', cert + '.pem', '--key', cert + '.key', *args]
    process = subprocess.Popen(command, cwd=folder, env=env, start_new_session=True,
                               stdin=subprocess.PIPE if token else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, text=True)
    stack.callback(process.stdout.close)
    stack.callback(stop, process)
    if token:
        with process.stdin as stream:
            stream.write(token)
    # A resident bridge announces readiness only after the local model has loaded.
    timeout = 95 if mode == 'bridge' and '--review-resident' in args else 10
    readable, _, _ = select.select([process.stdout], [], [], timeout)
    fields = process.stdout.readline().split() if readable else []
    if len(fields) != 3 or fields[:2] != [mode, 'ready']:
        raise RuntimeError(f'{mode} 未能启动')
    return fields[2]


def demo_provider(stack, token):
    class Demo(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            size = int(self.headers.get('Content-Length', '0'))
            if self.path != '/chat/completions' or self.headers.get('Authorization') != 'Bearer ' + token:
                self.send_error(403)
                return
            if not 0 < size <= REQUEST_LIMIT:
                self.send_error(413)
                return
            self.connection.settimeout(2)
            request = self.rfile.read(size)
            if len(request) != size:
                self.send_error(400)
                return
            body = json_bytes({'choices': [{'message': {'role': 'assistant', 'content': DEMO_REPLY},
                                            'finish_reason': 'stop'}]})
            self.send_response(200)
            if json.loads(request).get('stream') is True:
                from gateway_sse import event, DONE
                body = event({'content':DEMO_REPLY}) + event({},'stop') + DONE
                self.send_header('Content-Type', 'text/event-stream')
            else:
                self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    provider = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), Demo))
    Thread(target=provider.serve_forever, daemon=True).start()
    stack.callback(provider.shutdown)
    return str(provider.server_port)


@contextmanager
def gateway_bridge(demo, key_file, env, review_args=()):
    with tempfile.TemporaryDirectory(prefix='cxf-gateway-') as temporary, ExitStack() as stack:
        folder = Path(temporary)
        fingerprint = certificates(folder, env)
        gateway_args = ['--allow-client-sha256', fingerprint]
        token = None
        if demo:
            token = secrets.token_hex(24)
            gateway_args += ['--mock-upstream-port', demo_provider(stack, token), '--key-stdin']
        else:
            gateway_args += ['--key-file', str(key_file.absolute())]
        gateway_env = env if demo else dict(env, CXF_PROVIDER_HOST=provider_host())
        gateway = daemon(stack, folder, gateway_env, 'serve', 'server', *gateway_args, token=token)
        bridge = daemon(stack, folder, env, 'bridge', 'client', '--gateway', '127.0.0.1',
                        '--gateway-port', gateway, '--server-name', SAN, *review_args)
        yield gateway, bridge


def launch(args):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(('CXF_', 'DEEPSEEK_', 'OPENAI_', 'ANTHROPIC_'))}
    subprocess.run(['make', 'build/agentctl'], cwd=ROOT, env=env, check=True,
                   stdout=sys.stderr)
    review_args = []
    if args.review_model:
        review_args = ['--review-model', str(args.review_model.resolve()), '--review-backend',
                       str(args.review_backend.resolve()), '--review-policy', args.review_policy]
        if args.review_resident:
            review_args.extend(['--review-resident','--review-slots',str(args.review_slots),
                                '--review-kv-budget',args.review_kv_budget])
        if args.review_binary:
            review_args.extend(['--review-binary', str(args.review_binary.resolve())])
    with gateway_bridge(args.demo, args.key_file, env, review_args) as (gateway, bridge), tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        config = Path(folder) / 'agentctl.json'
        config.write_text('{}\n')
        agent_env = dict(env, CXF_LLM_URL=f'http://127.0.0.1:{bridge}{ROUTE}', CXF_LLM_MODEL=MODEL,
                         CXF_LLM_TIMEOUT_MS='45000')
        mode = '模拟上游，仅本机' if args.demo else 'DeepSeek Flash，仅授权外发任务文本'
        print(f'cxf: {mode}（网关 {gateway}，bridge {bridge}）', flush=True)
        agent = subprocess.Popen([str(ROOT / 'build/agentctl'), '--repl', '--config', str(config),
                                  '--root', str(args.root), '--model-scope', 'cloud', '--cloud-egress', 'task',
                                  *(['--sse-review'] if review_args else [])],
                                 env=agent_env)
        stack.callback(stop, agent)
        return agent.wait()


class Interrupted(Exception):
    def __init__(self, signum):
        self.signum = signum


def interrupt(signum, _):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise Interrupted(signum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo', action='store_true', help='run the mock upstream without a vendor key')
    source.add_argument('--key-file', type=Path, help='private file read by the gateway only')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--review-kv-budget', choices=('per-slot','shared'), default='per-slot')
    parser.add_argument('--review-slots', type=int, choices=(1,2), default=1)
    parser.add_argument('--review-resident', action='store_true')
    parser.add_argument('--review-binary', type=Path)
    parser.add_argument('--review-model', type=Path)
    parser.add_argument('--review-backend', type=Path)
    parser.add_argument('--review-policy', choices=['wait-all','overlap','adaptive'], default='adaptive')
    args = parser.parse_args()
    if args.review_kv_budget == 'shared' and args.review_slots != 2:
        parser.error('shared KV budget requires --review-slots 2')
    if args.review_slots == 2 and not args.review_resident:
        parser.error('--review-slots 2 requires --review-resident')
    if bool(args.review_model) != bool(args.review_backend):
        parser.error('supply both --review-model and --review-backend')
    if (args.review_resident or args.review_binary) and not args.review_model:
        parser.error('review options require --review-model and --review-backend')
    os.umask(0o077)
    signal.signal(signal.SIGINT, interrupt)
    signal.signal(signal.SIGTERM, interrupt)
    try:
        return launch(args)
    except Interrupted as stopped:
        return 128 + stopped.signum
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'cxf: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
