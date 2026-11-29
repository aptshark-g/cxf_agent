"""Validation and summaries for the paired live Flash length experiment."""
from collections import defaultdict
from math import ceil
from statistics import median

BANDS = ('1–199','200–549','550+')
METRICS = ('first_ms','after_end_ms','task_ms')


def p95(items):
    ordered=sorted(items)
    return ordered[ceil(.95*len(ordered))-1]


def summaries(evidence):
    if evidence['upstream']!='DeepSeek Flash HTTPS':
        raise ValueError('online evidence required')
    pairs=defaultdict(dict)
    grouped=defaultdict(list)
    for row in evidence['rows']:
        pair=pairs[row['block'],row['requested_lines']]
        mode=row['mode']
        if mode in pair:
            raise ValueError('duplicate arm')
        pair[mode]=row
        n=row['provider_tokens']
        assert type(n) is int and n>0 and row['band']==BANDS[0 if n<200 else 1 if n<550 else 2]
        assert row['warmup']==(row['block']==0)
        assert 0 <= row['after_end_ms'] <= row['first_ms'] <= row['task_ms']
    for pair in pairs.values():
        live,baseline=pair['adaptive'],pair['wait-all']
        assert all(live[k]==baseline[k] for k in ('provider_tokens','capture_sha256','input_sha256',
                                                  'output_ids','answer_sha256','frames','body_sha256'))
        assert baseline['reused']==baseline['early']==0
        assert live['reused']+live['evaluated']==baseline['evaluated']
        if not live['warmup']:
            grouped[live['band']].append((live,baseline))
    out=[]
    for key in BANDS:
        group=grouped[key]
        if not group:
            raise ValueError('empty actual length band')
        counts=[r['provider_tokens'] for r,_ in group]
        out.append(dict(band=key,n=len(group),tokens=median(counts),low=min(counts),high=max(counts),
            early=sum(r['early']>0 for r,_ in group),faster=sum(r['task_ms']<b['task_ms'] for r,b in group),
            jitter=max(b['max_replay_jitter_ms'] for _,b in group),
            **{mode:{k:p95(r[i][k] for r in group) for k in METRICS}
               for i,mode in enumerate(('adaptive','wait-all'))}))
    return out
