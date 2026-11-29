#!/usr/bin/env python3
"""Editable Qwen3 prompt prefill over one mutually authenticated TLS connection."""
import argparse
import codecs
from contextlib import suppress
from hashlib import sha256
from hmac import compare_digest
from ipaddress import ip_address
import json
from pathlib import Path
from queue import Empty, Queue
import socket
import ssl
import subprocess
import sys
from threading import Thread
import time

VERSION = 1
FRAME_LIMIT = 32 * 1024
TEXT_LIMIT = 8192
EDIT_LIMIT = 32
DRAFT_EDITS = 'draft-edits'
PROMPT_LIMIT = 2048
OUTPUT_LIMIT = 32
IO_TIMEOUT = 60
HANDSHAKE_TIMEOUT = 5
DRAFT_DELAY = .120
PAUSE_DELAY = .650
STABLE_GUARD = 8
PREFILL_QUANTUM = 64
USER_PREFIX = '<|im_start|>user\n'
ASSISTANT_SUFFIX = '<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'


class ProtocolError(ValueError):
    pass


def wire_frame(message):
    return json.dumps(message, ensure_ascii=True, separators=(',', ':')).encode() + b'\n'


def send(sock, message):
    frame = wire_frame(message)
    if len(frame) > FRAME_LIMIT:
        raise ProtocolError('frame too large')
    sock.sendall(frame)


def receive(reader):
    frame = reader.readline(FRAME_LIMIT + 1)
    if not frame:
        raise EOFError('connection closed')
    if len(frame) > FRAME_LIMIT or not frame.endswith(b'\n'):
        raise ProtocolError('invalid frame length')
    try:
        message = json.loads(frame)
    except (ValueError, RecursionError):
        raise ProtocolError('invalid JSON') from None
    if not isinstance(message, dict):
        raise ProtocolError('expected a JSON object')
    return message


def common_prefix(old, new):
    for index, (before, after) in enumerate(zip(old, new)):
        if before != after:
            return index
    return min(len(old), len(new))


def digest(ids):
    return sha256(json.dumps(ids, separators=(',', ':')).encode()).hexdigest()


def check_text(text):
    try:
        if isinstance(text, str) and len(text.encode('utf-8')) <= TEXT_LIMIT:
            return
    except UnicodeError:
        pass
    raise ProtocolError('invalid draft text')


def apply_edits(text, edits):
    if not isinstance(edits, list) or len(edits) > EDIT_LIMIT:
        raise ProtocolError('invalid edit batch')
    for edit in edits:
        if not isinstance(edit, list) or len(edit) < 2:
            raise ProtocolError('invalid edit')
        op, at = edit[:2]
        if type(at) is not int or not 0 <= at <= len(text):
            raise ProtocolError('invalid edit index')
        if op == '+' and len(edit) == 3:
            count, content = 0, edit[2]
        elif op == '-' and len(edit) == 3:
            count, content = edit[2], ''
        elif op == '=' and len(edit) == 4:
            count, content = edit[2:]
        else:
            raise ProtocolError('invalid edit')
        if op != '+' and (type(count) is not int or not 1 <= count <= len(text) - at):
            raise ProtocolError('invalid edit length')
        if op != '-':
            check_text(content)
            if not content:
                raise ProtocolError('empty edit content')
        text = text[:at] + content + text[at + count:]
        check_text(text)
    return text


def edits_between(before, after):
    if before == after:
        return []
    start = common_prefix(before, after)
    old_end, new_end = len(before), len(after)
    while old_end > start and new_end > start and before[old_end - 1] == after[new_end - 1]:
        old_end -= 1
        new_end -= 1
    count, content = old_end - start, after[start:new_end]
    if not count:
        return [['+', start, content]]
    if not content:
        return [['-', start, count]]
    return [['=', start, count, content]]


def update_fields(fields, base_revision, before):
    text = fields['text']
    delta = {key: value for key, value in fields.items() if key != 'text'}
    delta.update(base_revision=base_revision, edits=edits_between(before, text))
    # Compare actual wire escaping. A large initial paste fits best as a snapshot.
    if not delta['edits'] or len(wire_frame(delta)) < len(wire_frame(fields)):
        return delta
    return fields


class Engine:
    """One full-attention Qwen3 context. Drafts call eval only."""

    def __init__(self, model_path, threads, gpu_layers):
        import llama_cpp
        if llama_cpp.__version__ != '0.3.21':
            raise RuntimeError('expected llama-cpp-python 0.3.21')
        self.api = llama_cpp
        self.gpu_layers = gpu_layers
        self.model = llama_cpp.Llama(
            model_path=str(model_path), n_ctx=PROMPT_LIMIT + OUTPUT_LIMIT, n_batch=512,
            n_threads=threads, n_threads_batch=threads, n_gpu_layers=gpu_layers, verbose=False)
        if self.model.metadata.get('general.architecture') != 'qwen3':
            raise RuntimeError('this prototype requires a full-attention Qwen3 model')
        self.ctx = self.model._ctx.ctx
        self.memory = llama_cpp.llama_get_memory(self.ctx)
        self.vocab = llama_cpp.llama_model_get_vocab(self.model._model.model)
        self.user_prefix = self.model.tokenize(USER_PREFIX.encode(), add_bos=False, special=True)
        self.assistant_suffix = self.model.tokenize(ASSISTANT_SUFFIX.encode(), add_bos=False, special=True)

    def reset(self):
        self.api.llama_memory_clear(self.memory, False)
        self.model.reset()

    def tokenize(self, text):
        return self.user_prefix + self.model.tokenize(text.encode(), add_bos=False, special=False)

    def finish_prompt(self, draft_ids):
        return draft_ids + self.assistant_suffix

    def prefill(self, prefix, suffix):
        if prefix < self.model.n_tokens:
            if not self.api.llama_memory_seq_rm(self.memory, 0, prefix, -1):
                raise RuntimeError('engine rejected partial KV removal')
            self.model.n_tokens = prefix
        before = self.model.n_tokens
        if before != prefix:
            raise RuntimeError('invalid KV prefix length')
        if suffix:
            self.model.eval(suffix)
        return self.model.n_tokens - before

    def generate(self, limit):
        sampler = self.api.llama_sampler_init_greedy()
        decoder = codecs.getincrementaldecoder('utf-8')('replace')
        try:
            for index in range(limit):
                token = int(self.api.llama_sampler_sample(sampler, self.ctx, -1))
                eog = self.api.llama_vocab_is_eog(self.vocab, token)
                last = eog or index + 1 == limit
                piece = b'' if eog else self.model.detokenize([token])
                yield token, decoder.decode(piece, final=last)
                if last:
                    break
                self.model.eval([token])
        finally:
            self.api.llama_sampler_free(sampler)

    def info(self):
        return {'binding': self.api.__version__, 'architecture': 'qwen3',
                'batch': self.model.n_batch, 'threads': self.model.n_threads,
                'gpu_layers': self.gpu_layers,
                'model': self.model.metadata.get('general.name', 'Qwen3')}


class Session:
    def __init__(self, engine):
        self.engine = engine
        self.active = False

    def handle(self, request):
        kind = request.get('op')
        if kind == 'ping' and request.keys() == {'op'}:
            yield {'event': 'pong'}
            return
        if kind == 'begin' and not self.active and (
                request.keys() == {'op'} or request.keys() == {'op', 'prefill'}
                and request['prefill'] in ('stable', 'whole')):
            self.engine.reset()
            self.active = True
            self.stable = request.get('prefill') == 'stable'
            self.aligned = 'prefill' in request
            self.revision = 0
            self.text = ''
            self.ids = []
            self.draft_ids = None
            yield {'event': 'begun'}
            return
        if not self.active or not (kind in ('draft', 'commit') or kind == 'pause' and self.stable):
            raise ProtocolError('invalid request for the current session')
        incremental = 'edits' in request or 'base_revision' in request
        expected = {'op', 'revision'}
        expected.update(('base_revision', 'edits') if incremental else ('text',))
        final = kind == 'commit'
        bounded = kind == 'draft' and self.stable
        if final:
            expected.add('max_tokens')
        if bounded:
            expected.add('stable_chars')
        if request.keys() != expected:
            raise ProtocolError('unexpected fields')
        revision = request['revision']
        if (type(revision) is not int or not 1 <= revision <= 2**31 - 1
                or revision < self.revision or revision == self.revision and kind == 'draft'):
            raise ProtocolError('stale or conflicting revision')
        if incremental:
            base = request['base_revision']
            if type(base) is not int or base != self.revision:
                raise ProtocolError('stale or invalid base revision')
            text = apply_edits(self.text, request['edits'])
        else:
            text = request['text']
            check_text(text)
        if revision == self.revision and text != self.text:
            raise ProtocolError('stale or conflicting revision')
        boundary = request.get('stable_chars')
        if bounded and (type(boundary) is not int or not 0 <= boundary <= len(text)):
            raise ProtocolError('invalid stable character boundary')
        limit = request.get('max_tokens')
        if final and (type(limit) is not int or not 1 <= limit <= OUTPUT_LIMIT):
            raise ProtocolError('invalid generation limit')

        draft_ids = self.draft_ids
        if draft_ids is None or text != self.text:
            draft_ids = self.engine.tokenize(text)
        ids = self.engine.finish_prompt(draft_ids) if final else draft_ids
        if not ids or len(ids) > PROMPT_LIMIT:
            raise ProtocolError('prompt token limit exceeded')
        prefix = common_prefix(self.ids, ids)
        target = len(ids)
        if bounded:
            bounded_ids = self.engine.tokenize(text[:boundary]) if boundary < len(text) else ids
            stable = max(0, common_prefix(ids, bounded_ids) - STABLE_GUARD)
            stable -= stable % PREFILL_QUANTUM
            target = max(prefix, stable)
        retained = prefix
        if self.aligned and target > prefix:
            # Cached complete blocks share the same forward-pass shape in every policy.
            # Replacing or extending a partial block must start from its first position.
            retained -= retained % PREFILL_QUANTUM
        suffix = ids[retained:target]
        started = time.monotonic_ns()
        block = PREFILL_QUANTUM if self.aligned else max(1, len(suffix))
        evaluated = sum(self.engine.prefill(retained + start, suffix[start:start + block])
                        for start in range(0, max(1, len(suffix)), block))
        if evaluated != len(suffix):
            raise RuntimeError('engine evaluated an unexpected suffix length')
        stats = {'revision': revision, 'prompt_tokens': len(ids), 'reused': retained,
                 'discarded': len(self.ids) - prefix, 'evaluated': evaluated,
                 'prefill_ns': time.monotonic_ns() - started}
        if self.aligned:
            stats['cached_tokens'] = target
            stats['replayed'] = prefix - retained
        self.revision, self.text, self.ids, self.draft_ids = revision, text, ids[:target], draft_ids

        if not final:
            yield dict(event='paused' if kind == 'pause' else 'drafted', **stats)
            return
        # The assistant suffix is only present in commits. Its last token has fresh logits.
        output = []
        for token, piece in self.engine.generate(limit):
            output.append(token)
            yield {'event': 'token', 'id': token, 'text': piece}
        self.active = False
        yield dict(event='done', input_sha256=digest(ids), output_sha256=digest(output), **stats)


def serve(settings, engine=None):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=settings.ca)
    context.load_cert_chain(settings.cert, settings.key)
    peer = bytes.fromhex(settings.client_sha256)
    if len(peer) != 32:
        raise ValueError('expected a SHA-256 client certificate fingerprint')
    if engine is None:
        engine = Engine(settings.model, settings.threads, settings.gpu_layers)
    dial = getattr(settings, 'dial', None)
    if dial:
        with socket.create_connection((dial, settings.port), HANDSHAKE_TIMEOUT) as connection:
            serve_peer(connection, context, peer, engine)
        return
    with socket.create_server((settings.listen, settings.port)) as listener:
        print(f'draft worker ready {listener.getsockname()[1]}', flush=True)
        while True:
            connection, _ = listener.accept()
            with connection:
                serve_peer(connection, context, peer, engine)


def serve_peer(connection, context, peer, engine):
    session = None
    try:
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        connection.settimeout(HANDSHAKE_TIMEOUT)
        with context.wrap_socket(connection, server_side=True) as channel:
            if not compare_digest(sha256(channel.getpeercert(binary_form=True)).digest(), peer):
                return
            channel.settimeout(IO_TIMEOUT)
            send(channel, {'event': 'ready', 'version': VERSION, 'features': [DRAFT_EDITS],
                           'engine': engine.info()})
            session = Session(engine)
            with channel.makefile('rb') as reader:
                while True:
                    request = receive(reader)
                    try:
                        for response in session.handle(request):
                            send(channel, response)
                    except ProtocolError as error:
                        send(channel, {'event': 'error', 'message': str(error)})
    except (EOFError, OSError, ProtocolError):
        pass
    finally:
        if session is not None:
            engine.reset()


class Client:
    def __init__(self, settings):
        self.settings = settings

    def __enter__(self):
        context = ssl.create_default_context(cafile=self.settings.ca)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(self.settings.cert, self.settings.key)
        address = (self.settings.host, self.settings.port)
        if getattr(self.settings, 'accept', False):
            with socket.create_server(address) as listener:
                listener.settimeout(IO_TIMEOUT)
                print('waiting for Windows TCP connection', file=sys.stderr, flush=True)
                raw, _ = listener.accept()
        else:
            raw = socket.create_connection(address, timeout=HANDSHAKE_TIMEOUT)
        try:
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            raw.settimeout(HANDSHAKE_TIMEOUT)
            self.channel = context.wrap_socket(raw, server_hostname=self.settings.server_name)
            try:
                self.reader = self.channel.makefile('rb')
                cert = self.channel.getpeercert()
                # The default TLS check verifies the name. Require a matching SAN
                # type as well, including on Python builds that allow CN fallback.
                try:
                    ip_address(self.settings.server_name)
                except ValueError:
                    san_type = 'DNS'
                else:
                    san_type = 'IP Address'
                if not any(kind == san_type for kind, _ in cert.get('subjectAltName', ())):
                    raise ssl.SSLCertVerificationError('missing server SAN')
                self.channel.settimeout(HANDSHAKE_TIMEOUT)
                self.read_ready()
                self.tls_version = self.channel.version()
                self.channel.settimeout(IO_TIMEOUT)
            except BaseException:
                self.__exit__()
                raise
        except BaseException:
            raw.close()
            raise
        return self

    def __exit__(self, *_):
        self.reader.close()
        self.channel.close()

    def request(self, op, **fields):
        send(self.channel, dict(op=op, **fields))

    def read_ready(self):
        hello = self.expect('ready')
        if hello.get('version') != VERSION:
            raise ProtocolError('unsupported worker protocol version')
        self.engine = hello['engine']
        features = hello.get('features')
        self.supports_edits = isinstance(features, list) and DRAFT_EDITS in features

    def read(self):
        response = receive(self.reader)
        if response.get('event') == 'error':
            raise ProtocolError(response['message'])
        return response

    def expect(self, event):
        response = self.read()
        if response.get('event') != event:
            raise ProtocolError(f'expected {event}')
        return response

    def begin(self, *, prefill=None):
        self.request('begin', **({'prefill': prefill} if prefill else {}))
        self.expect('begun')

    def ping(self):
        self.request('ping')
        self.expect('pong')


class LocalClient(Client):
    def __enter__(self):
        p = self.settings
        command = [str(p.draftctl.resolve()), '--model', str(p.model), '--threads', str(p.threads),
                   '--gpu-layers', str(p.gpu_layers)]
        if p.backend:
            command += ['--backend', str(p.backend)]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL)
        self.reader = self.process.stdout
        try:
            self.read_ready()
        except BaseException as error:
            self.__exit__()
            if isinstance(error, EOFError):
                raise ProtocolError('native draftctl failed to start; run it directly for diagnostics') from error
            raise
        return self

    def __exit__(self, *_):
        with suppress(BrokenPipeError):
            self.process.stdin.close()
        self.reader.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def request(self, op, **fields):
        frame = wire_frame(dict(op=op, **fields))
        if len(frame) > FRAME_LIMIT:
            raise ProtocolError('frame too large')
        self.process.stdin.write(frame)
        self.process.stdin.flush()


def edit_connection(settings, requests, responses, connect):
    """Keep one acknowledged draft and coalesce unsent revisions."""
    try:
        with connect(settings) as client:
            client.begin(prefill='stable')
            status = '本地模型就绪，开始输入' if connect is LocalClient else '已连接，开始输入'
            responses.put(('status', status))
            base_revision, acknowledged = 0, ''
            while True:
                try:
                    request = requests.get(timeout=15)
                except Empty:
                    client.ping()
                    continue
                while request[0] in ('draft', 'pause'):
                    try:
                        request = requests.get_nowait()
                    except Empty:
                        break
                op, fields = request
                if op == 'close':
                    return
                payload = update_fields(fields, base_revision, acknowledged) if client.supports_edits else fields
                if op in ('draft', 'pause'):
                    client.request(op, **payload)
                    client.expect('paused' if op == 'pause' else 'drafted')
                    base_revision, acknowledged = fields['revision'], fields['text']
                    continue
                client.request(op, **payload, max_tokens=settings.max_tokens)
                while True:
                    reply = client.read()
                    if reply['event'] == 'done':
                        responses.put(('status', '生成结束，按 Esc 退出'))
                        return
                    if reply['event'] != 'token':
                        raise ProtocolError('unexpected generation reply')
                    responses.put(('token', reply['text']))
    except (OSError, EOFError, ValueError, RuntimeError, ImportError) as error:
        responses.put(('status', f'连接结束：{error}'))


class DraftSchedule:
    def __init__(self):
        self.revision = 0
        self.text = ''
        self.edit_start = None
        self.draft_at = self.pause_at = None

    def change(self, text, before_cursor, cursor, now):
        if before_cursor < len(self.text) or cursor < len(text):
            boundary = min(before_cursor, cursor)
            self.edit_start = boundary if self.edit_start is None else min(boundary, self.edit_start)
        self.revision += 1
        self.text = text
        self.draft_at, self.pause_at = now + DRAFT_DELAY, now + PAUSE_DELAY

    def ready(self, now):
        if self.pause_at is not None and now >= self.pause_at:
            self.draft_at = self.pause_at = self.edit_start = None
            return 'pause', {'revision': self.revision, 'text': self.text}
        if self.draft_at is not None and now >= self.draft_at:
            self.draft_at = None
            boundary = len(self.text) if self.edit_start is None else min(self.edit_start, len(self.text))
            return 'draft', {'revision': self.revision, 'text': self.text, 'stable_chars': boundary}
        return None

    def commit(self):
        self.draft_at = self.pause_at = self.edit_start = None
        return 'commit', {'revision': max(1, self.revision), 'text': self.text}


def editor(settings, connect=Client):
    import curses

    curses.set_escdelay(35)

    def screen(window):
        requests, responses = Queue(), Queue()
        network = Thread(target=edit_connection, args=(settings, requests, responses, connect), daemon=True)
        network.start()
        window.timeout(45)
        text, output, status = '', '', '正在连接'
        cursor = 0
        schedule = DraftSchedule()
        committed = False
        try:
            while True:
                try:
                    while True:
                        kind, value = responses.get_nowait()
                        if kind == 'token':
                            output += value
                        else:
                            status = value
                except Empty:
                    pass
                request = schedule.ready(time.monotonic())
                if request is not None:
                    requests.put(request)
                height, width = window.getmaxyx()
                window.erase()
                viewport = max(0, cursor - max(1, width // 3))
                stencil = text[viewport:cursor] + '|' + text[cursor:]
                for row, line in enumerate((status, stencil, *output.splitlines())):
                    if row + 1 >= height:
                        break
                    try:
                        window.addnstr(row, 0, line, width - 1)
                    except curses.error:
                        pass
                window.refresh()
                try:
                    key = window.get_wch()
                except curses.error:
                    continue
                if key == '\x1b':
                    return
                if committed:
                    continue
                if key in ('\n', '\r', curses.KEY_ENTER):
                    requests.put(schedule.commit())
                    committed, status = True, '正在生成'
                    continue
                before, before_cursor = text, cursor
                if key == curses.KEY_LEFT:
                    cursor = max(0, cursor - 1)
                elif key == curses.KEY_RIGHT:
                    cursor = min(len(text), cursor + 1)
                elif key in ('\b', '\x7f', curses.KEY_BACKSPACE) and cursor:
                    text, cursor = text[:cursor - 1] + text[cursor:], cursor - 1
                elif key == curses.KEY_DC:
                    text = text[:cursor] + text[cursor + 1:]
                elif isinstance(key, str) and key.isprintable():
                    inserted = text[:cursor] + key + text[cursor:]
                    if len(inserted.encode('utf-8')) <= TEXT_LIMIT:
                        text, cursor = inserted, cursor + 1
                if before != text:
                    schedule.change(text, before_cursor, cursor, time.monotonic())
        finally:
            requests.put(('close', {}))

    curses.wrapper(screen)


def client_arguments(parser):
    parser.add_argument('--host', required=True)
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--server-name', required=True)
    parser.add_argument('--accept', action='store_true',
                        help='listen for the worker TCP connection and still act as TLS client')
    for field in ('ca', 'cert', 'key'):
        parser.add_argument('--' + field, required=True)


def model_arguments(parser):
    parser.add_argument('--model', required=True, type=Path)
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--gpu-layers', type=int, default=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    worker = commands.add_parser('serve')
    direction = worker.add_mutually_exclusive_group()
    direction.add_argument('--listen', default='127.0.0.1')
    direction.add_argument('--dial', help='dial the controller while keeping the TLS server role')
    worker.add_argument('--port', type=int, required=True)
    model_arguments(worker)
    for field in ('ca', 'cert', 'key', 'client-sha256'):
        worker.add_argument('--' + field, required=True)
    edit = commands.add_parser('edit')
    client_arguments(edit)
    local = commands.add_parser('local')
    model_arguments(local)
    local.add_argument('--draftctl', type=Path,
                       default=Path(__file__).resolve().parents[1] / 'build/draftctl')
    local.add_argument('--backend', type=Path)
    for command in (edit, local):
        command.add_argument('--max-tokens', type=int, default=OUTPUT_LIMIT,
                             choices=range(1, OUTPUT_LIMIT + 1))
    settings = parser.parse_args()
    if settings.command == 'serve':
        serve(settings)
    elif settings.command == 'local':
        editor(settings, LocalClient)
    else:
        editor(settings)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyboardInterrupt) as error:
        sys.exit(str(error))
