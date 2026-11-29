#!/usr/bin/env python3
"""Run two native draftctl processes with live and buffered A-to-B handoffs."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from hashlib import sha256
from itertools import permutations
import json
import platform
from pathlib import Path
from queue import Queue
import socket
import ssl
import statistics
import struct
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, monotonic_ns

from test_cloud_draft_review import ROOT, chunk, file_sha, rpc
from test_linux_worker import certificates, rpc as tls_frames

POLICIES = ('wait-all', 'overlap', 'adaptive')
ORDERS = tuple(permutations(POLICIES))
TRANSPORTS = ('pipe', 'mtls')
PROMPT = ('Write 150 numbered inventory lines. Each line says that a crate contains '
          'twelve blue cups and four green plates. Start at line 001. Do not stop until line 150.')
TERMINAL = chunk({}, 'stop') + b'data: [DONE]\r\n\r\n'
HEADER = struct.Struct('!I')
FRAME_MAX = 32768
DEADLINE_S = 90
METRICS = ('source_done_ns', 'handoff_ns', 'complete_ns', 'frame_p95_ns', 'handshake_ns')


def p95(values):
    return sorted(values)[(95 * len(values) + 99) // 100 - 1]


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        if row['case']:
            groups[row['profile'], row['transport'], row['policy']].append(row)
    result = []
    for (profile, transport, policy), group in sorted(groups.items()):
        item = dict(profile=profile, transport=transport, policy=policy, samples=len(group))
        for key in METRICS:
            values = [r[key] for r in group]
            item[key[:-3] + '_p50_ns'] = statistics.median(values)
            item[key[:-3] + '_p95_ns'] = p95(values)
        item.update(reused_p50=statistics.median(r['commit']['reused'] for r in group),
                    wasted_p50=statistics.median(r['wasted'] for r in group),
                    prefill_before_source_done=sum(r['early_events'] > 0 for r in group),
                    downstream_tokens=group[0]['commit']['prompt_tokens'])
        result.append(item)
    return result


from native_review_process import native


def send_exact(stream, data):
    pending = memoryview(data)
    while pending:
        sent = stream.write(pending)
        if not sent:
            raise BrokenPipeError('native input closed')
        pending = pending[sent:]


@contextmanager
def transfer(kind, sink, tls, deadline):
    sent, delivered = [], []

    def deliver(data):
        send_exact(sink, data)
        delivered.append(monotonic_ns())

    if kind == 'pipe':
        def direct(data):
            sent.append(monotonic_ns())
            deliver(data)
        yield direct, sent, delivered, 0
        return

    client_context, server_context, pin = tls
    with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(tls_frames.time_left(deadline))

        def receive_frames():
            conn, _ = listener.accept()
            with conn:
                conn.settimeout(tls_frames.time_left(deadline))
                with server_context.wrap_socket(conn, server_side=True) as peer:
                    if sha256(peer.getpeercert(binary_form=True)).hexdigest() != pin:
                        raise ssl.SSLError('unexpected fixture peer')
                    while True:
                        size, = HEADER.unpack(tls_frames.read_exact(peer, HEADER.size, deadline))
                        if not size:
                            return
                        if size > FRAME_MAX:
                            raise ValueError('oversized benchmark frame')
                        deliver(tls_frames.read_exact(peer, size, deadline))

        started = monotonic_ns()
        with socket.create_connection(listener.getsockname(), timeout=tls_frames.time_left(deadline)) as conn:
            future = pool.submit(receive_frames)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with client_context.wrap_socket(conn, server_hostname='worker.example.com') as peer:
                handshake = monotonic_ns() - started

                def encrypted(data):
                    sent.append(monotonic_ns())
                    tls_frames.write_frame(peer, HEADER.pack(len(data)) + data, deadline)

                yield encrypted, sent, delivered, handshake
                tls_frames.write_frame(peer, HEADER.pack(0), deadline)
                future.result(timeout=tls_frames.time_left(deadline))


def contexts(directory):
    pin = certificates(directory)
    client = ssl.create_default_context(cafile=str(directory / 'ca.pem'))
    client.load_cert_chain(directory / 'controller.pem', directory / 'controller.key')
    server = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH, cafile=str(directory / 'ca.pem'))
    server.load_cert_chain(directory / 'server.pem', directory / 'server.key')
    server.verify_mode = ssl.CERT_REQUIRED
    client.minimum_version = server.minimum_version = ssl.TLSVersion.TLSv1_2
    return client, server, pin


def measure(opts, tls, profile, transport, policy, budget, *, truncated=False, token_trace=None, b_threads=None):
    command = [str(opts.draftctl), '--model', str(opts.model), '--backend', str(opts.backend)]
    source_cmd = command + ['--threads', str(opts.threads), '--gpu-layers', str(opts.a_gpu_layers),
                            '--output-limit', str(opts.source_limit)]
    sink_cmd = command + ['--threads', str(opts.threads if b_threads is None else b_threads),
                          '--gpu-layers', str(opts.gpu_layers), '--review-sse', policy]
    if token_trace:
        sink_cmd.append('--trace-review-tokens')
    deadline = monotonic() + DEADLINE_S
    with native(source_cmd) as (a, source), native(sink_cmd) as (b, sink):
        engine_a, engine_b = (get(deadline)[1] for get in (source, sink))
        assert engine_a and engine_a['event'] == 'ready' and engine_b and engine_b['event'] == 'ready'
        send_exact(a.stdin, b'{"op":"begin"}\n')
        assert source(deadline)[1] == {'event': 'begun'}
        body, tokens = [], []
        content_bytes = wire_bytes = 0
        with transfer(transport, b.stdin, tls, deadline) as (send, sent, delivered, handshake):
            def forward(data):
                nonlocal wire_bytes
                send(data)
                wire_bytes += len(data)

            request = dict(op='commit', revision=1, text=PROMPT, max_tokens=budget)
            started = monotonic_ns()
            send_exact(a.stdin, (json.dumps(request) + '\n').encode())
            while True:
                instant, event = source(deadline)
                assert event and event['event'] in ('token', 'done'), event
                if event['event'] == 'done':
                    a_done, a_commit = instant, event
                    break
                tokens.append(event['id'])
                piece = event['text']
                if piece:
                    content_bytes += len(piece.encode())
                    body.append(piece)
                    if profile != 'burst':
                        forward(chunk({'content': piece}))
            assert len(tokens) == budget and rpc.digest(tokens) == a_commit['output_sha256']
            if profile == 'burst':
                forward(chunk({'content': ''.join(body)}) + (b'' if truncated else TERMINAL))
            elif not truncated:
                forward(TERMINAL)
        b.stdin.close()
        a.stdin.close()
        assert a.wait(timeout=tls_frames.time_left(deadline)) == 0
        events = []
        while True:
            instant, event = sink(deadline)
            if event is None:
                break
            events.append((instant, event))
        code = b.wait(timeout=tls_frames.time_left(deadline))

    diagnostic = {}
    if token_trace and not truncated:
        assert events and events[-1][1]['event'] == 'token_profile'
        _, diagnostic = events.pop()
    kinds = [e['event'] for _, e in events]
    if truncated:
        assert code and 'error' in kinds and not {'cloud_complete', 'token', 'done', 'token_profile'}.intersection(kinds)
        return
    assert len(delivered) == len(sent) and started <= a_done <= delivered[-1]
    assert code == 0 and kinds.count('cloud_complete') == 1 and kinds[-1] == 'done', kinds
    end = kinds.index('cloud_complete')
    assert set(kinds[:end]) <= {'drafted'} and set(kinds[end + 1:-1]) == {'token'}
    stamps = [t for t, _ in events]
    b_ids = [e['id'] for _, e in events[end + 1:-1]]
    commit = events[-1][1]
    assert a_done <= stamps[end] <= stamps[end+1] <= stamps[-1]
    assert rpc.digest(b_ids) == commit['output_sha256']
    drafts = [e for _, e in events[:end]]
    assert policy != 'wait-all' or not drafts
    assert all(a <= d for a, d in zip(sent, delivered))
    previous = wasted = evaluated = 0
    for stage in drafts + [commit]:
        assert stage['reused'] + stage['discarded'] + stage['replayed'] == previous
        assert stage['reused'] + stage['evaluated'] == stage['cached_tokens']
        previous = stage['cached_tokens']
        wasted += stage['discarded'] + stage['replayed']
        evaluated += stage['evaluated']
    assert evaluated == commit['prompt_tokens'] + wasted
    frame_ns = [d-s for s, d in zip(sent, delivered)]
    extra = {}
    if token_trace is not None:
        extra['observer_gaps_ns'] = [right-left for left, right in zip(stamps[end+1:], stamps[end+2:])]
        extra['token_profile'] = diagnostic
    return dict(profile=profile, transport=transport, policy=policy, source_done_ns=a_done-started,
                handoff_ns=stamps[end+1]-a_done, complete_ns=stamps[-1]-started,
                frame_ns=frame_ns, frame_p95_ns=p95(frame_ns), handshake_ns=handshake,
                content_bytes=content_bytes, sse_bytes=wire_bytes, frames=len(sent),
                source_input_sha256=a_commit['input_sha256'], source_ids=tokens,
                content_sha256=sha256(''.join(body).encode()).hexdigest(),
                output_ids=b_ids, drafts=drafts, commit=commit, wasted=wasted,
                draft_prefill_ns=sum(stage['prefill_ns'] for stage in drafts),
                early_events=sum(t < a_done and e['evaluated'] > 0 for t, e in events[:end]),
                a_engine=engine_a['engine'], b_engine=engine_b['engine'], **extra)


def same_work(rows):
    return len({(r['source_input_sha256'], tuple(r['source_ids']), r['content_sha256'],
                 r['commit']['input_sha256'], tuple(r['output_ids'])) for r in rows}) == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--a-gpu-layers', type=int, default=99)
    parser.add_argument('--draftctl', type=Path, default=ROOT / 'build/draftctl')
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--profile', choices=('all', 'smoke'), default='all')
    parser.add_argument('--measured-on', type=date.fromisoformat, default=date.today())
    parser.add_argument('--output', type=Path, required=True)
    opts = parser.parse_args()
    if opts.output.exists():
        parser.error('choose an unused output file')
    profiles = {'all': {'live-short': (128, 12), 'live-long': (512, 12), 'burst': (512, 6)},
                'smoke': {'live-short': (128, 1), 'burst': (512, 1)}}[opts.profile]
    opts.source_limit = max(budget for budget, _ in profiles.values())
    sources = (Path(__file__).resolve(), ROOT / 'tools/draftctl.c', ROOT / 'tools/draft_review_sse.c',
               ROOT / 'tools/draft_review_sse.h', ROOT / 'src/llama.c', ROOT / 'Makefile',
               ROOT / 'tests/test_cloud_draft_review.py', ROOT / 'tests/test_linux_worker.py')
    rows = []
    result = dict(schema_version=1, measured_on=opts.measured_on.isoformat(), profiles=profiles,
                  machine=dict(system=platform.system(), arch=platform.machine(),
                               release=platform.release(), tls=ssl.OPENSSL_VERSION),
                  model_sha256=file_sha(opts.model), binary_sha256=file_sha(opts.draftctl),
                  sources_sha256={str(p.relative_to(ROOT)): file_sha(p) for p in sources}, rows=rows)
    with TemporaryDirectory(prefix='cxf-pipeline-fixture-') as folder:
        tls = contexts(Path(folder))
        for profile, (budget, count) in profiles.items():
            for case in range(count + 1):
                start = len(rows)
                order = ORDERS[(case-1) % len(ORDERS)]
                paths = TRANSPORTS[::1 if case % 2 else -1]
                for transport in paths:
                    for policy in order:
                        row = measure(opts, tls, profile, transport, policy, budget)
                        rows.append(dict(row, case=case))
                matched = same_work(rows[start:])
                result['summary'] = summary(rows)
                pending = opts.output.with_suffix('.tmp')
                pending.write_text(json.dumps(result, separators=(',', ':')) + '\n')
                pending.replace(opts.output)
                print(profile, case, 'matched' if matched else 'TOKEN MISMATCH', flush=True)
                if not matched:
                    raise SystemExit('token mismatch; raw sample retained')
        if opts.profile == 'smoke':
            for transport in TRANSPORTS:
                measure(opts, tls, 'live-short', transport, 'adaptive', 128, truncated=True)
            bad = subprocess.run([str(opts.draftctl), '--model', str(opts.model), '--output-limit', '1537'],
                                 capture_output=True, timeout=5)
            assert bad.returncode == 2
            result['checks'] = dict(missing_terminal=['pipe', 'mtls'], over_budget_rejected=True)
            opts.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
            print('PASS: no downstream generation after truncated streams; CLI budget bound', flush=True)


if __name__ == '__main__':
    main()
