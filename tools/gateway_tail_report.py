"""Summaries that preserve E112's per-run timing partition."""
from math import ceil
from statistics import median

LENGTHS=(126,432,954)
PARTS=('gateway_bridge','native_input','owner_wait','suffix_decode','explicit_sync',
       'prompt_other','first_select','first_other','output')


def percentile_row(rows, field):
    ordered=sorted(rows,key=lambda r:r[field])
    return ordered[ceil(.95*len(ordered))-1]


def summarize(data):
    measured=[r for r in data['rows'] if not r['warmup']]
    tasks=[]
    for n in LENGTHS:
        group=[r for r in measured if r['provider_tokens']==n and not r['trace']]
        arms={m:sorted((r for r in group if r['mode']==m),key=lambda r:r['block']) for m in ('restart','resident')}
        assert len(arms['restart'])==len(arms['resident'])==19
        assert [r['capture_sha256'] for r in arms['restart']]==[r['capture_sha256'] for r in arms['resident']]
        row=dict(tokens=n,n=19,faster=sum(r['task_ms']<c['task_ms'] for r,c in zip(arms['resident'],arms['restart'])))
        for mode,arm in arms.items():
            row[mode]={field:percentile_row(arm,field)[field] for field in ('task_ms','first_ms','after_end_ms')}
        tasks.append(row)
    diagnostics=[]
    for mode in ('restart','resident'):
        probe=[r for r in measured if r['trace'] and r['mode']==mode]
        assert len(probe)==19
        for r in probe:
            assert set(r['parts_ms'])==set(PARTS) and min(r['parts_ms'].values())>=0
            assert abs(sum(r['parts_ms'].values())-r['after_end_ms'])<.00001
        tail=percentile_row(probe,'after_end_ms')
        anchor=next(r for r in probe if r['block']==1)
        for name,r in [('trace_p95',tail),('E111_block_1',anchor)]:
            diagnostics.append(dict(mode=mode,which=name,block=r['block'],total=r['after_end_ms'],
                               evaluated=r['evaluated'],reused=r['reused'],parts_ms=r['parts_ms'],decode_calls=r['decode_calls']))
    original=[r for r in measured if r['mode']=='original']
    assert len(original)==19
    # Old Python method is retained only as an explicit negative control.
    return dict(tasks=tasks,profiles=diagnostics,original_p95=percentile_row(original,'after_end_ms')['after_end_ms'],
                simulated_old_bias_ms=median(r['legacy_bias_ms'] for r in measured))
