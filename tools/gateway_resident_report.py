"""Validate E113 paired captures against E111 before reporting latency."""
from gateway_tail_report import LENGTHS, percentile_row


def summarize(data, original):
    assert data['cloud_requests']==0 and data['resident_loads']==1 and data['resident_tasks']==60
    assert data['model_sha256']==original['model_sha256'] and data['agentctl_sha256']==original['agentctl_sha256']
    refs={r['capture_sha256']:r for r in original['rows'] if r['mode']=='adaptive'}
    arms={'restart':{}, 'resident':{}}
    for r in data['rows']:
        ref=refs[r['capture_sha256']]
        assert all(r[k]==ref[k] for k in ('block','provider_tokens','warmup','input_sha256','output_ids','answer_sha256'))
        assert r['reused']+r['evaluated']==ref['reused']+ref['evaluated']
        assert not r['trace'] and 0<=r['after_end_ms']<=r['first_ms']<=r['task_ms']
        arm=arms[r['mode']]
        assert r['capture_sha256'] not in arm
        arm[r['capture_sha256']]=r
    assert len(refs)==60 and arms['restart'].keys()==arms['resident'].keys()==refs.keys()
    result=[]
    for tokens in LENGTHS:
        keys=[k for k,r in refs.items() if r['provider_tokens']==tokens and not r['warmup']]
        assert len(keys)==19
        row=dict(tokens=tokens,n=len(keys))
        for name,arm in arms.items():
            row[name]=percentile_row([arm[k] for k in keys],'task_ms')['task_ms']
        row['saved']=row['restart']-row['resident']
        row['faster']=sum(arms['resident'][k]['task_ms']<arms['restart'][k]['task_ms'] for k in keys)
        result.append(row)
    return result


if __name__=='__main__':
    import argparse
    import hashlib
    import json
    from pathlib import Path

    parser=argparse.ArgumentParser(description='Verify and archive E113 measurements.')
    parser.add_argument('result',type=Path)
    parser.add_argument('archive',type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    data=json.loads(args.result.read_bytes())
    original=(root/'docs/evidence/gateway-live-lengths-20261129.json').read_bytes()
    assert data['e111_sha256']==hashlib.sha256(original).hexdigest()
    data['metrics']=summarize(data,json.loads(original))
    data['scope']='Mac Metal; regular agentctl and bridge; 60 matched E111 captures, two reviewer lifetimes.'
    data['limits']=['Offline replay only. Per length, nearest-rank p95 is the largest of 19 measured requests.',
                    'The single resident preload is measured separately. OS caches were not cleared.']
    for name,expected in data['source_sha256'].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest()==expected
    with args.archive.open('x') as file:
        json.dump(data,file,indent=2,ensure_ascii=False)
        file.write('\n')
