#!/usr/bin/env python3
"""Offline E68 accounting. Positive candidate-minus-control means slower."""
import statistics
def spread(xs):return dict(n=len(xs),median=statistics.median(xs),min=min(xs),max=max(xs))
def parts(r):
    d={k:r[k] for k in ['full_cli_ms','popen_call_ms','provider_ms','tool_ms','test_ms','before_main_ms','startup_ms','task_scope_ms','exit_capture_ms'] if k in r}
    js=r['profiles']['json'];ts=r['profiles']['tool']
    if js:
        for field in ['wall_ns','cpu_ns','read_ns','read_cpu_ns','release_ns','release_cpu_ns','alloc_ns','free_ns','alloc_cpu_ns','free_cpu_ns']:
            d['json_'+field.replace('_ns','_ms')]=sum(j[field] for j in js)/1e6
        d['json_allocator_ms']=d['json_alloc_ms']+d['json_free_ms']
    if ts:
        assert len(ts)==1;t=ts[0]
        d.update(spawn_ms=(t['spawn_end_raw_ns']-t['spawn_begin_raw_ns'])/1e6,eof_wait_ms=t['eof_poll_ns']/1e6,parent_cpu_ms=t['parent_cpu_ns']/1e6,child_cpu_ms=t['child_cpu_ns']/1e6,prepare_ms=t['prepare_ns']/1e6,cleanup_ms=t['cleanup_ns']/1e6)
        if t['witness']:
            assert t['child_enter_raw_ns']>=t['spawn_begin_raw_ns'] and t['child_end_raw_ns']>=t['child_enter_raw_ns']
            d.update(launch_to_main_ms=(t['child_enter_raw_ns']-t['spawn_begin_raw_ns'])/1e6,body_ms=(t['child_end_raw_ns']-t['child_enter_raw_ns'])/1e6,body_cpu_ms=t['child_body_cpu_ns']/1e6)
    return d
def diagnostics_summary(rows):
    out=[]
    for stage,case,arm in sorted({(r['stage'],r['case'],r['arm']) for r in rows}):
        group=[parts(r) for r in rows if (r['stage'],r['case'],r['arm'],r['warmup'])==(stage,case,arm,False)]
        out.append(dict(stage=stage,case=case,arm=arm,**{k:spread([r[k] for r in group]) for k in sorted(set.intersection(*(set(r) for r in group)))}))
    return out
def diagnostic_pairs(rows):
    out=[]
    for stage,case,block in sorted({(r['stage'],r['case'],r['block']) for r in rows if not r['warmup']}):
        group={r['arm']:r for r in rows if (r['stage'],r['case'],r['block'])==(stage,case,block)}
        for control,candidate,scope in [('heap_poll','heap_event','event_only_profiled'),('heap_poll','pool_poll','pool_plus_removed_allocator_observation'),('heap_event','pool_event','pool_plus_removed_allocator_observation'),('plain','heap_poll','observer_and_stack_frame')]:
            a=parts(group[control]);b=parts(group[candidate]);out.append(dict(stage=stage,case=case,block=block,control=control,candidate=candidate,scope=scope,**{k+'_delta':b[k]-a[k] for k in sorted(set(a)&set(b))}))
    return out
def fresh_pairs(rows):
    out=[]
    for run,case,block in sorted({(r['run'],r['case'],r['block']) for r in rows if not r['warmup']}):
        a=next(r for r in rows if (r['run'],r['case'],r['block'],r['arm'])==(run,case,block,'poll'));b=next(r for r in rows if (r['run'],r['case'],r['block'],r['arm'])==(run,case,block,'event'))
        assert a['request_body_sha256']==b['request_body_sha256']
        out.append(dict(run=run,case=case,block=block,**{k+'_delta':b[k]-a[k] for k in ['full_cli_ms','popen_call_ms','provider_ms','tool_ms','test_ms','request_bytes']}))
    return out
def fresh_summary(rows,pairs):
    out=[]
    for run,case in sorted({(r['run'],r['case']) for r in pairs}):
        group=[r for r in pairs if (r['run'],r['case'])==(run,case)]
        d=dict(run=run,case=case,slower=sum(r['full_cli_ms_delta']>0 for r in group))
        for k in ['full_cli_ms_delta','popen_call_ms_delta','provider_ms_delta','tool_ms_delta','test_ms_delta']:d[k]=spread([r[k] for r in group])
        for arm in ['poll','event']:d[arm+'_full_cli_ms']=spread([r['full_cli_ms'] for r in rows if (r['run'],r['case'],r['arm'],r['warmup'])==(run,case,arm,False)])
        out.append(d)
    return out
def micro_summary(rows):
    out=[]
    for stage,case,arm in sorted({(r['stage'],r['case'],r['arm']) for r in rows}):
        group=[r for r in rows if (r['stage'],r['case'],r['arm'],r['warmup'])==(stage,case,arm,False)]
        out.append(dict(stage=stage,case=case,arm=arm,wall_us=spread([r['wall_ns']/r['iterations']/1000 for r in group]),thread_cpu_us=spread([r['thread_cpu_ns']/r['iterations']/1000 for r in group])))
    return out
def micro_pairs(rows):
    out=[]
    for stage,case,block in sorted({(r['stage'],r['case'],r['block']) for r in rows if not r['warmup']}):
        arms={r['arm']:r for r in rows if (r['stage'],r['case'],r['block'])==(stage,case,block)}
        heap='heap_quiet' if 'heap_quiet' in arms else 'heap_poll';pool='pool_quiet' if 'pool_quiet' in arms else 'pool_poll'
        a=arms[heap];b=arms[pool];x=a['wall_ns']/a['iterations']/1000;y=b['wall_ns']/b['iterations']/1000
        out.append(dict(stage=stage,case=case,block=block,heap_us=x,pool_us=y,pool_minus_heap_us=y-x))
    return out
def cold_summary(rows):
    out=[]
    for stage in ['copied_per_block','reused_payload']:
        for first in [True,False]:
            group=[parts(r) for r in rows if r['stage']==stage and r['case']=='tiny' and not r['warmup'] and (r['order']==0)==first and r['profiles']['tool']]
            out.append(dict(stage=stage,first_in_block=first,launch_to_main_ms=spread([r['launch_to_main_ms'] for r in group]),body_ms=spread([r['body_ms'] for r in group]),child_cpu_ms=spread([r['child_cpu_ms'] for r in group])))
    return out
def summarize(d):
    pairs=fresh_pairs(d['rows'])
    return dict(diagnostic_summary=diagnostics_summary(d['diagnostic_rows']),diagnostic_pairs=diagnostic_pairs(d['diagnostic_rows']),fresh_pairs=pairs,fresh_summary=fresh_summary(d['rows'],pairs),micro_summary=micro_summary(d['micro_rows']),micro_pairs=micro_pairs(d['micro_rows']),cold_summary=cold_summary(d['diagnostic_rows']))
