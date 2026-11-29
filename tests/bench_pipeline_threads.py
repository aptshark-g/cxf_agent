#!/usr/bin/env python3
"""Compare B thread counts on the E81 local pipeline with A fixed at four threads."""
import argparse
from datetime import date
from itertools import permutations
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

from bench_agent_pipeline import POLICIES, TRANSPORTS, ROOT, contexts, file_sha, measure, rpc
from bench_pipeline_token_tail import FIELDS

HISTORICAL = ROOT/'docs/evidence/pipeline-token-tail-20261125.json'
THREADS = (1, 2, 4)


def order(case):
    paths = TRANSPORTS if case % 2 else TRANSPORTS[::-1]
    policies = tuple(permutations(POLICIES))[(case-1) % 6]
    rotations = tuple(permutations(THREADS))
    for path in paths:
        for policy in policies:
            offset = TRANSPORTS.index(path) + POLICIES.index(policy)
            for threads in rotations[(case-1 + offset) % 6]:
                switches = (False, True) if (case + offset + THREADS.index(threads)) % 2 else (True, False)
                for trace in switches:
                    yield path, policy, threads, trace


def collect(opts, tls, case, arm, history):
    path, policy, threads, trace = arm
    row = measure(opts, tls, 'live-long', path, policy, 512, token_trace=trace, b_threads=threads)
    assert row['a_engine'] == history['a_engine']
    assert row['b_engine'] == dict(history['b_engine'], threads=threads)
    item = {k:row[k] for k in ('policy', 'transport', 'a_engine', 'b_engine', 'source_input_sha256',
                              'content_sha256', 'output_ids', 'source_done_ns', 'handoff_ns',
                              'complete_ns', 'observer_gaps_ns', 'token_profile')}
    item.update(case=case, threads=threads, trace=trace, source_ids_sha256=rpc.digest(row['source_ids']),
                input_sha256=row['commit']['input_sha256'], prompt_tokens=row['commit']['prompt_tokens'],
                reused=row['commit']['reused'], wasted=row['wasted'])
    reference = history['rows'][0]
    item['matched'] = all(item[k] == reference[k] for k in (
        'source_input_sha256', 'source_ids_sha256', 'content_sha256', 'input_sha256', 'output_ids'))
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--draftctl', type=Path, default=ROOT/'build/draftctl')
    parser.add_argument('--pairs', type=int, default=12)
    parser.add_argument('--output', type=Path, required=True)
    opts = parser.parse_args()
    if opts.pairs < 1 or opts.output.exists():
        parser.error('choose a positive pair count and a fresh output')
    if (platform.system(), platform.machine()) != ('Darwin', 'arm64'):
        parser.error('the E81 trace requires an Apple Silicon Mac')
    opts.a_gpu_layers, opts.threads, opts.gpu_layers, opts.source_limit = 99, 4, 0, 512
    history = json.loads(HISTORICAL.read_text())
    assert file_sha(opts.model) == history['model_sha256']
    sources = ['tests/bench_pipeline_threads.py', 'tests/bench_agent_pipeline.py',
               'tests/bench_pipeline_token_tail.py', 'tests/test_cloud_draft_review.py',
               'tests/test_linux_worker.py', 'tools/draft_prefill.py']
    rows = []
    data = dict(schema_version=1, measured_on=date.today().isoformat(), pairs=opts.pairs,
                machine=dict(system=platform.system(), arch=platform.machine(), release=platform.release()),
                scope='E81 live-long, A Metal at four threads, B CPU at one, two or four threads, three policies and two same-host transports.',
                limits=['Twelve measured pairs per arm in the publication. Nearest-rank p95 equals the arm maximum.',
                        'Model initialization and TLS handshakes precede the task clock. Probe-on timings are diagnostics.',
                        'Owner off-CPU includes blocking and preemption. Results cover one Mac, model, prompt and output budget.'],
                e81_sha256=file_sha(HISTORICAL), model_sha256=history['model_sha256'],
                binary_sha256=file_sha(opts.draftctl), sources_sha256={p:file_sha(ROOT/p) for p in sources},
                runtime_sha256={name:file_sha(opts.backend/name) for name in
                                ('libllama.dylib','libggml-cpu.dylib','libggml-metal.dylib')},
                token_fields=FIELDS, rows=rows)
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = opts.output.with_suffix('.partial')
    with TemporaryDirectory(prefix='cxf-thread-benchmark-') as directory:
        tls = contexts(Path(directory))
        for case in range(opts.pairs + 1):
            for arm in order(case):
                row = collect(opts, tls, case, arm, history)
                rows.append(row)
                checkpoint.write_text(json.dumps(data, separators=(',', ':')) + '\n')
                checkpoint.replace(opts.output)
            matched = sum(r['matched'] for r in rows[-36:])
            print(f'block {case}/{opts.pairs}: {matched}/36 match E81', flush=True)


if __name__ == '__main__':
    main()
