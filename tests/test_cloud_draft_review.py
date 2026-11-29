#!/usr/bin/env python3
"""Test real draftctl SSE review and time matched paced and burst fixtures."""
import argparse
from itertools import groupby
import json
from pathlib import Path
from queue import Queue
import statistics
import subprocess
from threading import Thread
import time

from bench_native_draft import ROOT, file_sha
from test_draft_prefill import rpc

MODES = ('wait-all', 'overlap')
PROFILES = {'paced': 45, 'burst': 0}


def data_frame(data):
    return b'data: ' + json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode() + b'\r\n\r\n'


def chunk(delta, finish=None):
    return data_frame({'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]})


def fixture(case):
    """One draft and identical SSE boundaries for both timing arms."""
    body = [chunk({'role': 'assistant'}) + b': keep-alive\r\n\r\n',
            chunk({'reasoning_content': 'This metadata is excluded from the draft.'})]
    for i in range(24):
        text = (f'Memo {case:02d}/{i+1:02d}. The warehouse holds 12 blue cups in each crate. '
                'The label reads 蓝杯. A crate is sealed after counting.\n')
        if i == 23:
            text += 'The summary says that two identical crates contain 30 blue cups.\n'
        body.append(chunk({'content': text}))
    body.append(chunk({}, 'stop') + data_frame({'choices': [], 'usage': {'total_tokens': 600}})
                + b'data: [DONE]\r\n\r\n')
    return body


def measure(settings, mode, frames, gap_ms, *, expect_failure=False):
    command = [str(settings.draftctl.resolve()), '--model', str(settings.model),
               '--backend', str(settings.backend), '--threads', str(settings.threads),
               '--gpu-layers', str(settings.gpu_layers), '--review-sse', mode]
    activity = Queue()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        hello = json.loads(proc.stdout.readline())
        assert hello['event'] == 'ready' and hello['engine']['binding'] == 'cxf-libllama-b10938'
        assert 'review-sse' in hello['features']

        def produce():
            start = time.monotonic_ns()
            last_sent = None
            try:
                for i, data in enumerate(frames):
                    deadline = start + i * gap_ms * 1_000_000
                    delay = (deadline - time.monotonic_ns()) / 1e9
                    if delay > 0:
                        time.sleep(delay)
                    last_sent = time.monotonic_ns()
                    # Split each event across writes to exercise byte-wise framing.
                    middle = len(data) // 2
                    proc.stdin.write(data[:middle])
                    proc.stdin.flush()
                    proc.stdin.write(data[middle:])
                    proc.stdin.flush()
            except BrokenPipeError:
                pass
            finally:
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
                activity.put((start, last_sent))

        thread = Thread(target=produce, daemon=True)
        thread.start()
        try:
            events = []
            for line in proc.stdout:
                observed = time.monotonic_ns()
                events.append((json.loads(line), observed))
            code = proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.terminate()
            thread.join(timeout=10)
        start, last_sent = activity.get(timeout=2)
    kinds = [r['event'] for r, _ in events]
    if expect_failure:
        assert code and 'error' in kinds and 'token' not in kinds and 'done' not in kinds, kinds
        return
    assert code == 0 and kinds.count('cloud_complete') == 1 and kinds[-1] == 'done'
    boundary = kinds.index('cloud_complete')
    assert all(k == 'drafted' for k in kinds[:boundary]) and all(k == 'token' for k in kinds[boundary + 1:-1])
    ids = [r['id'] for r, _ in events[boundary + 1:-1]]
    first_ns = events[boundary + 1][1]
    done, done_ns = events[-1]
    assert ids and rpc.digest(ids) == done['output_sha256'] and last_sent <= first_ns <= done_ns
    drafts = [r for r, _ in events[:boundary]]
    assert mode != 'wait-all' or not drafts
    previous = 0
    evaluated = discarded = replayed = 0
    for stage in drafts + [done]:
        assert stage['reused'] + stage['discarded'] + stage['replayed'] == previous
        assert stage['reused'] + stage['evaluated'] == stage['cached_tokens']
        previous = stage['cached_tokens']
        evaluated += stage['evaluated']
        discarded += stage['discarded']
        replayed += stage['replayed']
    assert evaluated == done['prompt_tokens'] + discarded + replayed
    return dict(mode=mode, first_token_ns=first_ns - start, after_end_ns=first_ns - last_sent,
                source_duration_ns=last_sent - start, review_done_ns=done_ns - start,
                owner_complete_ns=events[boundary][1] - start, input_sha256=done['input_sha256'],
                output_ids=ids, drafts=drafts, commit=done, engine=hello['engine'])


def summarized(rows):
    summary = []
    for i, group in groupby(sorted((r for r in rows if not r['warmup']),
                                   key=lambda r: (r['profile'], r['mode'])),
                             key=lambda r: (r['profile'], r['mode'])):
        group = list(group)
        index95 = (95 * len(group) + 99) // 100 - 1
        row = dict(profile=i[0], mode=i[1], samples=len(group))
        for field in ('first_token_ns', 'after_end_ns', 'review_done_ns'):
            xs = sorted(r[field] for r in group)
            row[field[:-3] + '_p50_ns'] = statistics.median(xs)
            row[field[:-3] + '_p95_ns'] = xs[index95]
        row['reused_p50_tokens'] = statistics.median(r['commit']['reused'] for r in group)
        summary.append(row)
    return summary


def check_edges(settings):
    frames = fixture(0)
    negatives = {
        'eof_before_done': frames[:-1],
        'length': frames[:-1] + [chunk({}, 'length') + b'data: [DONE]\n\n'],
        'tool_call': frames[:-1] + [chunk({'tool_calls': [{'index': 0}]})],
        'invalid_json': [b'data: {\n\n'],
        'provider_error': [b'event: error\ndata: {"message":"unavailable"}\n\n'],
        'empty_output': [chunk({}, 'stop') + b'data: [DONE]\n\n'],
        'oversize_content': [chunk({'content': 'a' * 8192}), frames[-1]],
        'token_capacity': [chunk({'content': ' a' * 2200}), frames[-1]],
        'missing_stop': frames[:-1] + [b'data: [DONE]\n\n'],
    }
    for label, data in negatives.items():
        measure(settings, 'overlap', data, 0, expect_failure=True)
        print('PASS:', label, flush=True)
    baseline = measure(settings, 'wait-all', frames, 0)
    # The same content without ancillary messages must produce the same canonical input.
    clean = measure(settings, 'wait-all', frames[2:-1] + [chunk({}, 'stop') + b'data: [DONE]\n\n'], 0)
    assert (baseline['input_sha256'], baseline['output_ids']) == (clean['input_sha256'], clean['output_ids'])
    # Multi-line SSE data uses an inserted LF between fields.
    multiline = [b'data: {\ndata: "choices": [{"index":0,"delta":{"content":"A short draft."}}]}\n\n', frames[-1]]
    measure(settings, 'wait-all', multiline, 0)
    print('PASS: metadata filtering, multi-line SSE and terminal barrier', flush=True)
    return [*negatives, 'metadata_filter', 'multiline_event', 'terminal_barrier']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--draftctl', type=Path, default=ROOT / 'build/draftctl')
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--pairs', type=int, default=20)
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    settings = parser.parse_args()
    if not 1 <= settings.pairs <= 100 or settings.output.exists():
        parser.error('expected 1–100 pairs and a new output path')
    if settings.verify_only:
        settings.output.write_text(json.dumps({'cases': check_edges(settings)}, indent=2) + '\n')
        return
    source_paths = [Path(__file__).resolve(), ROOT/'tools/draftctl.c', ROOT/'tools/draft_review_sse.c',
                    ROOT/'tools/draft_review_sse.h', ROOT/'src/llama.c', ROOT/'Makefile']
    rows = []
    payload = dict(profiles=PROFILES, pairs=settings.pairs, rows=rows,
                   sources_sha256={str(p.relative_to(ROOT)): file_sha(p) for p in source_paths},
                   model_sha256=file_sha(settings.model), binary_sha256=file_sha(settings.draftctl))
    for profile, gap in PROFILES.items():
        for case in range(settings.pairs + 1):
            frames = fixture(case)
            order = MODES if case % 2 == 0 else MODES[::-1]
            pair = [measure(settings, mode, frames, gap) for mode in order]
            matches = (pair[0]['input_sha256'], pair[0]['output_ids']) == (
                pair[1]['input_sha256'], pair[1]['output_ids'])
            rows.extend(dict(r, profile=profile, case=case, warmup=case == 0, matches=matches) for r in pair)
            payload['summary'] = summarized(rows)
            settings.output.write_text(json.dumps(payload, indent=2) + '\n')
            print(profile, case, 'matched' if matches else 'TOKEN MISMATCH', flush=True)
    if not all(r['matches'] for r in rows):
        raise SystemExit('final token mismatch; raw rows retained')


if __name__ == '__main__':
    main()
