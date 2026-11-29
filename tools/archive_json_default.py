#!/usr/bin/env python3
"""Freeze E67 only: synthetic facts/hashes, no configuration or raw trace data."""
import hashlib,json,subprocess
from pathlib import Path
from analyze_json_default import summarize
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(name):return json.loads((ROOT/'build'/name).read_text())
def main():
    before=read('yyjson-default-before-20261113/previous-artifacts.json');assert all(sha(ROOT/p)==h for p,h in before.items())
    measured=read('yyjson-default-measured-source-20261113.json');assert all(sha(ROOT/p)==h for p,h in measured.items())
    perf=read('yyjson-default-micro-20261113/summary.json');cli=read('yyjson-default-e2e-20261113/summary.json')['rows'];memory=read('yyjson-default-cli-memory-20261113/summary.json')['rows']
    assert len(perf['rows'])==272 and len(cli)==132 and len(memory)==18 and all(r['passed'] for r in cli+memory)
    normal=read('yyjson-default-correctness-20261113/summary.json');san=read('yyjson-default-correctness-san-20261113/summary.json')
    validations={label:read(name+'/summary.json') for label,name in [('normal','yyjson-default-validation-20261113'),('sanitized','yyjson-default-validation-san-20261113')]}
    for d in [normal,san]:
        assert len(d['rows'])==100 and all(r['correct'] and r['recovered'] and r['zero_published'] and r['failure_output_unchanged'] and not r['input_mutated'] for r in d['rows'] if r['mode']=='current')
        assert all(not r['accepted_truncated'] for r in d['cuts'] if r['mode']=='current')
        assert '181 assertions, 0 failures' in d['unit_output']
    for d in validations.values():assert d['actual_cli_cases']==40 and d['protocol_passed'] and all(r['passed'] for r in d['cases'])
    builds={}
    for mode in ['normal','san']:
        b=read('yyjson-default-'+mode+'-final-20261113/build.json')
        assert all(sha(ROOT/p)==h for p,h in b['sources'].items())
        b['commands']=[[arg.replace(str(ROOT),'${ROOT}') for arg in cmd] for cmd in b['commands']];builds[mode]=b
    footprint=read('yyjson-default-binary-footprint-20261113.json')
    footprint={m:{'binary_bytes_with_debug':r['binary_bytes_with_debug'],'binary_bytes_debug_stripped':r['binary_bytes_debug_stripped'],'text_virtual_segment_bytes':int(r['size_values'][0]),'linked_libraries':r['linked_libraries']} for m,r in footprint.items()}
    assert all(not any('c++' in n for n in r['linked_libraries']) for r in footprint.values())
    data=dict(schema_version=1,date='2026-11-13',scope='Default pure-C yyjson migration: complete JSON/admission validation, atomic output, error recovery, unchanged permissions, matched memory and actual CLI costs. No runtime fallback to legacy.',
        source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        platform=json.loads((ROOT/'docs/evidence/json-backends-20261113.json').read_text())['platform'],
        compiler=subprocess.check_output(['cc','--version'],text=True).splitlines()[0],
        measured_source_sha256=measured,baseline_source_sha256=read('yyjson-default-before-20261113/baseline-source.json'),builds=builds,
        dependency=json.loads((ROOT/'third_party/yyjson/UPSTREAM.json').read_text()),
        rows=perf['rows'],diagnostics=perf['diagnostics'],memory=perf['memory'],cli_rows=cli,cli_memory=memory,binary_footprint=footprint,
        correctness=normal,correctness_sanitized=san,cli_validation=validations,
        fixture_manifest=read('json-fixtures-final-20261113/manifest.json'),
        validation=dict(default_regression_passed=True,default_regression_log_sha256=sha(ROOT/'build/yyjson-default-regression-20261113.log'),unit_assertions_each_build=181,oom_single_call_allocation_points=4,oom_eight_call_allocation_points=18,actual_cli_security_cases_each_build=40,admission_recovery_cases_each_build=11,full_core_and_vendor_asan_ubsan=True,local_model_called=False,cloud_model_called=False,native_inference_rerun=False,windows_tested=False),
        resources=dict(max_input_bytes=65536,max_value_depth=64,max_calls=8,output_capacity_in_micro=16384,memory_probe_output_stack_capacity=65536,retained_parser_owner_bytes=0,persistent_dom_bytes_after_return=0,third_party_internal_copy_bytes=None),
        previous_evidence_sha256={p:h for p,h in before.items() if p.startswith('docs/evidence/')},
        previous_figures_sha256={p:h for p,h in before.items() if p.startswith('docs/benchmarks/figures/')},
        methodology=dict(
            baseline='Frozen legacy fixture exactly matches pre-migration SHA54ff4340; compile old and new pure-C binaries against identical core/CLI sources with O2. No simdjson or C++ runtime linked. Both actual agentctl builds include the normal unrestricted-at-build-time test hooks disabled; fault-hook CLI is separate, security tests only. Default make target independently passes full regression.',
            timing='8 shapes x2 arms x17 rotated paired blocks x200 operations =272 raw rows;2 warmup blocks and15 evaluation block means per arm/shape. No compiler/SAN/correctness subprocess workload overlaps main measurements. Input/oracle preparation and process startup excluded. Sub-microsecond readings have timer/framework limitations; no per-operation percentile or heterogeneous aggregate speedup.',
            atomicity='Full root syntax/UTF-8/trailing/depth validation; strict selected action schema and every nested parameter validated once. Retain root and up to8 temporary argument DOMs/views until total output capacity and all calls validated; only then encode. Failures publish zero and do not modify canonical output. Legacy first-tool output struct stays zero on error. New default has no permissive fallback.',
            memory='48 separate-process parser memory rows (3 repeats/shape/arm),16 separate allocation diagnostics. Diagnostic custom allocator uses aligned headers/request-size counters and real realloc; excluded from timed binaries. Default uses yyjson allocator and frees all DOM before return. After-call heap sampling misses transient allocation; RSS includes core/executable/fixture/oracle/64KB output stack and initial validation. No parser-only RSS claim.18 independent actual CLI RSS tasks use system time wrapper and do not enter132 unwrapped E2E timing rows. Binary debug/stripped bytes and __TEXT virtual segment bytes are not RSS.',
            cli='Two complete runs x3 tasks x11 rotated paired blocks x2 arms =132 tasks (24 warmups,108 evaluation tasks/54 pairs).3 reads, append/test.run/append, or same3 reads with48KB UTF-8 unselected metadata. Same workspace inode/version per block and byte-identical request bodies across arms. Loopback provider, no model. Time CLI spawn-to-exit, exclude fixture/workspace/server setup/shutdown; provider/tool spans overlap, not additive. Millisecond startup/tool/system variance is not parser CPU attribution.',
            correctness='Independent frozen50-case Python oracle for exact canonical bytes in both pure-C builds, normal and full sanitizer; all shorter prefixes of4 fixtures, small output unchanged, same-process bad->good recovery.181 assertions/build including4 single-call and18 eight-call OOM points;40 actual CLI safety cases/build:11 bad-response REPL recovery,13 serial segment,4 edit,12 data policy. Existing full make test also covers OS isolation. Transport full-capacity/truncated valid JSON is rejected across3 modes.',
            compatibility='Data-only parse_response retains text-only projection semantics but checks full JSON/message integrity; it does not execute/validate the inner tool schema. Auxiliary text requires assistant/stop and forbids tool/control fields. Action paths reject deprecated function_call and duplicate tool IDs too. Ordinary prose/CALL/DONE and terminal LF behavior preserved; empty content stays zero output, not fabricated completion.',
            publication='Pinned MIT yyjson source/header/license/UPSTREAM metadata are now explicit public-source dependencies for offline make. Legacy fixture is historical test-only, never default-linked. No whole HPC/Go copy; raw logs, configs, endpoints, credentials, binaries and models remain private. Old67 evidence/45 figures unchanged.'),
        failures_and_limits=[
            'Legacy remains27/50 (22 invalid admitted and one valid escaped key rejected) in new matched control; all failed baseline rows retained. Current default50/50 both builds; finite tests are not a formal proof.',
            'Stricter validation and atomic output add nonzero DOM allocation.8-call temporary argument documents are retained until commit; peak may exceed E66 streaming experiment. No zero-copy/zero-allocation claim.',
            'Raw content projection deliberately is a data API: complete outer grammar and selected message fields, not inner tool-schema admission. Only canonical action APIs may dispatch tools.',
            'Original protocol helpers returned stale output length on early chat errors; new chat entry resets length and rejects transport.truncated even when the buffered JSON happens complete. Real loopback regression covers all3 modes.',
            'Unwrapped full task regressions include +101.195ms on first-run segment pair. Parser microseconds cannot explain/attribute full tool/scheduler noise; all positive/negative pairs remain, no stable causal E2E speedup.',
            'Snapshot heap does not catch transient yyjson DOM; requested allocator peak, process RSS, executable bytes and VM text segments remain distinct. Stripped executable grows; candidate is selected for protocol completeness, not free dependency cost.',
            'Early build/test stages passed smaller89-assertion unit coverage before expansion to181 and full8-call OOM; retained local logs are not extra performance evidence. Make clean recipe updated after timing, no compiled/runtime change.',
            'Native build entry points include new C files but no native/model inference was run. No Windows/MSVC/WSL acceptance, cloud/local model-quality result, SSE parser, transport Content-Length hardening beyond existing truncated flag, or whole-framework safety guarantee.'
        ])
    data.update(summarize(data))
    with (ROOT/'docs/evidence/yyjson-default-20261113.json').open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Archived E67:272 micro rows,132 E2E tasks,18 CLI memory tasks; complete normal/SAN acceptance, all regressions retained')
if __name__=='__main__':main()
