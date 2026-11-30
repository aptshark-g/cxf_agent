"""Archive paired timings and a reconstructible, synthetic warehouse case without local endpoints."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from inspect_lan_review import inspect
from lan_review_sink import PREFIX, SUFFIX
from windows_summary import digest, wire
from native_launcher import digest as file_digest


def archive(out, *, repeat=False):
    verified=json.loads((out/'verified.json').read_bytes())
    assert verified['views']==43 and verified['pairs']==20
    session=out/'reviews'/'win-27b'/verified['folder']
    source=json.loads((session/'windows-views.json').read_bytes())
    rows=[]
    pairs=[json.loads(l) for l in (out/'pairs.jsonl').read_bytes().splitlines()]
    assert [p['pair'] for p in pairs]==list(range(21))
    for p in pairs:
        live,replay=p['live'],p['replay']
        assert live['op']==replay['parent'] and live['ids']==replay['ids']
        assert live['body_sha256']==replay['body_sha256'] and live['input_sha256']==replay['input_sha256']
        assert live['source_end_ms']==replay['source_end_ms']
        assert [(f['text'],f['offset_ns']) for f in source[live['op']]]==[(f['text'],f['offset_ns']) for f in source[replay['op']]]
        for r in (live,replay):
            view=inspect(session,r['op'])
            assert view['mac_received']==view['windows_emitted']
            assert r['output_sha256']==digest(wire(r['ids'])) and view['result']['ids']==r['ids']
            rows.append(dict(kind='timing',pair=p['pair'],warmup=p['pair']==0,
                             **{k:v for k,v in r.items() if k not in ('op','parent','answer')}))
    example=pairs[1]['live']
    frames=source[example['op']]
    view=inspect(session,example['op'])
    long=json.loads((out/'long.json').read_bytes())
    assert long['parent']==example['op'] and long['ids'][:len(example['ids'])]==example['ids']
    assert long['input_sha256']==example['input_sha256'] and long['body_sha256']==example['body_sha256']
    analyst=json.loads((out/'windows.json').read_bytes())['profiles']['tool-1.7b']
    sources=json.loads((out/'timed-sources.json').read_bytes())
    result=dict(experiment='E117' if repeat else 'E108',measured_on='2026-11-29',rows=rows,
        scope='Warm win-27b TUI. One temperature-zero Bonsai generation per pair, followed by replay of the same deltas, source offsets and end time to the same Mac CPU reviewer.',
        limits=['Single synthetic case and LAN; live necessarily runs first; model loading, TLS setup, and post-generation receipt lookup excluded.',
                'Correctness evaluated separately from latency; one extended run per source case.'],
        model='bonsai2-27b',reviewer=Path(analyst['model']).name,model_sha256=file_digest(Path(analyst['model'])),
        runtime_sha256=file_digest(Path(analyst['runtime'])/'libllama.dylib'),threads=2,gpu_layers=0,
        binary_sha256=(out/'binary.sha256').read_text().strip(),timed_sources=sources,
        views_verified=verified['views'],example=dict(pair=1,frames=[f['text'] for f in frames],
             draft_versions=example['draft_versions'],prefix=PREFIX,suffix=SUFFIX,
             short=example['answer'],short_ids=example['ids'],extended=long['answer'],extended_ids=long['ids']))
    if repeat:
        assert all(r['lease_failures']==0 for r in rows)
        result['limits'][-1]='One warehouse prompt, one ordered LAN comparison. The extended replay is outside the timing sample.'
    else:
        result['e107']=json.loads((out/'e107-long.json').read_bytes())
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('run',type=Path); ap.add_argument('output',type=Path)
    ap.add_argument('--repeat',action='store_true',help='Archive the E117 paired rerun independently of historical E107 diagnostics')
    args=ap.parse_args()
    data=archive(args.run,repeat=args.repeat)
    with args.output.open('x') as f:
        json.dump(data,f,ensure_ascii=False,indent=2); f.write('\n')
