"""Validate E118 pairs and aggregate by upstream-reported completion token count."""
from collections import defaultdict
from hashlib import sha256
import json
from statistics import median
from gateway_length_report import p95


def band(tokens):
    if type(tokens) is not int or tokens<=0:
        raise ValueError('invalid completion token count')
    return '1–199' if tokens<200 else '200–399' if tokens<400 else '400–799' if tokens<800 else '800+'


def summarize(data):
    rows=data['rows']
    assert len(rows)%2==0 and data['cloud_requests']==0
    groups=defaultdict(list)
    for live,replay in zip(rows[::2],rows[1::2]):
        assert (live['mode'], replay['mode'])==('stable','wait-all')
        assert all(live[k]==replay[k] for k in ('pair','warmup','source_tokens','body_sha256','timeline_sha256',
                                               'input_sha256','output_sha256','ids','versions','source_end_ms','prompt_tokens'))
        assert live['warmup']==(live['pair']==0)
        encoded=json.dumps(live['ids'],separators=(',',':')).encode()
        assert live['ids'] and sha256(encoded).hexdigest()==live['output_sha256']
        for r in (live,replay):
            assert 0<=r['after_end_ms']<=r['first_ms']<=r['task_ms'] and r['lease_failures']==0
            assert r['reused']+r['final_evaluated']==r['prompt_tokens']
            assert 0<=r['pre_end_cached']<=r['pre_end_evaluated'] and bool(r['early'])==bool(r['pre_end_evaluated'])
        assert replay['pre_end_cached']==replay['early']==replay['reused']==0
        actual_band=band(live['source_tokens'])
        if not live['warmup']:
            groups[actual_band].append((live,replay))
    result=[]
    for key,pairs in sorted(groups.items(),key=lambda entry:min(x[0]['source_tokens'] for x in entry[1])):
        counts=[a['source_tokens'] for a,_ in pairs]
        def values(k):
            return [a[k] for a,_ in pairs]
        stats={mode:{k:p95(pair[i][k] for pair in pairs) for k in ('first_ms','task_ms','after_end_ms')}
               for i,mode in enumerate(('stable','wait-all'))}
        delta=[b['task_ms']-a['task_ms'] for a,b in pairs]
        result.append(dict(band=key,n=len(pairs),tokens=median(counts),low=min(counts),high=max(counts),
                           prompt=median(values('prompt_tokens')),early_kv=median(values('pre_end_cached')),
                           early_range=(min(values('pre_end_cached')),max(values('pre_end_cached'))),
                           reused=median(values('reused')),evaluated=median(values('final_evaluated')),
                           first_saved=stats['wait-all']['first_ms']-stats['stable']['first_ms'],
                           task_saved=stats['wait-all']['task_ms']-stats['stable']['task_ms'],
                           pair_median=median(delta),over_second=sum(v>=1000 for v in delta),
                           faster=sum(v>0 for v in delta),**stats))
    return result


def combine(base,extension,interrupted=None):
    common=('experiment','model','reviewer','model_sha256','runtime_sha256','binary_sha256','threads','gpu_layers',
            'generation_limit','review_limit','cloud_requests','measured_on')
    assert all(base[k]==extension[k] for k in common)
    driver='tests/bench_bonsai_lengths.py'
    assert base['timed_sources'].keys()==extension['timed_sources'].keys()
    assert all(h==extension['timed_sources'][p] for p,h in base['timed_sources'].items() if p!=driver)
    assert len(base['rows'])==126
    for rep in range(21):
        actual=[band(r['source_tokens']) for r in base['rows'] if r['mode']=='stable' and r['pair']==rep]
        assert len(actual)==len(set(actual))==3
    failures=[]
    long_rows=[]
    offset=0
    if interrupted:
        failure=interrupted['failure']
        offset=failure['attempted_pair']
        assert len(interrupted['rows'])==2*offset and failure['mac_status']=='unknown' and failure['replays']==0
        failures.append(failure)
        long_rows.extend(dict(r,phase='long-first') for r in interrupted['rows'])
    assert [r['pair'] for r in extension['rows'][::2]]==list(range(21-offset))
    long_rows.extend(dict(r,phase='long-continuation' if interrupted else 'long',
                          pair=r['pair']+offset if not r['warmup'] else 0) for r in extension['rows'])
    data={k:base[k] for k in common}
    data.update(rows=[dict(r,phase='interleaved') for r in base['rows']]+long_rows,
                failures=failures,base_sources=base['timed_sources'],extra_sources=extension['timed_sources'],
                scope='Paired local-area network: live Bonsai generation, stable-prefix Mac CPU review, matched wait-all replay.',
                limits=['Twenty scheduled pairs per length, live always first. Each process starts with a separate warm-up. Latency summaries cover confirmed pairs only.',
                        'Prompt shape, content and source cadence change with length. Source time offsets are identical within each pair; network jitter is uncontrolled.',
                        'Ready engines and authenticated connections; loading, handshake and post-completion receipt verification excluded.'])
    groups=summarize(data)
    assert [g['n'] for g in groups]==[20,20,20,20-len(failures)]
    return data


if __name__=='__main__':
    import argparse
    from pathlib import Path
    ap=argparse.ArgumentParser(description='Combine the sequential E118 length runs after verification.')
    for name in ('base','extension','out'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--interrupted',type=Path,help='Verified preceding block with a single unconfirmed final request')
    args=ap.parse_args()
    partial=json.loads(args.interrupted.read_bytes()) if args.interrupted else None
    data=combine(json.loads(args.base.read_bytes()),json.loads(args.extension.read_bytes()),partial)
    with args.out.open('x') as f:
        f.write(json.dumps(data,indent=2)+'\n')
