#!/usr/bin/env python3
"""Paired E80 long-stream runs, with and without a per-token probe on reviewer B."""
import argparse
from datetime import date
import json
from itertools import permutations
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

from bench_agent_pipeline import POLICIES, ROOT, TRANSPORTS, contexts, file_sha, measure, rpc

FIELDS = ('wall_ns', 'owner_cpu_ns', 'process_cpu_ns', 'decode_ns', 'decode_cpu_ns',
          'sync_ns', 'sync_cpu_ns', 'logits_ns', 'scan_ns', 'waiting_samples',
          'barrier_samples', 'running_other_samples', 'unknown_samples')
HISTORICAL = ROOT / 'docs/evidence/local-agent-pipeline-20261125.json'


def verify(row, reference):
    ids = row['output_ids']
    assert row['a_engine'] == reference['a_engine'] and row['b_engine'] == reference['b_engine']
    assert row['source_input_sha256'] == reference['source_input_sha256']
    assert row['source_ids'] == reference['source_ids'] and row['content_sha256'] == reference['content_sha256']
    assert ids == reference['output_ids'] and len(ids) == 32
    assert row['commit']['input_sha256'] == reference['commit']['input_sha256']
    assert sum(row['observer_gaps_ns']) == row['complete_ns'] - row['source_done_ns'] - row['handoff_ns']
    assert len(row['observer_gaps_ns']) == len(ids) and min(row['observer_gaps_ns']) >= 0
    if row['trace']:
        profile = row['token_profile']
        assert len(profile['tokens']) == len(ids) and profile['finish_ns'] >= 0
        for i, token in enumerate(profile['tokens']):
            assert len(token) == len(FIELDS) and min(token) >= 0
            t = dict(zip(FIELDS, token))
            assert t['wall_ns'] >= sum(t[k] for k in ('decode_ns', 'sync_ns', 'logits_ns', 'scan_ns'))
            assert (t['decode_ns'] > 0) == (i > 0)
            assert t['scan_ns'] > 0
    else:
        assert not row['token_profile']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--draftctl', type=Path, default=ROOT/'build/draftctl')
    parser.add_argument('--pairs', type=int, default=12)
    parser.add_argument('--output', type=Path, required=True)
    opts = parser.parse_args()
    if opts.output.exists() or opts.pairs < 1 or opts.threads != 4 or opts.gpu_layers != 0:
        parser.error('use a fresh output, four CPU threads on B and a positive pair count')
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        parser.error('the E81 thread-state probe requires an Apple Silicon Mac')
    opts.a_gpu_layers, opts.source_limit = 99, 512
    e80 = json.loads(HISTORICAL.read_text())
    reference = next(r for r in e80['rows'] if r['profile'] == 'live-long')
    assert file_sha(opts.model) == e80['model_sha256']
    sources = ['Makefile', 'src/llama.c', 'src/llama_internal.h', 'tools/draftctl.c',
               'tools/draft_token_profile.c', 'tools/draft_token_profile.h',
               'tests/bench_agent_pipeline.py', 'tests/bench_pipeline_token_tail.py',
               'tools/draft_review_sse.c', 'tools/draft_review_sse.h', 'tests/test_cloud_draft_review.py',
               'tests/test_linux_worker.py']
    rows = []
    result = dict(measured_on=date.today().isoformat(), schema_version=1,
                  machine=dict(system=platform.system(), arch=platform.machine(), release=platform.release()),
                  model_sha256=e80['model_sha256'], binary_sha256=file_sha(opts.draftctl),
                  e80_sha256=file_sha(HISTORICAL), a_engine=reference['a_engine'], b_engine=reference['b_engine'],
                  sources_sha256={p:file_sha(ROOT/p) for p in sources}, token_fields=FIELDS, rows=rows)
    orders = tuple(permutations(POLICIES))
    with TemporaryDirectory(prefix='cxf-token-tail-') as directory:
        tls = contexts(Path(directory))
        for case in range(opts.pairs + 1):
            paths = TRANSPORTS if case % 2 else TRANSPORTS[::-1]
            for ti, transport in enumerate(paths):
                for pi, policy in enumerate(orders[(case-1) % len(orders)]):
                    switches = (False, True) if (case + ti + pi) % 2 else (True, False)
                    for trace in switches:
                        row = measure(opts, tls, 'live-long', transport, policy, 512, token_trace=trace)
                        row.update(case=case, trace=trace)
                        keep = ('case', 'trace', 'policy', 'transport', 'source_input_sha256', 'content_sha256',
                                'output_ids', 'source_done_ns', 'handoff_ns', 'complete_ns', 'observer_gaps_ns',
                                'token_profile')
                        trimmed = {k:row[k] for k in keep}
                        trimmed.update(source_ids_sha256=rpc.digest(row['source_ids']),
                                       input_sha256=row['commit']['input_sha256'])
                        rows.append(trimmed)
                        pending = opts.output.with_suffix('.partial')
                        pending.write_text(json.dumps(result, separators=(',', ':')) + '\n')
                        pending.replace(opts.output)
                        verify(row, reference)
            print(f'block {case}/{opts.pairs}: 12 arms match E80', flush=True)


if __name__ == '__main__':
    main()
