"""Accounting by token position and paired summaries for the E122 acceptance."""
from math import ceil
from statistics import median


def common(a,b):
    return next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))


def divide(start,end,cuts):
    log_start,log_end,known_end,source_end=cuts
    if not 0<=log_start<=log_end<=known_end<=source_end or not 0<=start<=end:
        raise ValueError('invalid token interval')
    def overlap(a,b):
        return max(0,min(end,b)-max(start,a))
    log=overlap(log_start,log_end)
    return dict(log=log,other_known=overlap(0,known_end)-log,windows=overlap(known_end,source_end),
                footer=max(0,end-max(start,source_end)))


def totals(row,cuts):
    sums=dict.fromkeys(('log','other_known','windows','footer'),0)
    for draft in row['drafts']:
        if draft['at_ns']>=row['seen_done_ns']:
            continue
        assert draft['end']-draft['begin']==draft['evaluated']
        for k,n in divide(draft['begin'],draft['end'],cuts).items():
            sums[k]+=n
    assert sums['footer']==0
    return sums


def p95(values):
    return sorted(values)[ceil(.95*len(values))-1]


def summarize(data):
    result=[]
    for width in (1,2):
        group=[r for r in data['rows'] if r['width']==width]
        keys={r['pair_id'] for r in group}
        assert len(keys)==len(group)==20
        for mode in ('adaptive','wait_all'):
            waves=[p for p in data['phases'] if p['width']==width and p['mode']==mode.replace('_','-')]
            assert len(waves)==20//width and all(len(p['keys'])==width for p in waves)
            assert {k for p in waves for k in p['keys']}==keys
            seconds=sum(p['span_ns'] for p in waves)/1e9
            good=0
            early=[]
            for r in group:
                x=r[mode]
                assert x['early']==totals(x,r['cuts'])
                if mode=='wait_all':
                    assert not x['drafts'] and x['reused']==0
                grade=data['grades']
                good+=grade[r['windows_sha']]['correct'] and grade[x['answer_sha']]['correct']
                early.append(x['early'])
            saved=[r['wait_all']['task_ms']-r['adaptive']['task_ms'] for r in group]
            result.append(dict(width=width,mode=mode,n=len(group),good=good,correct_min=60*good/seconds,
                first=p95([r[mode]['first_ms'] for r in group]),task=p95([r[mode]['task_ms'] for r in group]),
                median_saved=median(saved),wins=sum(n>0 for n in saved),over370=sum(n>=370 for n in saved),
                token_matches=sum(r['adaptive']['ids']==r['wait_all']['ids'] for r in group),
                early={k:[min(v[k] for v in early),median(v[k] for v in early),max(v[k] for v in early)]
                       for k in ('log','other_known','windows')},
                jitter_ms=max(r['wait_all']['replay_jitter_ns'] for r in group)/1e6))
    return result
