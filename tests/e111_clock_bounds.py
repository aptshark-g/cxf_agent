"""Estimate the historical per-process epoch difference from the original APFS journals.

This is a conditional reconstruction using causal file creates on the original
Mac. These timestamps are not part of any new run's performance measurements.
"""
from pathlib import Path
import json
import math


def read(path):
    return json.loads(path.read_bytes())


def born(path):
    # Float birthtime may lose sub-microsecond precision at the epoch. Each
    # interval is expanded below; only differences are published.
    return round(path.stat().st_birthtime * 1e9)


def reconstruct(folder, evidence):
    refs={(r['block'],r['requested_lines'],r['mode']):r for r in evidence['rows']}
    journals=sorted(folder.glob('b*/*.source.json'),key=born)
    groups=[]
    previous=None
    for journal in journals:
        pair=journal.parent
        mode=journal.name.split('.')[0]
        src=read(journal)
        end=src['end_ns']
        if previous is None or end<previous:
            groups.append([])
        previous=end
        b,n=pair.name.split('-')
        ref=refs[int(b[1:]),int(n[1:]),mode]
        tail=read(pair/'capture.json')['frames'][-1][0]
        first=end+round(ref['after_end_ms']*1e6)
        start=first-round(ref['first_ms']*1e6)
        finish=start+round(ref['task_ms']*1e6)
        # started created before gateway timing begins; source journal created
        # after the terminal is sent. Replay's end offset can deviate by jitter.
        lo=born(pair/(mode+'.started'))-end+tail-math.ceil(src['jitter_ms']*1e6)
        hi=born(journal)-end
        answer=pair/(mode+'.json')
        groups[-1].append(dict(glo=lo,ghi=hi,start=start,chi=born(answer)-finish,
                               birth=born(answer),ref=ref))
    if len(groups)!=2 or sum(map(len,groups))!=len(refs):
        raise ValueError('expected both original E111 process lifetimes')
    results=[]
    for group in groups:
        estimates=[]
        for a,b in zip(group[::2],group[1::2]):
            ra,rb=a['ref'],b['ref']
            if (ra['block'],ra['requested_lines'],ra['mode'],rb['mode'])!=(rb['block'],rb['requested_lines'],'adaptive','wait-all'):
                raise ValueError('pair order changed')
            # Use only two neighboring trials. APFS uses calendar time, which
            # can slowly slew relative to the monotonic clock over a long run.
            clo=a['birth']-b['start']
            chi=min(a['chi'],b['chi'])
            glo=max(a['glo'],b['glo'])
            ghi=min(a['ghi'],b['ghi'])
            if glo>ghi+2000 or clo>chi+2000:
                raise ValueError('inconsistent filesystem clock bounds')
            lower=(glo-chi)/1e6-.004
            upper=(ghi-clo)/1e6+.004
            if ra['provider_tokens']==954 and not ra['warmup']:
                estimates.append(dict(block=ra['block'],old_ms=ra['after_end_ms'],bias_low_ms=lower,
                                 bias_high_ms=upper,corrected_low_ms=ra['after_end_ms']-upper,
                                 corrected_high_ms=ra['after_end_ms']-lower))
        results.append(dict(arms=len(group),long_rows=estimates))
    return results
