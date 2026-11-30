"""E124. Positive differences are additional time in the stream arm."""
from math import ceil
from statistics import median

MODES = ('known','stream')
PASSES = ('e123','stock_1','probe','stock_2')


def stages(x):
    terminal = x['seen_done_ns']/1e6
    return dict(terminal_ms=terminal,to_first_ms=x['first_ms']-terminal,
                after_first_ms=x['task_ms']-x['first_ms'],task_ms=x['task_ms'])


def overlap_ms(start,end,left,right):
    return max(0,min(end,right)-max(start,left))/1e6


def profile(x, peer):
    final = x['work'][-1]
    start, end = final['lock_requested_ns'], final['lock_acquired_ns']
    eof = final['native_terminal_ns']
    first = final['first_emitted_ns']
    tail = (final['hold_observed_ns']-first)/1e6
    assert eof<=start<=end<=first<=final['hold_observed_ns']
    # These intersect only the wait for the final engine lock, not the whole SSE stream.
    def held(w):
        return overlap_ms(start,end,w['lock_acquired_ns'],w['hold_observed_ns'])
    peer_final = peer['work'][-1]
    peer_first = peer_final['first_emitted_ns']
    waits = dict(peer_draft_ms=sum(held(w) for w in peer['work'][:-1]),
                 peer_final_prefill_ms=overlap_ms(start,end,peer_final['lock_acquired_ns'],peer_first),
                 peer_generation_ms=overlap_ms(start,end,peer_first,peer_final['hold_observed_ns']))
    wait = (end-start)/1e6
    rest = wait-sum(waits.values())
    assert rest >= -1e-6
    sync = final['tail_sync_ns']/1e6
    decode = final['tail_decode_ns']/1e6
    assert sync+decode<=tail
    draft_wait=sum(w['lock_acquired_ns']-w['lock_requested_ns'] for w in x['work'][:-1])/1e6
    return dict(**waits,draft_lock_wait_ms=draft_wait,lock_wait_ms=wait,lock_other_ms=max(rest,0),terminal_to_request_ms=(start-eof)/1e6,
                own_draft_after_eof_ms=sum(overlap_ms(eof,start,w['lock_acquired_ns'],w['hold_observed_ns']) for w in x['work'][:-1]),
                final_prefill_ms=final['prefill_ns']/1e6,tail_decode_ms=decode,
                tail_sync_ms=sync,tail_sync_cpu_ms=final['tail_sync_cpu_ns']/1e6,
                tail_other_ms=tail-sync-decode,tail_wall_ms=tail)


def per_sample(data):
    result=[]
    for r in data['rows']:
        for step in PASSES:
            a,b=(r[step][m] for m in MODES)
            ka,sb=stages(a),stages(b)
            item=dict(sample_id=r['sample_id'],run=step,**{k:sb[k]-ka[k] for k in ka})
            for m,x in zip(MODES,(a,b)):
                item[m+'_task_ms']=x['task_ms']
                item[m+'_reused']=x['reused']
                item[m+'_extra_evaluations']=x['extra_evaluations']
            if step=='probe':
                for k in a['profile']:
                    item[k]=b['profile'][k]-a['profile'][k]
            result.append(item)
    return result


def summaries(data):
    result=[]
    for step in PASSES:
        for mode in MODES:
            rows=sorted(data['rows'],key=lambda r:r[step][mode]['task_ms'])
            point=rows[ceil(.95*len(rows))-1]
            good=sum(r[step][mode]['correct'] for r in rows)
            seconds=sum(w['span_ns'] for w in data['waves'] if (w['run'],w['mode'])==(step,mode))/1e9
            result.append(dict(run=step,mode=mode,p95_id=point['sample_id'],task_p95_ms=point[step][mode]['task_ms'],
                good=good,per_min=60*good/seconds,extra_evaluations=sum(r[step][mode]['extra_evaluations'] for r in rows),
                matching=sum(r[step][mode]['ids']==r['e123']['known']['ids'] for r in rows),
                slower=sum(r[step]['stream']['task_ms']>r[step]['known']['task_ms'] for r in rows),
                paired_delta_ms=median(r[step]['stream']['task_ms']-r[step]['known']['task_ms'] for r in rows)))
    return result
