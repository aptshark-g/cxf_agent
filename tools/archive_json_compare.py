#!/usr/bin/env python3
"""Freeze E66 synthetic/numeric evidence. Never publishes configurations or logs."""
import hashlib
import json
import platform
import subprocess
from pathlib import Path
from analyze_json_compare import summarize

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads((ROOT/'build'/name).read_text())


def build_info(name):
    data = read(name+'/build.json')
    # Normalize every compiler argument; public evidence never contains host paths.
    data['commands'] = [[arg.replace(str(ROOT), '${ROOT}') for arg in cmd] for cmd in data['commands']]
    files = [ROOT/'build'/name/'json_compare', *(ROOT/'build'/name).glob('agentctl-*')]
    data['binary_sha256'] = {p.name: sha(p) for p in files if p.is_file()}
    return data


def main():
    before = read('json-compare-20261113-design/previous-artifacts.json')
    assert all(sha(ROOT/p) == h for p, h in before.items())
    source = read('json-compare-measured-source-stateless-20261113.json')
    assert all(sha(ROOT/p) == h for p, h in source.items())
    baseline = read('json-compare-20261113-design/baseline-sources.json')
    assert all(sha(ROOT/p) == h for p, h in baseline.items())
    perf = read('json-compare-measured-isolated-20261113/summary.json')
    normal = read('json-correctness-stateless-20261113.json')
    san = read('json-correctness-san-final-20261113.json')
    cli = read('json-cli-validation-release-20261113/summary.json')['cases']
    cli_san = read('json-cli-san-validation-release-20261113/summary.json')['cases']
    cli_rows = [dict(r, run=run) for run, name in enumerate(['json-cli-overhead-20261113', 'json-cli-overhead-repeat-20261113']) for r in read(name+'/summary.json')['rows']]
    assert len(perf['rows']) == 1056 and len(cli_rows) == 84 and all(r['passed'] for r in cli_rows)
    for data in [normal, san]:
        assert len(data['cases']) == 150
        assert all(r['correct'] and r['recovered'] and not r['input_mutated'] for r in data['cases'] if r['backend'])
        assert all(not r['accepted_truncated'] for r in data['cuts'] if r['backend'])
        assert all(r['zero_published'] for r in data['capacities'])
    for cases in [cli, cli_san]:
        failed = [r for r in cases if not r['passed']]
        assert len(failed) == 2 and all(r['backend'] == 'legacy' and r['case'] in ['malformed', 'malformed_late'] for r in failed)
    preliminary = [dict(label=label, rows=read(name+'/summary.json')['rows']) for label, name in [
        ('framework_owner_allocation_charged_to_stateless_legacy', 'json-compare-measured-20261113'),
        ('corrected_lifecycle_but_short_correctness_processes_overlap_start', 'json-compare-measured-final-20261113')]]
    boundary = read('json-correctness-boundary-20261113.json')
    data = dict(schema_version=1, date='2026-11-13',
        scope='Same synthetic LLM response -> complete canonical agent.action comparison; optional C adapters, immutable borrowed input, existing permission/data/OS restrictions. No default parser replacement or model call.',
        source_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        platform=dict(system=platform.system(), release=platform.release(), machine=platform.machine(),
                      hardware=subprocess.check_output(['sysctl', '-n', 'hw.model'], text=True).strip(),
                      physical_memory_bytes=int(subprocess.check_output(['sysctl', '-n', 'hw.memsize'], text=True))),
        compiler=subprocess.check_output(['cc', '--version'], text=True).splitlines()[0],
        measured_source_sha256=source, preliminary_source_sha256=read('json-compare-measured-source-final-20261113.json'),
        unchanged_production_source_sha256=baseline,
        dependencies=json.loads((ROOT/'docs/dependencies/json-libraries-20261113.json').read_text()),
        builds={name: build_info(name) for name in ['json-compare-timing-stateless-20261113', 'json-compare-timing-release-20261113', 'json-compare-diagnostic-release-20261113', 'json-compare-san-release-20261113']},
        rows=perf['rows'], diagnostics=perf['diagnostics'], memory=perf['memory'], cli_rows=cli_rows,
        correctness=normal, correctness_sanitized=san, cli_validation=cli, cli_validation_sanitized=cli_san,
        fixture_manifest=read('json-fixtures-final-20261113/manifest.json'),
        preliminary_control_runs=preliminary,
        preliminary_boundary_failures=[r for r in boundary['cases'] if r['backend'] and not r['correct']],
        previous_evidence_sha256={p: h for p, h in before.items() if p.startswith('docs/evidence/')},
        previous_figures_sha256={p: h for p, h in before.items() if p.startswith('docs/benchmarks/figures/')},
        validation=dict(default_regression_passed=True, default_regression_log_sha256=sha(ROOT/'build/json-default-regression-20261113.log'),
                        local_model_called=False, cloud_model_called=False, windows_tested=False,
                        full_core_asan_ubsan=True, cli_normal_actual_cases=99, cli_sanitized_actual_cases=63,
                        expected_legacy_protocol_failures_per_cli_suite=2),
        resources=dict(experiment_owner_bytes=152, output_stack_capacity=16384, max_input_bytes=65536,
                       max_value_depth=64, max_calls=8, simdjson_padding_bytes=64,
                       third_party_internal_copy_bytes=None, simdjson_internal_allocated_bytes=None),
        methodology=dict(
            timing='O2,8 shapes x3 backends x2 input layouts x2 lifecycles x11 blocks x200 operations. First2 blocks warmup. One process per block, rotated backend order, no simultaneous benchmark/compiler/correctness run. Timed region covers canonical projection and required state lifecycle, not fixture/oracle loading. Report median of9 per-block means plus every block, not per-operation percentile.',
            lifecycle='Steady reuses parser. Cold recreates stateful candidates; legacy stateless function has no parser state to initialize. Shared experiment owner remains outside legacy timing. First owner-biased run and second start-overlap run remain auxiliary; neither enters main summaries.',
            correctness='Independent Python strict UTF-8/JSON/schema oracle and exact canonical bytes;50 fixtures per backend in normal and full ASan/UBSan builds;4 inputs tested at every shorter byte prefix, small output capacity and same-owner recovery after every input. Finite tests do not prove arbitrary JSON equivalence.',
            copies='Instrumented diagnostic binary is separate from timing. Legacy source-level decoder calls/bytes and memcpy/memmove; candidates logical parameter parses, C materialization and padding copies. simdjson detaches via static empty-document parses, counted separately. Library internals unknown, not zero. Decoded view bytes are observations, not guaranteed physical copies.',
            memory='144 rows:8 shapes x2 layouts x3 backends x3 fresh processes.152-byte experiment owner is not legacy parser heap. Diagnostic requested allocations differ from physical allocator sizes. yyjson documents free inside each call, so after-call heap snapshots miss transient DOM. simdjson known allocator excludes C++ parser allocations. Process heap captures retained parser buffers; RSS includes executable, fixture/oracle and first correctness parse. No standalone parser RSS or instantaneous sampled peak claim.',
            cli='Two complete runs of2 tasks x3 backends x7 rotated blocks (first2 warmups). Real CLI launch-to-exit,3 actual reads or append/test.run/append serial segment. Same workspace inode/version per block and bit-identical request bodies across arms; no response rewriting. Synthetic loopback provider. Server/workspace setup/shutdown excluded. Provider/tool spans overlap and cannot be added. Startup/tool/scheduler variability is not parser CPU overhead.',
            security='Normal13 segment +4 edit +12 data-policy cases per backend; ASan13 segment +4 edit plus4 protocol cases per backend. Candidate validation rejects malformed metadata before authorized effects; unknown capabilities/protected files denied by unchanged policy. No extra capabilities or relaxed OS sandbox.',
            language='Business state, schema projection and adapters in C; simdjson upstream remains C++ behind a C ABI. No Go runtime and no HPC/AGPL source copied.',
            privacy='Only public synthetic fixture labels, numeric fields, content hashes, source/dependency versions and generic reproduction commands. Configurations, service URLs, keys, original traces and absolute host paths excluded.'),
        failures_and_limits=[
            'Original C passes27/50:22 invalid responses admitted, one valid escaped-key equivalent rejected. It accepts4 final truncated prefixes for each of4 cut fixtures. These are pre-existing protocol-validation gaps, not equivalent safety baselines.',
            'Real CLI legacy executes an authorized append despite invalid metadata both before and after choices. Candidates reject before effects; original permission suites still pass. Default source remains unchanged: this gap is open for a separately reviewed migration.',
            'yyjson first boundary configuration64 rejected a valid empty array at value depth64. Set library container depth65 and keep common C value-depth64 guard; prior failure retained.',
            'Initial adapter build assumed wrong simdjson raw-token API; a subsequent build missed Darwin SDK feature declarations. Fixed builds precede measurements; no build time counted.',
            'Initial CLI collector treated expected safe rejection exit1 as failure; accepted normal0/1 for intentional rejection only. Source/normal success still require0. Private stage logs retained.',
            'First timing unfairly charged per-operation experiment-owner allocation to stateless legacy. Corrected and retained1056 old rows. Another1056-row corrected run overlapped short correctness subprocesses at start; retained outside main data. Main third run isolated.',
            'Single-call/text parsing is sub-microsecond; framework/timer resolution matters. Cold simdjson allocation can regress; no universal SIMD benefit or aggregate across unlike shapes.',
            'simdjson retains parser/scratch buffers, yyjson allocates/frees DOM per call. Neither is end-to-end zero-copy. Candidate deeper validation differs from permissive legacy.',
            'First CLI run includes a +149.531ms paired simdjson read outlier, vastly exceeding micro parsing costs. Second entire run retained independently; no causal allocation or system-scheduler attribution from spans alone.',
            'No real cloud/local model, request serialization optimization, streaming SSE decoder, Windows/MSVC/WSL acceptance, production backend selection or whole-HPC import this round. Existing Native performance remains historical.'])
    data.update(summarize(data))
    target=ROOT/'docs/evidence/json-backends-20261113.json'
    with target.open('x') as f:
        json.dump(data, f, ensure_ascii=False, indent=2); f.write('\n')
    print('Archived E66:1056 main blocks,2112 preliminary blocks,84 actual CLI tasks, normal/SAN correctness and all negative results')


if __name__ == '__main__':
    main()
