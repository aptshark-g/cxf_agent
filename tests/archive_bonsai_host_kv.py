"""Archive only synthetic workflow receipts, resource counters and measured build identities."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from bench_bonsai_host_kv import ORDER
from test_bonsai_window_lan import assess, FIRST, SECOND, OTHER, ROOT
sys.path.insert(0,str(ROOT/'tools'))
from analyze_bonsai_host_kv import contrast, gpu_summary


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def allocation_log(lines,budget):
    state=next(re.search(r'host state pinned \| ([\d.]+ (?:MiB|GiB))',s).group(1)
               for s in lines if 'host state pinned |' in s)
    cache=next(re.search(r'host (\d+) states, ([\d.]+) (B|MiB|GiB) KV',s) for s in lines if 'context cache |' in s)
    actual=float(cache[2])*{'B':1,'MiB':2**20,'GiB':2**30}[cache[3]]
    if actual!=budget*2**20:
        raise ValueError('engine-reported KV differs from requested budget')
    return dict(engine_host_state=state,engine_host_states=int(cache[1]),engine_host_kv_bytes=int(actual))


def archive(run,identity,pilots,failed_ready=None,interrupted=None,unaligned=None):
    baseline=ROOT/'docs/evidence/bonsai-window-memory-20261126.json'
    e98=json.loads(baseline.read_text())
    case_path=ROOT/'docs/validation/bonsai-window-tools-20261126.json'
    case=json.loads(case_path.read_text())['requests']
    loading=[r['elapsed_ms'] for r in e98['rows'] if r['phase']=='load']
    gap_start,gap_end=max(zip(loading,loading[1:]),key=lambda t:t[1]-t[0])
    machine=json.loads(identity.read_text(encoding='utf-8-sig'))
    assert machine['engine'].lower()==e98['engine_sha256'] and machine['model'].lower()==e98['model_sha256']
    assert machine['running']==0
    arms, observations, receipts=[],{},[]
    settings=None
    for n,budget in enumerate(ORDER,1):
        folder=run/f'{n}-{budget}'
        data=json.loads((folder/'monitor.json').read_text())
        assert data['gpu_clock']=='Windows QueryPerformanceCounter, system epoch'
        assert abs(data['gpu_load']['nvml'][0][2]-data['armed_gpu_bytes'])<=16*2**20
        wf=json.loads((folder/'workflow.json').read_text())
        args=data['options'].copy()
        i=args.index('--host-kv-mib')+1
        assert int(args[i])==budget==data['host_kv_mib']
        args[i]='<budget>'
        if settings is None: settings=args
        assert args==settings and data['weight_file_bytes']==e98['weight_file_bytes']
        for field,flag in (('context','--max-context'),('kv_capacity','--kv-capacity'),('kv_dtype','--kv-dtype'),
                           ('slots','--max-concurrency'),('prefill_chunk','--prefill-chunk'),('spec','--spec'),
                           ('draft_tokens','--draft-tokens')):
            assert args[args.index(flag)+1]==str(e98['configuration'][field])
        assert data['owned_process_exited']
        checks=assess(wf['turns'],data['wire'],wf['switched_back'],wf['final_bytes'])
        assert all(checks[k] for k in ('first_wrote_blue','switched_back','first_request_retained',
                                      'window_isolation','paired_write_in_second','paired_test_receipt'))
        assert (checks['successful_writes'],checks['second_write_attempts'],checks['second_test_dispatches'],checks['final_bytes'])==(1,0,1,'BLUE')
        assert len(data['wire'])==5 and all(r['status']==200 for r in data['wire'])
        assert all(q in [m['content'] for r in data['wire'] for m in r['messages'] if m['role']=='user'] for q in (FIRST,OTHER,SECOND))
        requests_equal=[]
        outputs_equal=[]
        for expected,actual in zip(case,data['wire']):
            system=[hashlib.sha256(m['content'].encode()).hexdigest() for m in actual['messages'] if m['role']=='system']
            messages=[m for m in actual['messages'] if m['role']!='system']
            requests_equal.append(expected['system_sha256']==system and expected['tools']==actual['tools']
                                  and expected['messages']==messages)
            outputs_equal.append(expected['answer']==actual['reply'] and
                                 [c['function'] for c in expected['returned_tool_calls'] or []]==
                                 [c['function'] for c in actual['calls'] or []])
        receipts.append(dict(run=n,host_kv_mib=budget,checks=checks,
                             e98_messages_and_tool_names_equal=requests_equal,
                             e98_answers_and_function_calls_equal=outputs_equal,
                             turns=[dict(receipts=t['receipts'],trace_sha256=t['trace_sha256']) for t in wf['turns']],
                             system_sha256=hashlib.sha256(data['wire'][0]['messages'][0]['content'].encode()).hexdigest(),
                             private_capture_sha256=digest(folder/'monitor.json')))
        ready,after=data['ready_counters'],data['after_counters']
        assert ready['engine_processes']==after['engine_processes']==1
        row=dict(kind='host_kv_budget',run=n,block=1 if n<=3 else 2,host_kv_mib=budget,load_us=data['load_us'],
                 peak_ws_bytes=data['process_peak_ws_bytes'],ready_ws_bytes=ready['working_set_bytes'],
                 after_ws_bytes=after['working_set_bytes'],after_private_ws_bytes=after['private_working_set_bytes'],
                 after_commit_bytes=after['private_commit_bytes'],ready_shared_bytes=ready['shared_gpu_bytes'],
                 after_shared_bytes=after['shared_gpu_bytes'],after_dedicated_bytes=after['dedicated_gpu_bytes'],
                 gpu_before_bytes=data['before_gpu_bytes'],gpu_armed_bytes=data['armed_gpu_bytes'],
                 gpu_after_unload_bytes=data['after_unload_gpu_bytes'],
                 **allocation_log(data['engine_memory_log'],budget))
        for kind,samples in data['gpu_load'].items():
            stats=gpu_summary(samples,data['load_us'])
            row.update({kind+'_'+k:v for k,v in stats.items()})
            in_gap=[v for _,b,v in samples if gap_start*1000<=b<=min(data['load_us'],gap_end*1000)]
            row[kind+'_samples_in_e98_gap']=len(in_gap)
            row[kind+'_min_bytes_in_e98_gap']=min(in_gap,default=None)
            row[kind+'_max_bytes_in_e98_gap']=max(in_gap,default=None)
        allocations=[s.split(' INFO ',1)[-1].strip() for s in data['engine_memory_log']
                     if re.search(r'host (?:state|kv) pinned \||context cache \|',s,re.I)]
        observations[str(n)]=dict(gpu=data['gpu_load'],cpu=[[r[0],r[1],r[2],r[3],r[5]] for r in data['rows']],
                                  ready=ready,after=after,allocation_log=allocations)
        arms.append(row)
    assert len({r['system_sha256'] for r in receipts})==1
    sources=['tests/bonsai_gpu_probe.py','tests/bonsai_window_monitor.py',
             'tests/check_bonsai_residency.py','tests/test_bonsai_window_lan.py','tools/launch_tui.py','build/agentctl']
    pilot_results=[]
    for path in sorted(pilots.glob('*/monitor.json')):
        d=json.loads(path.read_text())
        pilot_results.append(dict(host_kv_mib=d['host_kv_mib'],idle_gpu_bytes=d['before_gpu_bytes'],
                                  armed_gpu_bytes=d['gpu_load']['nvml'][0][2],after_unload_gpu_bytes=d['after_unload_gpu_bytes'],
                                  owned_engine_exited=d['owned_process_exited'],capture_sha256=digest(path)))
    excluded=[]
    for path in failed_ready or ():
        failed=json.loads(path.read_text())
        assert not failed['wire'] and failed['owned_process_exited']
        excluded.append(dict(reason='First window health check disconnected before user input. No inference requests or file effects; the owned engine exited.',
                             host_kv_mib=failed['host_kv_mib'],capture_sha256=digest(path)))
    for budget,log in interrupted or ():
        path=Path(log)
        assert 'timed out' in path.read_text().lower()
        assert set(p.name for p in path.parent.iterdir())=={path.name}
        excluded.append(dict(reason='SSH timed out before controller received ready or opened its test fixture. Independent check found no NInfer process before resuming the unstarted workflow.',
                             host_kv_mib=int(budget),capture_sha256=digest(path)))
    clock_diagnostics=[]
    if unaligned:
        for n,budget in enumerate(ORDER,1):
            path=unaligned/f'{n}-{budget}'/'monitor.json'
            old=json.loads(path.read_text())
            assert not old.get('gpu_clock') and old['owned_process_exited'] and len(old['wire'])==5
            clock_diagnostics.append(dict(host_kv_mib=budget,capture_sha256=digest(path),
                                          peak_ws_bytes=old['process_peak_ws_bytes'],after_shared_bytes=old['after_counters']['shared_gpu_bytes'],
                                          armed_nvml_bytes=old['armed_gpu_bytes'],first_trimmed_nvml_bytes=old['gpu_load']['nvml'][0][2]))
    return dict(experiment='E99',measured_on='2026-11-26',scope='Six independent E98 workflows on one Windows GPU; only the engine host KV budget changes.',
                hardware=e98['hardware'],model=e98['model'],model_sha256=machine['model'].lower(),
                engine_sha256=machine['engine'].lower(),weight_file_bytes=e98['weight_file_bytes'],
                e98_sha256=digest(baseline),e98_fixture_sha256=digest(case_path),
                e98_load_gap_ms=[gap_start,gap_end],engine_options=settings,order_mib=list(ORDER),
                measured_sources_sha256={p:digest(ROOT/p) for p in sources},engine_processes_after_sweep=machine['running'],
                final_device=machine['gpu'],rows=arms,paired=contrast(arms),workflows=receipts,
                excluded_pilots=dict(reason='Adapter discovery initialized CUDA in a long-lived sampler. Formal runs isolate discovery in a separate process, wait for it to exit and check whole-card memory before starting the engine.',
                                     runs=pilot_results),
                excluded_readiness_attempts=excluded,
                excluded_clock_sweep=dict(reason='Python 3.9 on Windows subtracts a process-specific epoch in perf_counter_ns. The trimmed GPU observations cannot be positioned relative to the parent launch. These diagnostic runs contribute to none of the formal means or loading curves.',runs=clock_diagnostics),
                sampling=dict(gpu=['call_start_us','call_end_us','adapter_bytes'],cpu=['elapsed_ms','phase','working_set_bytes','private_commit_bytes','lifetime_peak_ws_bytes'],
                              clock='Windows QPC relative to each launch. First and last GPU rows bracket loading; separate processes for NVML v1 and WDDM adapter dedicated usage.',
                              coverage='Maximum observation gap from previous call start to next call end, including load boundaries. The counters have distinct accounting and may refresh more slowly than reads.'),
                limits=['Two independent runs per budget with a short fixed workload and one slot. Differences describe sensitivity to budget.',
                        'Process working set, virtual commit, WDDM shared/dedicated and whole-card GPU counters are not additive. Allocation contents and weight replicas are not identified by these counters.'],
                observations=observations)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('run',type=Path)
    ap.add_argument('identity',type=Path)
    ap.add_argument('pilots',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--failed-ready',type=Path,action='append')
    ap.add_argument('--interrupted-before-ready',nargs=2,action='append',metavar=('MIB','STDERR'))
    ap.add_argument('--unaligned-clock-sweep',type=Path)
    args=ap.parse_args()
    data=archive(args.run,args.identity,args.pilots,args.failed_ready,args.interrupted_before_ready,args.unaligned_clock_sweep)
    # Keep labeled experiment metadata readable, and store raw time series compactly.
    obs=data.pop('observations')
    text=json.dumps(data,ensure_ascii=False,indent=2).rstrip()[:-1].rstrip()
    lines=[text+',','  "observations": {']
    for i,(k,v) in enumerate(obs.items()):
        lines.append('    '+json.dumps(k)+': '+json.dumps(v,separators=(',',':'))+(',' if i+1<len(obs) else ''))
    with args.out.open('x') as f: f.write('\n'.join(lines)+'\n  }\n}\n')


if __name__=='__main__':
    main()
