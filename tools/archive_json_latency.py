#!/usr/bin/env python3
"""E68 immutable numeric evidence, with all preliminary failures retained."""
import hashlib,json,subprocess
from pathlib import Path
from analyze_json_latency import summarize
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(name):return json.loads((ROOT/'build'/name).read_text())
def normalized(d):
    if 'commands' in d:d['commands']=[[arg.replace(str(ROOT),'${ROOT}') for arg in c] for c in d['commands']]
    if 'command' in d:d['command']=[arg.replace(str(ROOT),'${ROOT}') for arg in d['command']]
    return d
def main():
    before=read('json-latency-before-20261113/previous-artifacts.json');assert all(sha(ROOT/p)==h for p,h in before.items())
    measured=read('json-latency-measured-source-20261113.json');assert all(sha(ROOT/p)==h for p,h in measured.items())
    old=json.loads((ROOT/'docs/evidence/yyjson-default-20261113.json').read_text());pair=max(old['cli_pairs'],key=lambda r:r['full_cli_ms_delta'])
    a=next(r for r in old['cli_rows'] if (r['run'],r['case'],r['block'],r['mode'])==(pair['run'],pair['case'],pair['block'],'before'));b=next(r for r in old['cli_rows'] if (r['run'],r['case'],r['block'],r['mode'])==(pair['run'],pair['case'],pair['block'],'current'))
    audit=dict(pair,old_full_cli_ms=a['full_cli_ms'],new_full_cli_ms=b['full_cli_ms'],test_ms_delta=77.727,file_tools_ms_delta=-1.094,outside_provider_and_tools_ms_delta=pair['full_cli_ms_delta']-pair['provider_ms_delta']-pair['tool_ms_delta'],source_evidence='E67',limits='No allocator, child-main or EOF/reap probes in that historical sample; missing stages remain unknown.')
    diagnostic=[dict(r,stage=stage) for stage,name in [('copied_per_block','json-latency-diagnosis-20261113'),('reused_payload','json-latency-diagnosis-warm-20261113')] for r in read(name+'/summary.json')['rows']]
    micro=[dict(r,stage=stage) for stage,name in [('allocator_instrumented','json-latency-micro-20261113'),('allocator_quiet','json-latency-micro-quiet-20261113')] for r in read(name+'/summary.json')['rows']]
    one_shots=[dict(r,source_stage=stage) for stage,name in [('first','json-latency-micro-20261113'),('second','json-latency-micro-quiet-20261113')] for r in read(name+'/summary.json')['diagnostics']]
    rows=read('json-latency-fresh-20261113/summary.json')['rows']
    assert len(rows)==88 and len(diagnostic)==135 and len(micro)==528 and all(r['passed'] for r in rows+diagnostic)
    qualification=read('json-latency-qualify-v3-20261113/summary.json');assert len(qualification['rows'])==100 and all(r['correct'] for r in qualification['rows'])
    correctness={m:read(n+'/summary.json') for m,n in [('normal','json-latency-correctness-20261113'),('sanitized','json-latency-correctness-san-20261113')]}
    validation={m:read(n+'/summary.json') for m,n in [('normal','json-latency-validation-20261113'),('sanitized','json-latency-validation-san-20261113')]}
    for x in correctness.values():assert all(r['correct'] and r['recovered'] and r['failure_output_unchanged'] for r in x['rows'] if r['mode']=='current') and '181 assertions, 0 failures' in x['unit_output']
    for x in validation.values():assert x['actual_cli_cases']==40 and x['protocol_passed'] and all(r['passed'] for r in x['cases'])
    builds={m:normalized(read(n+'/build.json')) for m,n in [('diagnostic','json-latency-diagnostic-v3-20261113'),('event_normal','json-latency-event-normal-20261113'),('event_sanitized','json-latency-event-san-20261113')]}
    before_text=(ROOT/'build/json-latency-before-20261113/agent_basic.c').read_text();after_text=(ROOT/'tests/agent_basic.c').read_text()
    old_line='trace,backend,progress,opaque,NULL,NULL,false,false);';new_line='trace,backend,progress,opaque,NULL,NULL,false,2);'
    assert before_text.count(old_line)==1 and before_text.replace(old_line,new_line)==after_text
    d=dict(schema_version=1,date='2026-11-13',scope='E67 outlier attribution; independent heap/pool, process launch, EOF wait controls and fresh uninstrumented secure task validation. Default JSON allocator remains unchanged; simdjson experiment retained.',
        source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),platform=old['platform'],
        measured_source_sha256=measured,baseline_source_sha256=read('json-latency-before-20261113/source.json'),builds=builds,
        diagnostic_runner_sha256=sha(ROOT/'build/json-latency-diagnosis-20261113/runner-source.py'),
        fresh_binaries_sha256=dict(poll=sha(ROOT/'build/yyjson-default-normal-final-20261113/current-agentctl'),event=sha(ROOT/'build/json-latency-event-normal-20261113/current-agentctl')),
        original_outlier=audit,rows=rows,diagnostic_rows=diagnostic,micro_rows=micro,micro_diagnostics=one_shots,
        qualification=qualification,correctness=correctness,cli_validation=validation,
        preliminary_smoke_rows=read('json-latency-smoke-v3-20261113/summary.json')['rows'],fresh_smoke_rows=read('json-latency-fresh-smoke-20261113/summary.json')['rows'],
        validation=dict(default_regression_passed=True,default_regression_log_sha256=sha(ROOT/'build/json-latency-default-regression-final-20261113.log'),basic_sanitized_passed=True,basic_sanitized_log_sha256=sha(ROOT/'build/json-latency-basic-san-20261113.log'),basic_sanitized_build=normalized(read('json-latency-event-san-20261113/basic-build.json')),local_model_called=False,cloud_model_called=False,native_inference_rerun=False,windows_tested=False),
        change=dict(before=old_line,after=new_line,scope='Ordinary non-tail observed/default/traced tool waits only; explicit output strategies unchanged. Original permissions, policy, command, output, timeout/process-group kill and once-only execution preserved.'),
        resources=dict(pool_reserved_stack_bytes_in_both_diagnostic_frames=1048576,pool_used_by_default=False,json_allocator_changed_in_default=False,default_new_event_queue_fds_at_most=1),
        previous_evidence_sha256={p:h for p,h in before.items() if p.startswith('docs/evidence/')},previous_figures_sha256={p:h for p,h in before.items() if p.startswith('docs/benchmarks/figures/')},
        sources=[dict(title='yyjson0.13.0 API: document, object iteration and allocators',url='https://github.com/ibireme/yyjson/blob/0.13.0/doc/API.md'),dict(title='simdjson5.1.1 On-Demand: iterators, validate what you use',url='https://github.com/simdjson/simdjson/blob/v5.1.1/doc/basics.md')],
        methodology=dict(
            old='Replay original E67 run0/segment/block7. Tool and provider disjoint spans subtracted once; segment encloses tools and must not be added. No retrospective allocator/startup detail fabricated.',
            diagnostic='90 tasks:2 cases x5 rotated arms x9 blocks (2 warmup/7 evaluation). Ordinary strict yyjson, instrumented heap/poll,pool/poll,heap/event,pool/event. Then45 tiny tasks x5 arms x9 blocks reuse one payload inode/path; old copied-per-block cold rows remain. JSON schema/output/policy remain identical, byte-identical request bodies within blocks. Stage clocks/logging are observation overhead, not exact production cost.',
            allocator='Library default malloc/realloc/free replaced only in generated diagnostic translation units; no macro changes to allocator struct fields. Requested live/peak/count and wall/thread-CPU clocks, no allocation headers. Pool uses same call-scoped1MiB frame in heap control; no persistent pool. Pool zero libc counts are not zero memory.528 micro rows:8 shapes x3 arms x11 blocks x200 operations, once with per-allocation counting and once heap_quiet/pool_quiet disabling that counting. Document/release clocks remain in quiet variants.32 one-shot profiles are repeated COUNTER-enabled samples, even in second run. Coarse zero/quantized readings are not zero cost; timer/map overhead explains much of first heap/pool gap.',
            clock='Parent/main/lifecycle CLOCK_MONOTONIC. Existing TestRunTrace and child numeric witness CLOCK_MONOTONIC_RAW on Darwin; no cross-domain subtraction. Parent spawn call, launch-to-main, body, EOF polling, sandbox prepare/cleanup and parent/child CPU separate; intervals/CPU overlap and are not an additive scheduler decomposition. Child post-body witness I/O/printf belongs outside body. wait4 only counts reaped owned child CPU.',
            witness='Trusted synthetic executable records numeric clocks/CPU/result only to already-permitted private TMPDIR; parent reads before existing cleanup. No extra fd inheritance, directories, file/network/IPC permissions or tool-body rewriting. Actual status and frozen input/result checks remain authoritative; numeric witness is a finite diagnostic, not a general trusted ledger.',
            fresh='88 uninstrumented tasks:2 runs x2 NEW hash/scan tasks x11 paired blocks x2 secure variants.16 warmup rows,72 evaluation tasks/36 pairs. Each run/task shares one workspace/input/payload inode; every CLI and sandbox tmp is new.2 warmup pairs absorb copied-executable first-launch effects; application file/OS cache is warm, not cold startup. Rotate arm order; same exact input, output, action side effects and request bodies. Spawn-through-exit excludes fixture setup and shutdown. No benchmark/compiler/SAN overlap.',
            safety='Only existing EOF event path is reused. finished requires actual waitpid; registration race gets bounded1ms retry, unsupported/error paths use old poll, deadlines and process-group kill/cleanup stay. Full default regression, normal/SAN50-case JSON,181 assertions,40 actual CLI safety cases/build; default non-tail EOF-before-exit/nonzero exit/once-only/small-buffer/timeout/30-exit loops also tested under ASan/UBSan.',
            publication='All old68 evidence/46 figures remain byte-identical. Public synthetic numeric rows, exact source/binary hashes and primary references only. No configs, service addresses, keys, raw traces, model/runtime binaries, native model result or push.'),
        failures_and_limits=[
            'Original101.195ms is not fully explained retrospectively: tools76.633ms,provider12.162ms,residual12.400ms; allocator/EOF/launch boundaries were absent. New controls identify mechanisms, not the exact historical system event.',
            'First diagnostic build used object-like malloc macros and changed allocator member names; build failed. Replaced only three default-allocator call sites in a private copy; pinned vendor/default untouched.',
            'Second builder selected last source compilation (fault/diagnostic object) rather than normal linked object; initial qualification did not activate pool, and smoke lacked profiles. Discarded as mechanism proof, retained failure logs. Exact object substitution fixed; v3 qualification and profile-count/live-byte gates pass.',
            'Per-allocation timing/map observation dominates sub-microsecond parser work. Keep original264 micro rows; add264 quiet rows. Do not call counter-removal savings allocator speedups or move pool into default.',
            'New payload copied to every block makes first arm incur about300ms before main with a microsecond body; all cold/slow rows retained. Warm reused-inode diagnostic and fresh validation separate this from parser/wait gains. Signature/loader/cache/scheduler/IPC mechanisms within launch gap were not isolated.',
            'Cold smoke rows and diagnostic full-task negative pairs remain; diagnostic observation/frame/witness overhead is separate from uninstrumented fresh results.',
            'EOF event reduces an avoidable roughly10ms wait; it cannot remove arbitrary command startup, compute/I/O, OS scheduling or provider delays. All fresh regressions remain; finite new tasks are not universal agent/model performance.',
            'yyjson can extract/check many fields in one DOM traversal. simdjson On-Demand can fuse consumption without a full DOM but only validates consumed values by default; our optional E66 walker validates unknown fields too. It remains experimental, not automatic fallback or E67 protocol-parity acceptance.',
            'Default parser/allocation code unchanged from E67; its correctness scope still applies, its timings remain historical. No Windows, Native/model inference, cloud latency, first-executable cold speedup or general security proof.'
        ])
    d.update(summarize(d))
    with (ROOT/'docs/evidence/json-latency-20261113.json').open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Archived E68:88 new uninstrumented tasks,135 diagnostic tasks,528 replay blocks; all cold/negative/failure records retained')
if __name__=='__main__':main()
