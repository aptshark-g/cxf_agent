"""Bounded Chat Completions deltas for the key holder and keyless review bridge."""
from contextlib import closing, ExitStack
import json
from threading import Lock
from time import monotonic, monotonic_ns

LIMIT = 128 * 1024
PROVIDER_LIMIT = 1024 * 1024
TEXT_LIMIT = 8192
MAX_CALLS = 8


def require(condition):
    if not condition:
        raise ValueError('invalid or incomplete inference stream')


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


def event(delta, finish=None):
    return b'data: ' + encode({'choices':[{'index':0, 'delta':delta, 'finish_reason':finish}]}) + b'\n\n'


DONE = b'data: [DONE]\n\n'


def payloads(response, limit=LIMIT):
    size = 0
    parts = []
    deadline = monotonic() + 90
    while monotonic() < deadline:
        line = response.readline(32769)
        size += len(line)
        require(size <= limit and len(line) <= 32768 and line.endswith(b'\n'))
        line = line.rstrip(b'\n').removesuffix(b'\r')
        if not line:
            if parts:
                yield b'\n'.join(parts)
                parts.clear()
        elif line.startswith(b'data:'):
            parts.append(line[5:].removeprefix(b' '))
        else:
            require(line.startswith(b':') or line == b'event: message')
    raise TimeoutError('stream deadline exceeded')


def tool_parts(calls, changes):
    require(isinstance(changes, list) and 0 < len(changes) <= MAX_CALLS)
    for change in changes:
        require(isinstance(change, dict) and set(change) <= {'index','id','type','function'})
        i = change.get('index')
        require(type(i) is int and 0 <= i < MAX_CALLS)
        if i not in calls:
            calls[i] = {'type':'function', 'id':'', 'function':{'name':'', 'arguments':''}}
        dest = calls[i]
        require(change.get('type', 'function') == 'function')
        if 'id' in change:
            require(isinstance(change['id'],str))
            dest['id'] += change['id']
        func = change.get('function', {})
        require(isinstance(func,dict) and set(func) <= {'name','arguments'})
        for field, fragment in func.items():
            require(isinstance(fragment,str))
            dest['function'][field] += fragment
        require(len(dest['id'].encode()) <= 256 and len(dest['function']['name'].encode()) < 64
                and len(dest['function']['arguments'].encode()) <= 1024)


def chunks(response, loads, secret=None, *, limit=LIMIT):
    """Only content is provisional. Release the tool batch after finish plus DONE."""
    calls, finish, size, pending = {}, None, 0, ''
    for payload in payloads(response, limit):
        if payload == b'[DONE]':
            require(finish in ('stop','tool_calls'))
            if calls:
                require(finish == 'tool_calls' and set(calls) == set(range(len(calls))))
                batch = [calls[i] for i in range(len(calls))]
                ids = set()
                for call in batch:
                    f = call['function']
                    args = loads(f['arguments'].encode())
                    require(f['name'] and call['id'] and call['id'] not in ids
                            and isinstance(args,dict) and set(args) == {'args'} and isinstance(args['args'],str))
                    ids.add(call['id'])
                    if secret:
                        require(all(secret not in value for value in (call['id'], f['name'],
                                                                       f['arguments'], args['args'])))
                yield 'tools', batch
            else:
                require(finish == 'stop' and size)
                if pending:
                    yield 'text', pending
            return
        frame = loads(payload)
        require(isinstance(frame,dict) and 'error' not in frame)
        choices = frame.get('choices')
        require(isinstance(choices,list) and len(choices) <= 1)
        if not choices:
            continue
        item = choices[0]
        require(isinstance(item,dict) and type(item.get('index')) is int and item['index'] == 0 and not finish)
        d = item.get('delta')
        require(isinstance(d,dict) and d.get('role','assistant') == 'assistant' and 'function_call' not in d)
        if d.get('tool_calls') is not None:
            tool_parts(calls, d['tool_calls'])
        piece = d.get('content')
        if piece is not None:
            require(isinstance(piece,str) and '\0' not in piece)
            size += len(piece.encode())
            require(size <= TEXT_LIMIT)
            # Keep any trailing prefix of the credential until the next delta disambiguates it.
            available = pending + piece
            hold = 0
            if secret:
                require(secret not in available)
                for n in range(1,min(len(secret),len(available)+1)):
                    if available.endswith(secret[:n]):
                        hold = n
            pending = available[len(available)-hold:]
            if len(available) > hold:
                yield 'text', available[:len(available)-hold]
        finish = item.get('finish_reason')
        require(finish in (None,'tool_calls','stop'))


def connect_stream(conn, path, body, key=None):
    headers = {'Content-Type':'application/json','Accept':'text/event-stream','Connection':'close'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    conn.request('POST', path, body=body, headers=headers)
    response = conn.getresponse()
    if response.status != 200 or response.headers.get_content_type() != 'text/event-stream':
        response.close()
        raise ValueError('upstream stream unavailable')
    return response


def relay(conn, path, body, loads, key):
    with closing(conn), connect_stream(conn,path,body,key) as response:
        finish = 'stop'
        for kind, value in chunks(response,loads,key,limit=PROVIDER_LIMIT):
            if kind == 'text':
                yield event({'content':value})
            else:
                finish = 'tool_calls'
                yield event({'tool_calls':[dict(index=i, **call) for i,call in enumerate(value)]})
        yield event({},finish) + DONE


def review_stream(conn, path, body, loads, command, observe=None, clock=monotonic_ns):
    """Controller-side only. The C model may prefill, but never sees tool arguments."""
    from native_review_process import native
    with closing(conn), native(command,clock) as (worker,receive):
        deadline = monotonic() + 90
        _, ready = receive(deadline)
        require(ready and ready.get('event') == 'ready' and 'review-sse' in ready['features'])
        yield from review_turn(conn,path,body,loads,worker,receive,deadline,observe)


class ReviewerBusy(Exception):
    pass


class ResidentReviewer:
    """One engine per bridge. Only an acknowledged empty session may be reused."""
    def __init__(self, command, clock):
        self.command = command + ['--review-resident']
        self.clock = clock
        self.lock = Lock()
        self.owner = ExitStack()
        self.pair = None
        self.closed = False
        self.loads = 0
        self.start()

    def start(self):
        from native_review_process import native
        with ExitStack() as pending:
            pair = pending.enter_context(native(self.command, self.clock))
            _, ready = pair[1](monotonic() + 90)
            require(ready and ready.get('event') == 'ready' and 'resident-abort-v1' in ready['features'])
            self.owner = pending.pop_all()
            self.pair = pair
            self.loads += 1

    def close(self):
        with self.lock:
            self.closed = True
            self.owner.close()
            self.pair = None

    def stream(self, conn, path, body, loads, observe):
        with closing(conn):
            if not self.lock.acquire(blocking=False):
                raise ReviewerBusy('local reviewer busy')
            clean = False
            def idle():
                nonlocal clean
                clean = True
            try:
                require(not self.closed)
                if not self.pair or self.pair[0].poll() is not None:
                    self.owner.close()
                    self.start()
                yield from review_turn(conn, path, body, loads, *self.pair, monotonic()+90, observe,
                                       resident=True, on_idle=idle)
            finally:
                try:
                    if not clean:
                        self.pair = None
                        self.owner.close()
                finally:
                    self.lock.release()


def cancel_turn(worker, receive, on_idle):
    worker.stdin.write(b'data: [CXF_ABORT]\n\n')
    worker.stdin.flush()
    deadline = monotonic() + 10
    while True:
        _, row = receive(deadline)
        if row == {'event':'aborted'}:
            break
        require(row and row.get('event') == 'drafted')
    _, row = receive(deadline)
    require(row == {'event':'idle'})
    on_idle()


def review_turn(conn, path, body, loads, worker, receive, deadline, observe, *, resident=False,
                on_terminal=None, on_idle=None):
    if resident:
        worker.stdin.write(b'BEGIN\n')
        worker.stdin.flush()
    try:
        with connect_stream(conn,path,body) as response:
            calls = None
            for kind, value in chunks(response,loads):
                if kind == 'tools':
                    calls = value
                else:
                    worker.stdin.write(event({'content':value}))
                    worker.stdin.flush()
    except Exception:
        if on_idle:
            cancel_turn(worker, receive, on_idle)
        raise
    if calls:
        if on_idle:
            cancel_turn(worker, receive, on_idle)
        else:
            worker.stdin.close()
        yield event({'tool_calls':calls},'tool_calls') + DONE
        return
    if on_terminal:
        on_terminal()
    worker.stdin.write(event({},'stop') + DONE)
    worker.stdin.flush()
    if not resident:
        worker.stdin.close()
    frames = review_output(worker, receive, deadline, observe, resident, on_idle)
    for frame in frames:
        try:
            yield frame
        except GeneratorExit:
            if on_idle:
                for _ in frames:
                    pass
            raise


def review_output(worker, receive, deadline, observe, resident, on_idle):
    reply_bytes = 0
    while True:
        instant, row = receive(deadline)
        require(isinstance(row,dict))
        if observe:
            observe(instant,row)
        kind = row.get('event')
        if kind == 'token':
            reply_bytes += len(row['text'].encode())
            require(reply_bytes <= TEXT_LIMIT)
            yield event({'content':row['text']})
        elif kind == 'done':
            break
        else:
            require(kind in ('cloud_complete','drafted','first_profile'))
    if resident:
        _, idle = receive(deadline)
        require(idle == {'event':'idle'})
        if on_idle:
            on_idle()
    else:
        require(worker.wait(timeout=max(.1,deadline-monotonic())) == 0)
    require(reply_bytes > 0)
    yield event({},'stop') + DONE
