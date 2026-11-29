"""Validate the E114 references, activity intervals and workload-level rates."""
from gateway_tail_report import LENGTHS, percentile_row


def summarize(data, original, modes=(('serial',1),('dual',2))):
    assert data['cloud_requests']==0 and data['model_sha256']==original['model_sha256']
    assert data['agentctl_sha256']==original['agentctl_sha256']
    refs={r['capture_sha256']:r for r in original['rows'] if r['mode']=='adaptive'}
    assert len(refs)==60 and len(data['rows'])==120 and len(data['phases'])==6
    result=[]
    for length in LENGTHS:
        item={'tokens':length}
        for mode,slots in modes:
            phases=[p for p in data['phases'] if (p['provider_tokens'],p['mode'])==(length,mode)]
            assert len(phases)==1
            phase=phases[0]
            rows=[r for r in data['rows'] if (r['provider_tokens'],r['mode'])==(length,mode)]
            assert len(rows)==phase['tasks']==20 and phase['model_loads']==1 and phase['peak_footprint_bytes']>0
            keys={r['capture_sha256'] for r in rows}
            assert keys=={k for k,r in refs.items() if r['provider_tokens']==length}
            boundaries=[]
            for r in rows:
                ref=refs[r['capture_sha256']]
                assert all(r[k]==ref[k] for k in ('provider_tokens','block','output_ids','answer_sha256','input_sha256'))
                assert (r['end_ns']-r['start_ns'])/1e6==r['task_ms']>0
                boundaries.extend([(r['start_ns'],1),(r['end_ns'],-1)])
            active=peak=0
            for _,change in sorted(boundaries):
                active+=change
                peak=max(active,peak)
            assert active==0 and peak==slots and min(t for t,_ in boundaries)==0
            span=max(r['end_ns'] for r in rows)/1e9
            assert span==phase['seconds'] and phase['tasks_s']==20/span
            item[mode]=dict(rate=20/span,p95=percentile_row(rows,'task_ms')['task_ms'],
                            peak_mib=phase['peak_footprint_bytes']/(1024*1024))
        result.append(item)
    return result
