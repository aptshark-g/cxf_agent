#!/usr/bin/env python3
"""Check optional native token traces, event ordering and failure isolation."""
import argparse
import json
from pathlib import Path
import subprocess

from bench_pipeline_token_tail import FIELDS
from test_cloud_draft_review import chunk, rpc
from analyze_pipeline_tokens import STAGES, attributed


def check_accounting():
    # First flush establishes the origin. CPU readings can exceed a short wall reading.
    vectors = [[200, 180, 180, 0, 0, 0, 0, 0, 170, 0, 0, 0, 0],
               [100, 90, 250, 80, 82, 3, 3, 2, 10, 0, 1, 1, 0],
               [130, 30, 180, 100, 20, 2, 1, 3, 15, 1, 0, 0, 0]]
    totals = attributed({'token_profile': {'tokens': vectors, 'finish_ns': 5}})
    assert [totals[k] for k in STAGES] == [100, 80, 5, 5, 25, 20]
    assert totals['native_tail_ns'] == 235 and totals['process_cpu_ns'] == 430


def main():
    check_accounting()
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--draftctl', type=Path, required=True)
    parser.add_argument('--backend', type=Path, required=True)
    opts = parser.parse_args()
    cmd = [str(opts.draftctl), '--backend', str(opts.backend), '--model', str(opts.model),
           '--threads', str(opts.threads), '--gpu-layers', str(opts.gpu_layers)]
    flag = ['--trace-review-tokens']
    rejected = subprocess.run(cmd+flag, capture_output=True, timeout=10)
    assert rejected.returncode == 2 and not rejected.stdout
    body = chunk({'content': 'A crate holds twelve blue cups. Two crates hold 30 cups.'})
    stop = chunk({}, 'stop')
    terminal = b'data: [DONE]\r\n\r\n'
    for policy in ('wait-all', 'overlap', 'adaptive'):
        reference = None
        for trace in (False, True):
            run = subprocess.run(cmd+['--review-sse', policy]+(flag if trace else []),
                                 input=body+stop+terminal, capture_output=True, timeout=30, check=True)
            events = [json.loads(line) for line in run.stdout.splitlines()]
            kinds = [e['event'] for e in events]
            done = next(e for e in events if e['event'] == 'done')
            ids = [e['id'] for e in events if e['event'] == 'token']
            signature = (done['input_sha256'], ids)
            assert ids and rpc.digest(ids) == done['output_sha256']
            if not trace:
                assert kinds[-1] == 'done' and 'token_profile' not in kinds
                reference = signature
            else:
                assert signature == reference and kinds[-2:] == ['done', 'token_profile']
                profile = events[-1]
                assert len(profile['tokens']) == len(ids) and profile['finish_ns'] >= 0
                for i, token in enumerate(profile['tokens']):
                    assert len(token) == len(FIELDS) and min(token) >= 0
                    t = dict(zip(FIELDS, token))
                    assert (t['decode_ns'] > 0) == (i > 0)
                    assert t['wall_ns'] >= sum(t[k] for k in ('scan_ns','logits_ns','sync_ns','decode_ns'))
    for invalid in (body+stop, body+chunk({}, 'length')+terminal):
        run = subprocess.run(cmd+['--review-sse','adaptive']+flag, input=invalid, capture_output=True, timeout=30)
        kinds = [json.loads(line)['event'] for line in run.stdout.splitlines()]
        assert run.returncode and 'error' in kinds and not {'token_profile','done','token'}.intersection(kinds)
    print('PASS: three trace on/off token comparisons, two malformed streams, CLI scope and stage partition')


if __name__ == '__main__':
    main()
