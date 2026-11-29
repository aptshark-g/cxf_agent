"""Offline E99 arithmetic. Times are Windows QPC microseconds since engine launch."""
from statistics import mean, median

METRICS=('peak_ws_bytes','ready_ws_bytes','after_ws_bytes','after_private_ws_bytes','after_commit_bytes',
         'ready_shared_bytes','after_shared_bytes','after_dedicated_bytes','nvml_peak_bytes','wddm_peak_bytes')


def gpu_summary(samples,load_us):
    if len(samples)<2 or not (samples[0][1]<=0 and samples[-1][1]>=load_us):
        raise ValueError('load boundaries missing')
    if any(a>b or v<0 for a,b,v in samples) or any(x[1]>y[0] for x,y in zip(samples,samples[1:])):
        raise ValueError('invalid driver call timestamps')
    # Include only observations that finish during loading for the measured peak.
    during=[r for r in samples if 0<=r[1]<=load_us]
    if not during:
        raise ValueError('no completed reading during loading')
    # Conservative coverage: the value could have been observed anywhere within its call.
    bounds=[b[1]-a[0] for a,b in zip(samples,samples[1:])]
    gaps=[b[1]-a[1] for a,b in zip(samples,samples[1:])]
    return dict(samples=len(during),peak_bytes=max(r[2] for r in during),
                median_return_gap_us=median(gaps),max_return_gap_us=max(gaps),max_observation_gap_us=max(bounds),
                longest_read_us=max(b-a for a,b,_ in samples))


def contrast(rows):
    """High minus low within each forward/reverse block; raw differences stay available."""
    results=[]
    for low,high in ((0,512),(512,1024),(0,1024)):
        for metric in METRICS:
            diffs=[]
            for block in (1,2):
                r={row['host_kv_mib']:row for row in rows if row['block']==block}
                if set(r)!={0,512,1024}:
                    raise ValueError('incomplete budget block')
                diffs.append(r[high][metric]-r[low][metric])
            results.append(dict(low_mib=low,high_mib=high,metric=metric,
                                forward_bytes=diffs[0],reverse_bytes=diffs[1],mean_delta_bytes=mean(diffs)))
    return results
