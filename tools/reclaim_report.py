"""Validate ordered two-request waves and summarize phase-level footprint and rates."""
from math import ceil


def metrics(data):
    assert data['cloud_requests']==0 and len(data['rows'])==88
    assert [p['mode'] for p in data['phases']]==['whole','tail','tail','whole']
    result=[]
    for mode in ('whole','tail'):
        phases=[p for p in data['phases'] if p['mode']==mode]
        measured=[]
        for p in phases:
            assert p['model_loads']==1 and p['peak_bytes']>0
            group=[r for r in data['rows'] if r['block']==p['block']]
            assert len(group)==22
            previous_end=0
            for pair in range(11):
                a,b=sorted((r for r in group if r['pair']==pair),key=lambda r:r['role'])
                assert (a['role'],b['role'])==('alpha','bravo')
                assert previous_end<=a['start_ns']<=b['start_ns']<b['end_ns']<=a['end_ns']
                previous_end=a['end_ns']
                for r in (a,b):
                    assert r['mode']==mode and r['warmup']==(pair==0)
                    assert r['task_ms']==(r['end_ns']-r['start_ns'])/1e6
                    assert r['reused']+r['evaluated']==r['prompt_tokens']
                    assert all(r[k]==v for k,v in data['references'][r['role']].items())
                keep=2080-b['prompt_tokens']-32 if mode=='tail' else 0
                assert a['reused']==keep and b['peer_evicted']==a['prefill_evaluated']-keep
                assert b['prefill_evaluated']==b['reused'] and a['peer_evicted']==0
            formal=[r for r in group if not r['warmup']]
            assert p['span_ns']==max(r['end_ns'] for r in formal)-min(r['start_ns'] for r in formal)
            measured.extend(formal)
        def constant(role,key):
            value,={r[key] for r in measured if r['role']==role}
            return value
        times=sorted(r['task_ms'] for r in measured)
        result.append(dict(mode=mode,freed=constant('bravo','peer_evicted'),kept=constant('alpha','reused'),
                 evaluated=constant('alpha','evaluated'),n=len(times),rate=len(times)*1e9/sum(p['span_ns'] for p in phases),
                 p95=times[ceil(.95*len(times))-1],peak=max(p['peak_bytes'] for p in phases)/2**20))
    return result
