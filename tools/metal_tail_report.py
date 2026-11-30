"""E125: partition one native token's sync interval in Metal's host time domain."""
from collections import Counter
from math import ceil
from statistics import median

MODES = ('known','stream')
PARTS = ('gpu','queued','delivery','handler','return_wait','post_other','uncovered')


def split_sync(t):
    """Commands: id, queue, commit, commit return, GPU begin/end, notification begin/end.
    Waits: command id, entry status, wait begin/end. Times are integer ns from token emission.
    """
    cmds, waits = t['commands'],t['waits']
    begin,end = t['sync']
    assert 0<=begin<=end<=t['interval_ns'] and cmds
    by_id={c[0]:c for c in cmds}
    assert len(by_id)==len(cmds)
    last=max(c[5] for c in cmds)
    cuts={begin,end}
    for c in cmds:
        assert c[2]<=c[3] and c[4]<=c[5]
        cuts.update(v for v in c[2:] if v is not None and begin<v<end)
    for cb,status,a,b in waits:
        assert cb in by_id and begin<=a<=b<=end
        cuts.update((a,b))
    points=sorted(cuts)
    result=dict.fromkeys(PARTS,0)
    for a,b in zip(points,points[1:]):
        if any(c[4]<=a<c[5] for c in cmds):
            part='gpu'
        elif any(c[2]<=a<c[4] for c in cmds):
            part='queued'
        elif a<last:
            part='uncovered'
        else:
            part='post_other'
            for cb,_,start,stop in waits:
                if start<=a<stop:
                    notify,finish=by_id[cb][6:]
                    if notify is not None and finish is not None and finish>=notify:
                        part='delivery' if a<notify else 'handler' if a<finish else 'return_wait'
                    break
        result[part]+=b-a
    assert sum(result.values())==end-begin
    result['sync']=end-begin
    result['post_gpu']=sum(result[k] for k in ('delivery','handler','return_wait','post_other'))
    result['outside_sync']=t['interval_ns']-result['sync']
    # Device spans outside the explicit synchronization window matter when the
    # CPU reaches wait at different times in the paired reviews.
    bounds=sorted({v for c in cmds for v in (c[2],c[4],c[5])})
    result['full_gpu']=0
    result['full_queue_only']=0
    for a,b in zip(bounds,bounds[1:]):
        if any(c[4]<=a<c[5] for c in cmds):
            result['full_gpu']+=b-a
        elif any(c[2]<=a<c[4] for c in cmds):
            result['full_queue_only']+=b-a
    return result


def task_parts(row):
    total=Counter()
    for transition in row['timeline']:
        total.update(split_sync(transition))
    return {k:v/1e6 for k,v in total.items()}


def token_rows(data):
    rows=[]
    for r in data['rows']:
        for mode in MODES:
            for t in r['probe'][mode]['timeline']:
                values=split_sync(t)
                rows.append(dict(sample_id=r['sample_id'],mode=mode,ordinal=t['ordinal'],
                    emitted_id=t['emitted_id'],next_id=t['next_id'],sequence_position=t['position'],
                    commands=len(t['commands']),waits=len(t['waits']),interval_ns=t['interval_ns'],
                    **{name+'_ns':value for name,value in values.items()}))
    return rows


def comparisons(data):
    rows=[]
    for r in data['rows']:
        a,b=(task_parts(r['probe'][m]) for m in MODES)
        for data_pass in ('stock','probe'):
            left,right=(r[data_pass][m] for m in MODES)
            fields=dict(sample_id=r['sample_id'],run=data_pass,known_task_ms=left['task_ms'],stream_task_ms=right['task_ms'],
                        task_delta_ms=right['task_ms']-left['task_ms'],first_delta_ms=right['first_ms']-left['first_ms'])
            if data_pass=='probe':
                fields.update({k+'_delta_ms':b[k]-a[k] for k in a})
            rows.append(fields)
    return rows


def summaries(data):
    result=[]
    for label in ('stock','probe'):
        for m in MODES:
            rows=sorted(data['rows'],key=lambda r:r[label][m]['task_ms'])
            point=rows[ceil(.95*len(rows))-1]
            correct=sum(r[label][m]['correct'] for r in rows)
            span=sum(w['span_ns'] for w in data['waves'] if w['run']==label and w['mode']==m)
            g=dict(run=label,mode=m,p95_id=point['sample_id'],p95_ms=point[label][m]['task_ms'],
                   correct=correct,per_min=60e9*correct/span,
                   matches=sum(r[label][m]['ids']==r['expected_ids'] for r in rows))
            if label=='probe':
                parts=[task_parts(r[label][m]) for r in rows]
                g.update({k+'_ms':median(p[k] for p in parts) for k in parts[0]})
            result.append(g)
    return result
