"""E118: fresh live generation and cadence-matched replay through the TUI review window."""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from bonsai_stream import WAREHOUSE
from lan_review_session import remote_python
from native_launcher import digest
from window_review import ReviewWindow

# Explicit rows keep the warehouse task comparable as its handover grows.
def handover(n):
    lines = [f'Bay {i:02}: crate {i:02} contains twelve blue cups, sealed for the evening transfer.'
             for i in range(1,n+1)]
    lines[-1] = 'Dispatch counted thirty blue cups across two sealed crates of twelve cups each.'
    return 'Copy the following warehouse log exactly, one line per bay. No introduction or explanation.\n'+'\n'.join(lines)


PROMPTS = [WAREHOUSE, handover(14), handover(28)]
PUBLIC = ('mode','source_tokens','source_end_ms','first_ms','after_end_ms','task_ms','early','pre_end_cached',
          'pre_end_evaluated','reused','final_evaluated','prompt_tokens','body_sha256','input_sha256',
          'output_sha256','ids','versions','lease_failures')


def verify_timeline(session, profile, pairs):
    ident = (session.root/'deployment.txt').read_text()
    script = """from pathlib import Path
import json,hashlib
def signature(p):
    rows=[json.loads(x) for x in p.read_bytes().splitlines()]
    frames=[[r['version'],r['text'],r['offset_ns']] for r in rows]
    data=json.dumps(frames,separators=(',',':')).encode()
    return [len(frames),hashlib.sha256(data).hexdigest()]
"""
    script += f"base=Path.home()/'.cxf'/{ident!r}\n"
    script += "print(json.dumps({p.stem:signature(p) for p in base.glob('*.jsonl')}))"
    signatures=json.loads(remote_python(profile['ssh_host'],script))
    assert len(signatures)==2*len(pairs)
    for _,live,replay in pairs:
        frames,timeline=signatures[live['op']]
        assert signatures[live['op']]==signatures[replay['op']] and frames==live['versions']==replay['versions']
        for row in (live,replay):
            events=[json.loads(line) for line in (session.root/(row['op']+'.jsonl')).read_bytes().splitlines()]
            received=[ev for ev in events if ev['event']=='received']
            assert [ev['version'] for ev in received]==list(range(1,frames+1))
            assert hashlib.sha256(''.join(ev['text'] for ev in received).encode()).hexdigest()==row['body_sha256']
            row['timeline_sha256']=timeline


def run(args):
    out=args.directory.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    profiles=json.loads((ROOT/'.cxf-launcher/windows.json').read_bytes())['profiles']
    profile=dict(profiles['win-27b'],generation_limit=1280)
    analyst=profiles['tool-1.7b']
    paths=[Path(__file__),*(ROOT/'tools'/f for f in ('bonsai_stream.py','lan_review.py','lan_review_session.py',
        'lan_review_sink.py','native_review_process.py','window_review.py','draftctl.c','resident_checkpoint.py')),
        ROOT/'src/llama.c']
    hashes={str(p.resolve().relative_to(ROOT)):digest(p) for p in paths}
    prompts=[handover(48)] if args.long_only else PROMPTS
    pairs=[]
    with ExitStack() as owner:
        session=ReviewWindow(owner,out,profile,analyst)
        for rep in range(args.pairs+1):
            for offset in range(len(prompts)):
                index=(rep+offset)%len(prompts)
                live=session.ask(prompt=prompts[index])
                replay=session.ask(parent=live['op'])
                assert replay['parent']==live['op']
                assert all(live[k]==replay[k] for k in ('source_tokens','source_end_ms','body_sha256','input_sha256',
                                                         'output_sha256','ids','versions','prompt_tokens'))
                assert live['lease_failures']==replay['lease_failures']==0
                for r in (live,replay):
                    assert r['reused']+r['final_evaluated']==r['prompt_tokens']
                pairs.append((rep,live,replay))
                with (out/'pairs.jsonl').open('a') as f:
                    f.write(json.dumps(dict(rep=rep,index=index,live=live,replay=replay))+'\n')
                print('pair',rep,'prompt',index,'actual',live['source_tokens'],'early',live['pre_end_cached'],
                      'reused',live['reused'],'task ms',round(live['task_ms']),round(replay['task_ms']),flush=True)
        verify_timeline(session,profile,pairs)
        binary=digest(session.binary)
    rows=[dict(kind='timing',pair=rep,warmup=rep==0,timeline_sha256=r['timeline_sha256'],**{k:r[k] for k in PUBLIC})
          for rep,live,replay in pairs for r in (live,replay)]
    data=dict(experiment='E118',measured_on='2026-11-29',model=profile['model'],reviewer=Path(analyst['model']).name,
              model_sha256=digest(Path(analyst['model'])),runtime_sha256=digest(Path(analyst['runtime'])/'libllama.dylib'),
              binary_sha256=binary,timed_sources=hashes,threads=2,gpu_layers=0,cloud_requests=0,
              generation_limit=profile['generation_limit'],review_limit=32,rows=rows)
    with args.output.open('x') as f:
        f.write(json.dumps(data,indent=2)+'\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--directory',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--pairs',type=int,default=20)
    ap.add_argument('--long-only',action='store_true',help='Run only the supplemental 48-line band')
    args=ap.parse_args()
    if args.output.exists() or args.pairs<1:
        ap.error('supply a fresh output path and at least one measured pair per prompt')
    run(args)
