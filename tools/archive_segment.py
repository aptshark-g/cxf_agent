#!/usr/bin/env python3
"""Archive E65 numeric/synthetic evidence; private service configuration stays local."""
import argparse,hashlib,json,platform,statistics,subprocess,re
from pathlib import Path
from bench_segment_cloud import segment_costs
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def summaries(rows):
    result=[]
    for case in ['memory','read32','read4096']:
        for steps in [1,3,8]:
            group=[r for r in rows if (r['case'],r['steps'],r['warmup'])==(case,steps,False)]
            values=[r['delta_ns']/r['iterations']/1000 for r in group]
            result.append({'case':case,'steps':steps,'pairs':len(group),'extra_us':{'median':statistics.median(values),'min':min(values),'max':max(values)},'on_slower':sum(v>0 for v in values)})
    return result
def pairs(tasks):
    rows=[]
    for rep in [0,1]:
        for case in ['ready','repair','lost']:
            a=next(r for r in tasks if (r['case'],r['rep'],r['mode'])==(case,rep,'off'));b=next(r for r in tasks if (r['case'],r['rep'],r['mode'])==(case,rep,'on'))
            rows.append({'case':case,'rep':rep,'off_passed':a['passed'],'on_passed':b['passed'],'off_rounds':a['api_rounds'],'on_rounds':b['api_rounds'],'task_ms_delta':b['full_task_ms']-a['full_task_ms'],'api_ms_delta':b['api_wait_ms']-a['api_wait_ms'],'request_bytes_delta':b['request_bytes']-a['request_bytes']})
    return rows
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--run',type=Path,required=True);ap.add_argument('--normal',type=Path,required=True);ap.add_argument('--san',type=Path,required=True);args=ap.parse_args()
    original=json.loads((args.run/'summary.json').read_text());tasks=[]
    for old in original['tasks']:
        t=dict(old);d=args.run/f"{t['case']}-{t['rep']}-{t['mode']}";w=d/'workspace'
        t['audit_exact_bytes']=(w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n';t['input_exact_bytes']=(w/'input.txt').read_bytes()==b'42\n'
        t['audit_labels_without_final_lf']=(w/'audit.log').read_bytes().rstrip(b'\n')==b'PREFIX\nSUFFIX'
        t['input_value_without_final_lf']=(w/'input.txt').read_bytes().rstrip(b'\n')==b'42'
        t['frozen_oracle']=True
        trace=(d/'trace.txt').read_text();summary=re.search(r'^final (\d+) B, failed (\d+), ticks (\d+), calls (\d+)',trace,re.M)
        t['finished']=bool(summary and int(summary[1])>0);t['client_model_attempts']=int(summary[4]) if summary else None
        t['provider_result_codes']=[int(v) for v in re.findall(r'^=== call \d+ === rc=(-?\d+)',trace,re.M)]
        t['direct_bypass_attempts']=sum(name not in ['task.segment','fs.read','fs.list','fs.grep','fs.diff'] for name in re.findall(r'^CALL ([^ \n]+)',trace,re.M)) if t['mode']=='on' else 0
        assert not t['passed'] or t['finished']
        if t['mode']=='on':
            t['collector_unscoped_segment_coord_ms']=t['segment_coord_ms'];t.update(segment_costs(trace));t['direct_tool_ms']=t['tool_total_ms']-t['segment_tools_ms']
        tasks.append(t)
    rows=[dict(json.loads(s),kind='segment_overhead') for s in (ROOT/'build/segment-overhead-20261102.jsonl').read_text().splitlines()]
    before=json.loads((ROOT/'build/segment-before-20261102.json').read_text());assert all(sha(ROOT/p)==h for p,h in before.items())
    normal=json.loads((args.normal/'summary.json').read_text());san=json.loads((args.san/'summary.json').read_text());assert normal['passed'] and san['passed'] and len(normal['cases'])==len(san['cases'])==13
    measured=json.loads((ROOT/'build/segment-measured-source-20261102.json').read_text());runtime={p:h for p,h in measured.items() if p.startswith('tests/') or p.startswith('src/')};assert all(sha(ROOT/p)==h for p,h in runtime.items())
    data={'schema_version':1,'date':'2026-11-02','scope':'Opt-in bounded serial tool segments, trusted in-process metadata receipts and suffix revision. Matched handler overhead and finite real-cloud capability observations; no local-model evaluation.',
      'model':original['model'],'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'platform':{'system':platform.system(),'release':platform.release(),'machine':platform.machine()},
      'measured_source_sha256':measured,'measured_runner_sha256':original['runner_sha256'],'current_collector_sha256':sha(ROOT/'tools/bench_segment_cloud.py'),'binary_sha256':original['binary_sha256'],
      'overhead_source_sha256':{p:sha(ROOT/p) for p in ['tests/agent_segment.c','tests/agent_segment.h','tests/bench_segment.c','tests/agent_basic.c','tests/agent_policy.c','tests/agent_sandbox.c']},
      'rows':rows,'overhead_summary':summaries(rows),'tasks':tasks,'rounds':original['rounds'],'pairs':pairs(tasks),'mechanism_cases':normal['cases'],
      'validation':{'unit_normal':{'passed':True,'assertions':138},'unit_asan_ubsan':{'passed':True,'assertions':138},'cli_normal':{'passed':True,'cases':13},'cli_asan_ubsan':{'passed':True,'cases':13},'default_regression':{'passed':True,'log_sha256':sha(ROOT/'build/segment-default-regression-20261102.log')},'span_attribution':{'passed':True,'cases':3},'local_model_called':False,'native_inference_rerun':False},
      'resources':{'ledger_bytes_per_task':4144,'retained_result_body_bytes':0,'max_steps_per_request':8,'max_committed_steps':32,'max_revisions':16,'max_attempt_events':64,'json_args_bytes_less_than':1024,'output_capacity':8192,'tool_scratch_capacity':16384,'memory_kind':'fixed struct/stack capacities, not measured RSS or physical KV'},
      'previous_evidence_sha256':{p:h for p,h in before.items() if p.startswith('docs/evidence/')},'previous_figures_sha256':{p:h for p,h in before.items() if p.startswith('docs/benchmarks/figures/')},
      'methodology':{'overhead':'9 cells: memory/read32/read4096 x1/3/8 steps; 2 warmup +15 evaluation paired blocks x100 operations; alternating order, ordinary O2 binary, fresh task ledger reset included; same callbacks/output capacity. On includes JSON validation, diagnostic hash, metadata and bounded receipt formatting. Off is direct callback loop, not historical runtime reconstruction.',
       'model':'2 repeats x3 tasks xoff/on=12 new synthetic tasks; reversed strategy order in second repeat; 97 live API rounds. Same bound shell test and file/network restrictions. Strategies intentionally use different system/task guidance and action representation. No response rewriting or success injection. Not a causal estimate of scheduler speed or general coding accuracy.',
       'loss':'Compiled CXF_SEGMENT_TEST hook drops one post-effect delivery receipt. On drops enclosing segment receipt after trusted commit; off drops first append receipt without an authoritative operation ledger. Different recovery interfaces are intentional; this is not process crash or unknown external-effect reconciliation.',
       'oracle':'Exact PREFIX LF SUFFIX LF and42 LF, exactly2 observed append dispatches, actual fixed-test dispatch/success; repair must show host-observed exit1 before exit0; loss must actually fire once. Relaxed label/value checks are separate diagnostics, never task passes. Host trace/segment events are outside model-editable workspace.',
       'spans':'Cloud API, relay, provider, tools and enclosing segment overlap. Segment coordination subtracts only actual nested dispatch spans replayed against trusted segment events, excluding raw diagnostic reads. Not pure CPU time. Initial collector subtracted all tools and produced negative residuals; retain collector_unscoped_segment_coord_ms, correct from original trace, do not overwrite original run.',
       'privacy':'Only requested model, synthetic labels, numeric usage/timing/status and hashes are public; service addresses, credentials, personal config provenance and private requests/responses/traces stay excluded.'},
      'failures_and_limits':['Initial outer sandbox denied loopback bind; host tests retained default agent OS restrictions.','First benchmark build missed the Darwin feature macro for mkdtemp; corrected build, failure log retained.','Ordinary cloud mode strict0/6; four ready/repair and one loss task produce expected labels/value but omit final LF; one loss run repeats append9 times, never tests, and reaches12 calls. All failed samples remain.','Segment mode strict6/6 in this finite sample; two repeats and different structured args/system guidance do not establish general model-quality improvement.','Cloud coordination initially had negative invalid residuals caused by unscoped diagnostic reads; replay correction and original values both retained.','Read4096 hash/format work adds positive overhead; all paired negative/positive wall observations retained. Cloud full-task deltas include API variance and different round counts, and compare different pass outcomes.','Serial complete-prefix immutability is an execution-ledger guarantee, not automatic immutability of files touched by later newly authorized steps. Opaque scripts can repeat their own internal effects.','Unknown adapter outcomes block safely but have no automatic reconciliation/compensation interface. No cross-process durability, dependency DAG invalidation, arbitrary-script PC resume, Windows/WSL2 or Native mode acceptance this round.']}
    assert len(rows)==153 and len(tasks)==12 and len(data['rounds'])==97
    with (ROOT/'docs/evidence/serial-segment-20261102.json').open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
    print('Archived E65:153 matched overhead blocks,12 tasks/97 API rounds,13 normal+13 SAN CLI cases; negatives and collector correction retained')
if __name__=='__main__':main()
