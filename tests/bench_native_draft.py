#!/usr/bin/env python3
"""Measure commit-to-first-token over the actual native draftctl stdio interface."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time

from test_draft_prefill import EDIT_ORDERS, EDIT_PROFILES, edit_workload, rpc, summarize_local_edits

ROOT = Path(__file__).resolve().parents[1]


def file_sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def latency_arm(client, before, changes, after, mode):
    client.begin(prefill='stable' if mode != 'cold' else 'whole')
    warm = None
    if mode != 'cold':
        client.request('pause', revision=1, text=before)
        warm = client.expect('paused')
    fields = {'revision': 2, 'max_tokens': 8}
    if mode == 'edits':
        fields.update(base_revision=1, edits=changes)
    else:
        fields['text'] = after
    wire_bytes = len(rpc.wire_frame(dict(op='commit', **fields)))
    started = time.monotonic_ns()
    client.request('commit', **fields)
    first_ns, output = None, []
    while True:
        reply = client.read()
        if reply['event'] == 'done':
            assert output and rpc.digest(output) == reply['output_sha256']
            initial = 0 if warm is None else warm['cached_tokens']
            assert reply['reused'] + reply['discarded'] + reply['replayed'] == initial
            assert reply['reused'] + reply['evaluated'] == reply['prompt_tokens'] == reply['cached_tokens']
            return dict(mode=mode, first_token_ns=first_ns, input_sha256=reply['input_sha256'],
                        output_ids=output, commit=reply, warmup_prefill=warm,
                        initial_tokens=initial, wire_bytes=wire_bytes)
        assert reply['event'] == 'token'
        if first_ns is None:
            first_ns = time.monotonic_ns() - started
        output.append(reply['id'])


def benchmark(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    rpc.model_arguments(parser)
    parser.add_argument('--draftctl', type=Path, default=ROOT / 'build/draftctl')
    parser.add_argument('--backend', type=Path, required=True)
    parser.add_argument('--pairs', type=int, default=24)
    parser.add_argument('--output', type=Path, required=True)
    opts = parser.parse_args(argv)
    if not 1 <= opts.pairs <= 100 or opts.gpu_layers < 0:
        parser.error('expected 1–100 pairs and nonnegative GPU layers')
    if opts.output.exists():
        parser.error('choose an unused output path to keep previous samples')
    rows = []
    sources = [Path(__file__).resolve(), ROOT / 'tools/draft_prefill.py', ROOT / 'tests/test_draft_prefill.py',
               ROOT / 'tools/draftctl.c', ROOT / 'src/llama.c', ROOT / 'src/llama_internal.h',
               ROOT / 'include/cxf/llama.h', ROOT / 'Makefile']
    cpu = platform.processor()
    if platform.system() == 'Darwin':
        cpu = subprocess.check_output(['sysctl', '-n', 'machdep.cpu.brand_string'], text=True).strip()
    runtime = 'dylib' if platform.system() == 'Darwin' else 'so'
    evidence = dict(platform=platform.system(), machine=platform.machine(), release=platform.mac_ver()[0],
                    cpu=cpu, binary_sha256=file_sha(opts.draftctl), model_sha256=file_sha(opts.model),
                    runtime_sha256={p.name: file_sha(p) for p in sorted(opts.backend.glob(f'lib*.{runtime}'))
                                    if p.name in {f'{name}.{runtime}' for name in
                                                  ('libllama', 'libggml', 'libggml-base', 'libggml-cpu', 'libggml-metal')}},
                    sources_sha256={str(p.relative_to(ROOT)): file_sha(p) for p in sources},
                    pairs_per_profile=opts.pairs, rows=rows)
    with rpc.LocalClient(opts) as client:
        assert client.supports_edits and client.engine['binding'] == 'cxf-libllama-b10938'
        assert client.engine['flash_attention'] == 'disabled'
        evidence['engine'] = client.engine
        for case in range(opts.pairs + 1):
            for profile in EDIT_PROFILES:
                before, edits = edit_workload(case, profile)
                after = rpc.apply_edits(before, edits)
                trio = [latency_arm(client, before, edits, after, mode)
                        for mode in EDIT_ORDERS[(case - 1) % len(EDIT_ORDERS)]]
                matches = all((row['input_sha256'], row['output_ids']) ==
                              (trio[0]['input_sha256'], trio[0]['output_ids']) for row in trio)
                rows.extend(dict(row, profile=profile, case=case, warmup=case == 0, matches=matches)
                            for row in trio)
            evidence['summary'] = summarize_local_edits(rows)
            pending = opts.output.with_suffix('.tmp')
            pending.write_text(json.dumps(evidence, indent=2) + '\n')
            pending.replace(opts.output)
            print(f'round {case}/{opts.pairs}, gpu-layers={opts.gpu_layers}', flush=True)
    if not all(row['matches'] for row in rows):
        raise SystemExit('token mismatch; records retained')


if __name__ == '__main__':
    benchmark()
