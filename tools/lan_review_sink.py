"""Receive a versioned LAN body and drive a ready native draftctl session."""
import json
from pathlib import Path
import threading
import time

from lan_review import BodyView
from resident_checkpoint import receive, send
from windows_summary import wire, hex_id

PREFIX = 'Review this quoted warehouse handover for factual inconsistencies. Give one short finding.\n<DRAFT>\n'
SUFFIX = '\n</DRAFT>\nFinding:'
BATCH_BYTES = 96


def write_input(proc, request):
    proc.stdin.write(wire(request) + b'\n')
    proc.stdin.flush()


def review(ctrl, body, proc, observe, directory, op, mode, *, request=None, budget=32, token=None):
    if not hex_id(op, 64) or mode not in ('wait-all', 'stable'):
        raise ValueError('invalid review operation')
    # Exclusive reservation also fences a restarted controller from submitting again.
    with (Path(directory) / (op + '.jsonl')).open('x', encoding='utf-8') as journal:
        def record(event, **data):
            journal.write(json.dumps(dict(event=event, **data), ensure_ascii=False) + '\n')
            journal.flush()

        record('claimed', op=op, policy=mode, prefix=PREFIX, suffix=SUFFIX, request=request, budget=budget)
        deadline = time.monotonic() + 150
        write_input(proc, dict(op='begin', prefill='stable'))
        if observe(deadline)[1] != {'event': 'begun'}:
            raise ValueError('engine did not begin')
        view = BodyView(op)
        stop = threading.Event()
        active = threading.Event()
        beats, errors = [], []
        def renew():
            try:
                while not stop.is_set():
                    if not active.wait(.05):
                        continue
                    before = time.monotonic_ns()
                    ack = ctrl.exchange(dict(action='heartbeat', op=op))
                    end = time.monotonic_ns()
                    beats.append(dict(start_ns=before, end_ns=end, status=ack.get('status')))
                    if ack != dict(op=op, status='renewed'):
                        raise ConnectionError('lease expired')
                    stop.wait(.25)
            except Exception as exc:
                errors.append(exc)
        watcher = threading.Thread(target=renew)
        watcher.start()
        sent_bytes = 0
        submitted = []
        try:
            start = time.monotonic_ns()
            send(body.sock, request if request is not None else dict(action='body', op=op))
            if request is not None:
                if receive(body.sock) != dict(type='accepted',op=op):
                    raise ValueError('operation already claimed or unavailable')
                active.set()
            while not view.complete:
                frame = receive(body.sock)
                seen = time.monotonic_ns()
                view.accept(frame)
                if view.complete:
                    end = seen
                    break
                active.set()
                record('received', version=view.version, text=frame['text'])
                if mode == 'stable' and view.size - sent_bytes >= BATCH_BYTES:
                    text = PREFIX + view.text
                    write_input(proc, dict(op='draft', text=text, revision=view.version, stable_chars=len(text)))
                    submitted.append(view.version)
                    record('draft_input', version=view.version)
                    sent_bytes = view.size
            version = view.version + 1
            if errors:
                raise errors[0]
            record('commit_input', version=version, body_version=view.version)
            write_input(proc, dict(op='commit', text=PREFIX+view.text+SUFFIX, revision=version, max_tokens=budget))
            ids, pieces, drafted = [], [], []
            while True:
                at, event = observe(deadline)
                if not event:
                    raise EOFError('engine closed')
                kind = event['event']
                if kind == 'drafted':
                    drafted.append((at, event))
                elif kind == 'token':
                    if not ids:
                        first = at
                    ids.append(event['id'])
                    pieces.append(event['text'])
                    if token:
                        token(event['text'])
                elif kind == 'done':
                    done = at
                    break
                else:
                    raise ValueError('unexpected native event: ' + kind)
            if not ids or [e['revision'] for _, e in drafted] != submitted:
                raise ValueError('missing native output or draft')
            record('confirmed', version=version, input_sha256=event['input_sha256'], ids=ids, text=''.join(pieces))
        except (ConnectionError, EOFError, OSError):
            record('unknown', version=view.version)
            raise
        finally:
            stop.set()
            watcher.join()
        if errors:
            raise errors[0]
        during = [(b['end_ns']-b['start_ns'])/1e6 for b in beats if b['end_ns'] <= end]
        if not during and request is None:
            raise ValueError('no renewal witnessed during body')
        return dict(mode=mode, answer=''.join(pieces), first_ms=(first-start)/1e6, after_end_ms=(first-end)/1e6,
                    task_ms=(done-start)/1e6, input_sha256=event['input_sha256'], ids=ids,
                    output_sha256=event['output_sha256'], prompt_tokens=event['prompt_tokens'],
                    pre_end_cached=next((e['cached_tokens'] for at,e in reversed(drafted) if at<end),0),
                    pre_end_evaluated=sum(e['evaluated'] for at,e in drafted if at<end),
                    final_evaluated=event['evaluated'],
                    reused=event['reused'], early=sum(at<end and e['evaluated']>0 for at,e in drafted),
                    draft_versions=submitted, versions=view.version, body_sha256=view.digest.hexdigest(),
                    renewal_ms=during, lease_failures=sum(b['status']!='renewed' for b in beats))
