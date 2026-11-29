"""Export verified replay metrics and the conditional reconstruction of the E111 journals."""
import argparse
import json
from pathlib import Path
from bench_gateway_lengths import ROOT, digest
from e111_clock_bounds import reconstruct
from gateway_tail_report import summarize

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('run',type=Path)
    ap.add_argument('captures',type=Path)
    ap.add_argument('out',type=Path)
    args=ap.parse_args()
    data=json.loads((args.run/'result.json').read_bytes())
    assert len(data['rows'])==180
    source=ROOT/'docs/evidence/gateway-live-lengths-20261129.json'
    e=json.loads(source.read_bytes())
    refs={r['capture_sha256']:r for r in e['rows'] if r['mode']=='adaptive'}
    assert len(refs)==60
    assert data['model_sha256']==e['model_sha256'] and data['original_sha256']==e['draftctl_sha256']
    seen=set()
    for r in data['rows']:
        original=refs[r['capture_sha256']]
        assert all(r[k]==original[k] for k in ('block','provider_tokens','warmup','answer_sha256','input_sha256','output_ids'))
        assert r['reused']+r['evaluated']==original['reused']+original['evaluated']
        key=(r['capture_sha256'],r['mode'],r['trace'])
        assert key not in seen
        seen.add(key)
    data.update(e111_sha256=digest(source),cloud_requests=0,clock_bounds=reconstruct(args.captures,e),
                metrics=summarize(data),scope='Offline Mac Metal replay of all 60 confirmed E111 captures. Matched CLI, per-task fresh KV and no provider route.')
    assert all(digest(ROOT/k)==v for k,v in data['source_sha256'].items())
    with args.out.open('x') as f:
        json.dump(data,f,indent=2,ensure_ascii=False)
        f.write('\n')
