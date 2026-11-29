#!/usr/bin/env python3
"""Serve one key-holding inference gateway or a keyless controller bridge."""
import argparse
from hashlib import sha256
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import socket
from socketserver import ThreadingMixIn
import ssl
import stat
import sys
from time import monotonic_ns
from threading import BoundedSemaphore

ROUTE = '/v1/chat/completions'
MODEL = 'deepseek-flash'
REQUEST_LIMIT = 256 * 1024
REPLY_LIMIT = 128 * 1024
IO_TIMEOUT = 12
UPSTREAM_TIMEOUT = 25
FIELDS = {'model', 'messages', 'stream', 'tools', 'tool_choice', 'max_tokens',
          'temperature', 'top_p', 'presence_penalty', 'frequency_penalty', 'stop', 'response_format'}
ROLES = {'system', 'user', 'assistant', 'tool'}


class Reject(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


def strict_json(body):
    def object_fields(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('duplicate JSON field')
        return result

    def invalid_constant(_):
        raise ValueError('invalid JSON constant')

    return json.loads(body.decode('utf-8'), object_pairs_hook=object_fields, parse_constant=invalid_constant)


def normalize(body, output_limit):
    try:
        value = strict_json(body)
        if not isinstance(value, dict) or value.keys() - FIELDS:
            raise ValueError('unsupported request field')
        if value.get('model') != MODEL or type(value.get('stream', False)) is not bool:
            raise ValueError('model or stream unsupported')
        messages = value.get('messages')
        if not isinstance(messages, list) or not 0 < len(messages) <= 128:
            raise ValueError('invalid message count')
        for message in messages:
            if (not isinstance(message, dict) or message.get('role') not in ROLES
                    or not isinstance(message.get('content'), (str, type(None)))):
                raise ValueError('unsupported message')
        tools = value.get('tools', [])
        if not isinstance(tools, list) or len(tools) > 32 or any(
                not isinstance(tool, dict) or tool.get('type') != 'function'
                or not isinstance(tool.get('function'), dict) for tool in tools):
            raise ValueError('unsupported tools')
        tokens = value.get('max_tokens', output_limit)
        if type(tokens) is not int or not 1 <= tokens <= output_limit:
            raise ValueError('invalid token budget')
        value.update(max_tokens=tokens, stream=value.get('stream',False), thinking={'type': 'disabled'})
        encoded = json_bytes(value)
    except (ValueError, TypeError, RecursionError):
        raise Reject(400, 'invalid or unsupported inference request') from None
    if len(encoded) > REQUEST_LIMIT:
        raise Reject(413, 'request too large')
    return encoded


def exchange(conn, path, body, token=None, *, method='POST'):
    headers = {'Content-Type': 'application/json', 'Connection': 'close', 'Accept': 'application/json'}
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    try:
        conn.request(method, path, body=body, headers=headers)
        with conn.getresponse() as response:
            status = response.status
            if status != 200:
                return status, b''
            if response.getheader('Content-Type', '').split(';', 1)[0].strip().lower() != 'application/json':
                raise Reject(502, 'invalid service response')
            data = response.read(REPLY_LIMIT + 1)
            if len(data) > REPLY_LIMIT or response.length not in (None, 0):
                raise Reject(502, 'invalid service response')
            return status, data
    except (OSError, http.client.HTTPException, ValueError) as error:
        if isinstance(error, Reject):
            raise
        raise Reject(502, 'inference service unavailable') from None
    finally:
        conn.close()


def provider_host():
    host = os.environ.get('CXF_PROVIDER_HOST')
    if host is None:
        config = Path(__file__).resolve().parents[1] / '.cxf-launcher/provider-host'
        try:
            host = config.read_text(encoding='ascii').strip()
        except FileNotFoundError:
            raise ValueError('set CXF_PROVIDER_HOST on the key-holding machine') from None
    host = host.lower()
    if sha256(host.encode()).hexdigest() != '1233de6f87663d165230a9e8afc10e487e6da40c4f962c1e9e4b1ed4cef2fc14':
        raise ValueError('unapproved provider hostname')
    return host


class Upstream:
    decode_frame = staticmethod(strict_json)

    def __init__(self, key, output_limit, mock_port):
        self.key = key
        self.output_limit = output_limit
        self.mock_port = mock_port
        self.host = None if mock_port else provider_host()
        self.context = ssl.create_default_context()

    def prepare(self, body):
        body = normalize(body, self.output_limit)
        if self.key.encode() in body:
            raise Reject(400, 'invalid inference request')
        if self.mock_port:
            conn = http.client.HTTPConnection('127.0.0.1', self.mock_port, timeout=UPSTREAM_TIMEOUT)
        else:
            conn = http.client.HTTPSConnection(self.host, 443, context=self.context,
                                               timeout=UPSTREAM_TIMEOUT)
        return conn, body

    def stream(self, body):
        from gateway_sse import relay
        conn, body = self.prepare(body)
        return relay(conn, '/chat/completions', body, self.decode_frame, self.key)

    def __call__(self, body):
        conn, body = self.prepare(body)
        status, data = exchange(conn, '/chat/completions', body, self.key)
        if status == 429:
            raise Reject(429, 'upstream rate limit')
        if status != 200:
            raise Reject(502, 'upstream rejected the request')
        try:
            decoded = strict_json(data)
            if not isinstance(decoded, dict) or not isinstance(decoded.get('choices'), list) or not decoded['choices']:
                raise ValueError('invalid choices')
            if self.key.encode() in data or self.key.encode() in json_bytes(decoded):
                raise ValueError('credential in response')
        except (ValueError, TypeError, RecursionError):
            raise Reject(502, 'invalid inference response') from None
        return data


def proxy_connect(sock, address, port):
    """Open one fixed IPv4 target through a local no-auth SOCKS5 daemon."""
    def read(size):
        data = bytearray()
        while len(data) < size:
            part = sock.recv(size - len(data))
            if not part:
                raise ConnectionError('incomplete SOCKS5 reply')
            data.extend(part)
        return data

    sock.sendall(b'\x05\x01\x00')
    if read(2) != b'\x05\x00':
        raise ConnectionError('local SOCKS5 proxy rejected negotiation')
    sock.sendall(b'\x05\x01\x00\x01' + IPv4Address(address).packed + port.to_bytes(2, 'big'))
    reply = read(4)
    if reply[:3] != b'\x05\x00\x00':
        raise ConnectionError('local SOCKS5 proxy could not connect')
    if reply[3] == 3:
        length = read(1)[0]
    else:
        length = {1: 4, 4: 16}.get(reply[3], 0)
    if not length:
        raise ConnectionError('invalid SOCKS5 address')
    read(length + 2)


class PrivateHTTPS(http.client.HTTPSConnection):
    def __init__(self, address, port, name, context, socks5_port):
        super().__init__(name, port, timeout=UPSTREAM_TIMEOUT + IO_TIMEOUT, context=context)
        self.address = address
        self.socks5_port = socks5_port

    def connect(self):
        target = ('127.0.0.1', self.socks5_port) if self.socks5_port else (self.address, self.port)
        with socket.create_connection(target, timeout=IO_TIMEOUT) as raw:
            if self.socks5_port:
                proxy_connect(raw, self.address, self.port)
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        names = self.sock.getpeercert().get('subjectAltName', ())
        if not any(kind in ('DNS', 'IP Address') and name.lower() == self.host.lower() for kind, name in names):
            self.close()
            raise ssl.SSLCertVerificationError('missing matching SAN')
        self.sock.settimeout(self.timeout)


class Bridge:
    def __init__(self, args, *, clock=monotonic_ns):
        self.address, self.port, self.name = str(args.gateway), args.gateway_port, args.server_name
        self.socks5_port = args.socks5_port
        self.review_command = None
        self.review_observer = None
        self.review_clock = clock
        self.reviewer = None
        resident = getattr(args, 'review_resident', False)
        slots = getattr(args, 'review_slots', 1)
        budget = getattr(args, 'review_kv_budget', 'per-slot')
        if budget not in ('shared','per-slot') or (budget == 'shared' and slots != 2):
            raise ValueError('shared KV budget requires two resident slots')
        if slots not in (1, 2) or (slots == 2 and not resident):
            raise ValueError('two review slots require a resident reviewer')
        if resident and not args.review_model:
            raise ValueError('resident review requires a local model')
        if args.review_model:
            if not args.review_backend:
                raise ValueError('review backend required')
            binary = args.review_binary or Path(__file__).resolve().parents[1]/'build'/(
                'draftctl-shared' if budget == 'shared' else 'draftctl-dual' if slots == 2 else 'draftctl-resident' if resident else 'draftctl')
            self.review_command = [str(binary.resolve()), '--model', str(args.review_model.resolve()),
                                   '--backend', str(args.review_backend.resolve()), '--gpu-layers', '99',
                                   '--threads', '4', '--review-sse', args.review_policy]
        self.context = ssl.create_default_context(cafile=str(args.ca))
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(args.cert, args.key)
        if slots == 2:
            from gateway_review_slots import TwoSessionReviewer
            if budget == 'shared':
                self.review_command.append('--review-shared-kv')
            self.reviewer = TwoSessionReviewer(self.review_command, clock)
        elif resident:
            from gateway_sse import ResidentReviewer
            self.reviewer = ResidentReviewer(self.review_command, clock)

    def close(self):
        if self.reviewer:
            self.reviewer.close()

    def stream(self, body):
        from gateway_sse import review_stream
        if not self.review_command:
            raise Reject(400, 'controller has no local reviewer')
        conn = PrivateHTTPS(self.address, self.port, self.name, self.context, self.socks5_port)
        if self.reviewer:
            return self.reviewer.stream(conn, ROUTE, body, strict_json, self.review_observer)
        return review_stream(conn, ROUTE, body, strict_json, self.review_command, self.review_observer, self.review_clock)

    def health(self):
        conn = PrivateHTTPS(self.address, self.port, self.name, self.context, self.socks5_port)
        status, data = exchange(conn, '/health', None, method='GET')
        if status != 200 or data != json_bytes({'gateway': 'ready', 'model': MODEL}):
            raise Reject(502, 'gateway health check failed')
        return data

    def __call__(self, body):
        conn = PrivateHTTPS(self.address, self.port, self.name, self.context, self.socks5_port)
        status, data = exchange(conn, ROUTE, body)
        if status != 200:
            raise Reject(status if status in (400, 413, 429, 503) else 502, 'gateway rejected the request')
        return data


class Handler(BaseHTTPRequestHandler):
    post_route = ROUTE

    def log_message(self, *_):
        pass

    def handle_expect_100(self):
        self.result(417, json_bytes({'error': 'expectation unsupported'}))
        return False

    def result(self, status, body):
        self.close_connection = True
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != '/health':
            self.result(404, b'{}')
            return
        if not self.server.tls and (self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']
                                    or 'Origin' in self.headers):
            self.result(400, b'{}')
            return
        try:
            body = (json_bytes({'gateway': 'ready', 'model': MODEL}) if self.server.tls
                    else self.server.forward.health())
            self.result(200, body)
        except Reject as error:
            self.result(error.status, json_bytes({'error': 'gateway unavailable'}))

    def do_POST(self):
        self.close_connection = True
        try:
            if self.path != self.post_route:
                raise Reject(404, 'route unavailable')
            if any(k in self.headers for k in ('Transfer-Encoding', 'Content-Encoding', 'Authorization',
                                                'Proxy-Authorization', 'Origin', 'Expect')):
                raise Reject(400, 'unsupported request header')
            if not self.server.tls:
                port = self.server.server_port
                if self.headers.get_all('Host') != [f'127.0.0.1:{port}']:
                    raise Reject(400, 'unexpected local host')
            if self.headers.get_content_type() != 'application/json':
                raise Reject(415, 'JSON required')
            lengths = self.headers.get_all('Content-Length', [])
            if len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,8}', lengths[0]):
                raise Reject(400, 'one valid content length required')
            size = int(lengths[0])
            if not 0 < size <= REQUEST_LIMIT:
                raise Reject(413, 'request too large')
            body = self.rfile.read(size)
            if len(body) != size:
                raise Reject(400, 'incomplete request')
            try:
                value = strict_json(body)
            except (ValueError, RecursionError):
                raise Reject(400, 'invalid request') from None
            if isinstance(value, dict) and value.get('stream') is True:
                self.send_stream(body)
            else:
                self.result(200, self.server.forward(body))
        except Reject as error:
            self.result(error.status, json_bytes({'error': str(error)}))


    def send_stream(self, body):
        from contextlib import closing
        from gateway_sse import ReviewerBusy
        started = False
        try:
            with closing(self.server.forward.stream(body)) as stream:
                for frame in stream:
                    if not started:
                        self.send_response(200)
                        self.send_header('Content-Type', 'text/event-stream')
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        started = True
                    self.wfile.write(frame)
                    self.wfile.flush()
        except ReviewerBusy as error:
            raise Reject(503, str(error)) from None
        except Reject:
            raise
        except (OSError, ValueError, TypeError, RecursionError, http.client.HTTPException, EOFError):
            # Once headers have gone out, incomplete SSE is itself the error signal.
            if not started:
                raise Reject(502, 'incomplete inference stream') from None


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, bind, forward, tls=None, allow=(), handler=Handler):
        self.tls, self.allow, self.forward = tls, frozenset(allow), forward
        self.slots = BoundedSemaphore(8)
        super().__init__(bind, handler)

    def server_close(self):
        try:
            super().server_close()
        finally:
            if isinstance(self.forward, Bridge):
                self.forward.close()

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            request.settimeout(IO_TIMEOUT)
            if self.tls:
                request = self.tls.wrap_socket(request, server_side=True)
                # Both certificate chain and exact leaf pin must pass before parsing HTTP.
                if sha256(request.getpeercert(binary_form=True)).hexdigest() not in self.allow:
                    print('gateway: unapproved client certificate', file=sys.stderr, flush=True)
                    return
            self.finish_request(request, address)
        except (OSError, ValueError):
            pass
        finally:
            self.shutdown_request(request)
            self.slots.release()


def credential(args):
    if args.key_stdin:
        raw = sys.stdin.buffer.read(257)
    else:
        with args.key_file.open('rb') as handle:
            info = os.fstat(handle.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077):
                raise ValueError('key file must be a private regular file owned by the gateway user')
            raw = handle.read(257)
    raw = raw.rstrip(b'\r\n')
    if not re.fullmatch(rb'[!-~]{16,256}', raw):
        raise ValueError('invalid provider credential')
    return raw.decode('ascii')


def tls_credentials(parser):
    for name in ('ca', 'cert', 'key'):
        parser.add_argument('--' + name, type=Path, required=True)


def port(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError('expected TCP port 1–65535')
    return number


def listener_port(value):
    return 0 if value == '0' else port(value)


def pin(text):
    if not re.fullmatch(r'[0-9a-fA-F]{64}', text):
        raise argparse.ArgumentTypeError('expected SHA-256 certificate fingerprint in hex')
    return text.lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    serve = modes.add_parser('serve')
    serve.add_argument('--listen', type=IPv4Address, default='127.0.0.1')
    serve.add_argument('--port', type=listener_port, default=17445)
    serve.add_argument('--allow-client-sha256', type=pin, action='append', required=True)
    serve.add_argument('--max-tokens', type=int, choices=range(1, 4097), default=512, metavar='1–4096')
    serve.add_argument('--mock-upstream-port', type=port)
    source = serve.add_mutually_exclusive_group(required=True)
    source.add_argument('--key-stdin', action='store_true')
    source.add_argument('--key-file', type=Path)
    tls_credentials(serve)
    bridge = modes.add_parser('bridge')
    bridge.add_argument('--port', type=listener_port, default=17446)
    bridge.add_argument('--review-binary', type=Path)
    bridge.add_argument('--review-kv-budget', choices=('per-slot','shared'), default='per-slot')
    bridge.add_argument('--review-slots', type=int, choices=(1,2), default=1)
    bridge.add_argument('--review-resident', action='store_true')
    bridge.add_argument('--review-model', type=Path)
    bridge.add_argument('--review-backend', type=Path)
    bridge.add_argument('--review-policy', choices=['adaptive','wait-all','overlap'], default='adaptive')
    bridge.add_argument('--gateway', type=IPv4Address, required=True)
    bridge.add_argument('--gateway-port', type=port, default=7445)
    bridge.add_argument('--server-name', required=True)
    bridge.add_argument('--socks5-port', type=port, help='optional SOCKS5 proxy port on 127.0.0.1')
    tls_credentials(bridge)
    args = parser.parse_args()
    try:
        if args.mode == 'serve':
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_verify_locations(cafile=str(args.ca))
            context.load_cert_chain(args.cert, args.key)
            context.verify_mode = ssl.CERT_REQUIRED
            forward = Upstream(credential(args), args.max_tokens, args.mock_upstream_port)
            server = Server((str(args.listen), args.port), forward, context, args.allow_client_sha256)
        else:
            server = Server(('127.0.0.1', args.port), Bridge(args))
        with server:
            address = f' {server.server_port}' if args.port == 0 else ''
            print(f'{args.mode} ready{address}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as error:
        print(f'gateway startup failed ({type(error).__name__})', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
