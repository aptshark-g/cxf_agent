#!/usr/bin/env python3
"""Run one synthetic DeepSeek stream live and replay it through both C review modes."""
import argparse
import base64
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path
import ssl
import subprocess
from threading import Thread
import time

from test_cloud_draft_review import MODES, ROOT, file_sha, measure, rpc, summarized

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from inference_gateway import provider_host

MODEL = 'deepseek-flash'
SYNTHETIC = (
    'Write exactly eight short English bullets for a fictional warehouse handover, 14 to 20 words each. '
    'Each bullet records neutral inventory or packing facts about blue cups. State that each crate holds '
    '12 cups and introduce one inconsistency near the end by saying two such crates hold 30. '
    'Do not explain the inconsistency. Start immediately with the first bullet. No user information.'
)


def live(settings, key):
    command = [str(settings.draftctl.resolve()), '--model', str(settings.model), '--backend', str(settings.backend),
               '--threads', str(settings.threads), '--gpu-layers', str(settings.gpu_layers), '--review-sse', 'overlap']
    events, trace = [], []
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as worker:
        hello = json.loads(worker.stdout.readline())
        assert 'review-sse' in hello['features']

        def collect():
            for line in worker.stdout:
                events.append((time.monotonic_ns(), json.loads(line)))

        output = Thread(target=collect, daemon=True)
        output.start()
        body = json.dumps({
            'model': MODEL, 'stream': True, 'thinking': {'type': 'disabled'},
            'temperature': 0, 'max_tokens': 384, 'messages': [{'role': 'user', 'content': SYNTHETIC}],
        }).encode()
        connection = http.client.HTTPSConnection(provider_host(), context=ssl.create_default_context(), timeout=40)
        start = time.monotonic_ns()
        try:
            connection.request('POST', '/chat/completions', body=body,
                               headers={'Content-Type': 'application/json', 'Accept': 'text/event-stream',
                                        'Authorization': 'Bearer ' + key})
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f'DeepSeek returned HTTP {response.status}')
            if not response.getheader('Content-Type', '').lower().startswith('text/event-stream'):
                raise RuntimeError('DeepSeek response was not an SSE stream')
            done = False
            total = 0
            while True:
                line = response.readline(32769)
                received = time.monotonic_ns() - start
                total += len(line)
                if not line or len(line) > 32768 or total > 131072 or received > 90_000_000_000:
                    raise RuntimeError('DeepSeek SSE incomplete or outside capture bounds')
                trace.append([received, base64.b64encode(line).decode()])
                worker.stdin.write(line)
                worker.stdin.flush()
                if done and not line.strip():
                    break
                if line.strip() == b'data: [DONE]':
                    done = True
        finally:
            connection.close()
            worker.stdin.close()
        if worker.wait(timeout=20) or output.join(timeout=5) or output.is_alive():
            raise RuntimeError('C review process did not complete')
    first = next(t for t, event in events if event['event'] == 'token')
    finished, done = events[-1]
    assert done['event'] == 'done' and first >= start + trace[-1][0]
    output_ids = [event['id'] for _, event in events if event['event'] == 'token']
    assert rpc.digest(output_ids) == done['output_sha256']
    return dict(provider='DeepSeek', requested_model=MODEL, trace=trace,
                model_sha256=file_sha(settings.model), binary_sha256=file_sha(settings.draftctl),
                engine=hello['engine'],
                live=dict(source_duration_ns=trace[-1][0], first_token_ns=first - start,
                          after_end_ns=first - start - trace[-1][0], review_done_ns=finished - start,
                          input_sha256=done['input_sha256'], output_ids=output_ids, commit=done,
                          drafts=[event for _, event in events if event['event'] == 'drafted']))


def replay_trace(trace):
    start = time.monotonic_ns()
    for offset, frame in trace:
        delay = (start + offset - time.monotonic_ns()) / 1e9
        if delay > 0:
            time.sleep(delay)
        yield base64.b64decode(frame, validate=True)


def replay(settings, capture):
    assert capture['provider'] == 'DeepSeek' and capture['requested_model'] == MODEL
    assert capture['model_sha256'] == file_sha(settings.model)
    assert capture['binary_sha256'] == file_sha(settings.draftctl)
    rows = []
    report = dict(provider=capture['provider'], requested_model=MODEL, pairs=settings.pairs, rows=rows,
                  trace_sha256=hashlib.sha256(settings.capture.read_bytes()).hexdigest(),
                  capture_lines=len(capture['trace']), capture_duration_ns=capture['trace'][-1][0],
                  sources_sha256={str(Path(__file__).resolve().relative_to(ROOT)): file_sha(Path(__file__).resolve())},
                  live=capture['live'])
    expected = (capture['live']['input_sha256'], capture['live']['output_ids'])
    for case in range(settings.pairs + 1):
        order = MODES if case % 2 == 0 else MODES[::-1]
        pair = [measure(settings, mode, replay_trace(capture['trace']), 0) for mode in order]
        matches = all((r['input_sha256'], r['output_ids']) == expected for r in pair)
        rows.extend(dict(r, profile='deepseek-replay', case=case, warmup=case == 0, matches=matches) for r in pair)
        report['summary'] = summarized(rows)
        settings.output.write_text(json.dumps(report,indent=2) + '\n')
        print('deepseek replay', case, 'matched' if matches else 'TOKEN MISMATCH', flush=True)
    if not all(row['matches'] for row in rows):
        raise RuntimeError('replay token mismatch; raw data retained')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('capture', 'replay'))
    rpc.model_arguments(parser)
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--draftctl', type=Path, default=ROOT / 'build/draftctl')
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--pairs', type=int, default=20)
    settings = parser.parse_args()
    if not 1 <= settings.pairs <= 100:
        parser.error('expected 1–100 pairs')
    if settings.mode == 'capture':
        if settings.capture.exists():
            parser.error('choose a new capture path')
        credential = getpass.getpass('DeepSeek API credential (hidden): ')
        if not credential or '\n' in credential or '\r' in credential:
            parser.error('expected a valid DeepSeek credential')
        os.umask(0o077)
        data = live(settings, credential)
        with settings.capture.open('x') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
        print('PASS: live DeepSeek SSE and C overlap review,', len(data['trace']), 'SSE lines')
    else:
        if settings.output is None or settings.output.exists():
            parser.error('choose a new --output path')
        replay(settings, json.loads(settings.capture.read_text()))


if __name__ == '__main__':
    main()
