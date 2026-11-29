#!/usr/bin/env python3
"""Replay E67 numeric evidence; no build, provider or private log access."""
import statistics
def spread(xs):return dict(n=len(xs),median=statistics.median(xs),min=min(xs),max=max(xs))
def summarize(d):
    summary=[];pairs=[];paired=[]
    rows=d['rows']
    for case in sorted({r['case'] for r in rows}):
        for mode in ['before','current']:
            g=[r for r in rows if (r['case'],r['mode'],r['warmup'])==(case,mode,False)]
            summary.append(dict(case=case,mode=mode,wall_us=spread([r['wall_ns']/r['iterations']/1000 for r in g]),thread_cpu_us=spread([r['thread_cpu_ns']/r['iterations']/1000 for r in g])))
        group=[]
        for block in sorted({r['block'] for r in rows if r['case']==case and not r['warmup']}):
            a=next(r for r in rows if (r['case'],r['block'],r['mode'])==(case,block,'before'));b=next(r for r in rows if (r['case'],r['block'],r['mode'])==(case,block,'current'))
            x=a['wall_ns']/a['iterations']/1000;y=b['wall_ns']/b['iterations']/1000
            r=dict(case=case,block=block,before_us=x,current_us=y,delta_us=y-x,ratio=y/x);pairs.append(r);group.append(r)
        paired.append(dict(case=case,delta_us=spread([r['delta_us'] for r in group]),slower=sum(r['delta_us']>0 for r in group),ratio=spread([r['ratio'] for r in group])))
    end=[];end_summary=[]
    for run,case in sorted({(r['run'],r['case']) for r in d['cli_rows']}):
        group=[]
        for block in sorted({r['block'] for r in d['cli_rows'] if (r['run'],r['case'],r['warmup'])==(run,case,False)}):
            a=next(r for r in d['cli_rows'] if (r['run'],r['case'],r['block'],r['mode'])==(run,case,block,'before'));b=next(r for r in d['cli_rows'] if (r['run'],r['case'],r['block'],r['mode'])==(run,case,block,'current'))
            assert a['request_body_sha256']==b['request_body_sha256']
            r=dict(run=run,case=case,block=block,**{k+'_delta':b[k]-a[k] for k in ['full_cli_ms','provider_ms','tool_ms','request_bytes']});end.append(r);group.append(r)
        item=dict(run=run,case=case,slower=sum(r['full_cli_ms_delta']>0 for r in group))
        for k in ['full_cli_ms_delta','provider_ms_delta','tool_ms_delta']:item[k]=spread([r[k] for r in group])
        for mode in ['before','current']:item[mode+'_full_cli_ms']=spread([r['full_cli_ms'] for r in d['cli_rows'] if (r['run'],r['case'],r['mode'],r['warmup'])==(run,case,mode,False)])
        end_summary.append(item)
    memory=[]
    for case,mode in sorted({(r['case'],r['mode']) for r in d['memory']}):
        g=[r for r in d['memory'] if (r['case'],r['mode'])==(case,mode)]
        memory.append(dict(case=case,mode=mode,process_max_rss_bytes=spread([r['process_max_rss_bytes'] for r in g]),retained_heap_delta_bytes=spread([r['heap_after_parse']-r['heap_before'] for r in g]),sampled_peak_delta_bytes=spread([r['heap_sampled_peak']-r['heap_before'] for r in g])))
    cli_memory=[]
    for case,mode in sorted({(r['case'],r['mode']) for r in d['cli_memory']}):
        cli_memory.append(dict(case=case,mode=mode,process_max_rss_bytes=spread([r['process_max_rss_bytes'] for r in d['cli_memory'] if (r['case'],r['mode'])==(case,mode)])))
    return dict(micro_summary=summary,micro_pairs=pairs,micro_paired_summary=paired,cli_pairs=end,cli_summary=end_summary,memory_summary=memory,cli_memory_summary=cli_memory)
