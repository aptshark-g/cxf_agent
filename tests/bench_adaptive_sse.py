#!/usr/bin/env python3
"""Compare native SSE policies on the frozen E78 sources and a token-length sweep."""
import argparse
from itertools import permutations
import json
from pathlib import Path

from bench_deepseek_draft_review import replay_trace
from test_cloud_draft_review import ROOT, chunk, data_frame, file_sha, fixture, measure, rpc, summarized

POLICIES = ('wait-all', 'overlap', 'adaptive')
ORDERS = tuple(permutations(POLICIES))
CONTROL_GAPS = {'paced': 45, 'burst': 0, 'deepseek-replay': 0}
SIZES = (6, 12, 24, 44)


def size_fixture(case, lines):
    frames = [chunk({'role': 'assistant'}) + b': keep-alive\r\n\r\n']
    for i in range(lines):
        text = (f'Memo {case:02d}/{i+1:02d}. The warehouse holds 12 blue cups in each crate. '
                'The label reads 蓝杯. A crate is sealed after counting.\n')
        if i == lines - 1:
            text += 'The summary says that two identical crates contain 30 blue cups.\n'
        frames.append(chunk({'content': text}))
    frames.append(chunk({}, 'stop') + data_frame({'choices': [], 'usage': {'total_tokens': 600}})
                  + b'data: [DONE]\r\n\r\n')
    return frames


def verify(settings):
    burst = measure(settings, 'adaptive', fixture(0), 0)
    assert not burst['drafts'] and burst['commit']['reused'] == 0
    paced = measure(settings, 'adaptive', fixture(0), 45)
    assert paced['drafts'] and paced['commit']['reused'] > 0
    assert (paced['input_sha256'], paced['output_ids']) == (burst['input_sha256'], burst['output_ids'])
    body = chunk({'content': 'A crate holds twelve blue cups. 蓝杯。 ' * 16})
    stopped = chunk({}, 'stop')
    done = b'data: [DONE]\r\n\r\n'
    quiet = measure(settings, 'adaptive', [body, stopped + done], 120)
    assert quiet['drafts'] and quiet['commit']['reused'] > 0
    terminal_pending = measure(settings, 'adaptive', [body + stopped, done], 120)
    assert not terminal_pending['drafts']
    assert quiet['output_ids'] == terminal_pending['output_ids']
    measure(settings, 'adaptive', [body, stopped], 50, expect_failure=True)
    measure(settings, 'adaptive', [body, chunk({}, 'length') + done], 50, expect_failure=True)
    print('PASS: burst coalescing, paced prefill, quiet timeout, stop priority and two terminal failures')
    return dict(burst=burst['commit']['reused'], paced=paced['commit']['reused'], quiet=quiet['commit']['reused'],
                stopped=terminal_pending['commit']['reused'], invalid_streams=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--draftctl', type=Path, default=ROOT/'build/draftctl')
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--capture', type=Path)
    parser.add_argument('--phase', choices=('controls', 'sizes', 'verify'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    opts = parser.parse_args()
    if opts.output.exists():
        parser.error('choose an unused output file')
    if opts.phase == 'verify':
        opts.output.write_text(json.dumps(verify(opts), indent=2) + '\n')
        return

    model_sha = file_sha(opts.model)
    count = 20 if opts.phase == 'controls' else 12
    capture = None
    metadata = {}
    if opts.phase == 'controls':
        if opts.capture is None:
            parser.error('controls require the original private E78 SSE capture')
        capture = json.loads(opts.capture.read_text())
        assert capture['model_sha256'] == model_sha and capture['provider'] == 'DeepSeek'
        metadata = {'trace_sha256': file_sha(opts.capture), 'trace_lines': len(capture['trace']),
                    'trace_duration_ns': capture['trace'][-1][0]}
        profiles = CONTROL_GAPS
    else:
        profiles = {f'lines-{n:02d}': 45 for n in SIZES}
    rows = []
    paths = [Path(__file__).resolve(), ROOT/'tests/test_cloud_draft_review.py',
             ROOT/'tests/bench_deepseek_draft_review.py', ROOT/'tools/draftctl.c',
             ROOT/'tools/draft_review_sse.c', ROOT/'tools/draft_review_sse.h', ROOT/'src/llama.c', ROOT/'Makefile']
    evidence = dict(phase=opts.phase, pairs=count, rows=rows, profiles=profiles, model_sha256=model_sha,
                    binary_sha256=file_sha(opts.draftctl),
                    sources_sha256={str(p.relative_to(ROOT)): file_sha(p) for p in paths}, **metadata)
    for profile, gap in profiles.items():
        for case in range(count + 1):
            order = ORDERS[(case - 1) % len(ORDERS)]
            trio = []
            for policy in order:
                if opts.phase == 'sizes':
                    frames = size_fixture(case, int(profile.split('-')[1]))
                elif profile == 'deepseek-replay':
                    frames = replay_trace(capture['trace'])
                else:
                    frames = fixture(case)
                trio.append(measure(opts, policy, frames, gap))
            expected = trio[0]['input_sha256'], trio[0]['output_ids']
            matches = all((r['input_sha256'], r['output_ids']) == expected for r in trio)
            if profile == 'deepseek-replay':
                live = capture['live']
                matches &= expected == (live['input_sha256'], live['output_ids'])
            rows.extend(dict(r, profile=profile, case=case, warmup=case == 0, matches=matches) for r in trio)
            evidence['summary'] = summarized(rows)
            pending = opts.output.with_suffix('.tmp')
            pending.write_text(json.dumps(evidence, indent=2) + '\n')
            pending.replace(opts.output)
            print(profile, case, 'matched' if matches else 'TOKEN MISMATCH', flush=True)
    if not all(row['matches'] for row in rows):
        raise SystemExit('token mismatch; raw data retained')


if __name__ == '__main__':
    main()
