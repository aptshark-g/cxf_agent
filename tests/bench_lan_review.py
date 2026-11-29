"""E107. Two real hosts, two direct mTLS callbacks, one sanitized replay."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import secrets
import time

from bench_agent_pipeline import native, p95, ROOT, file_sha
import node_windows_receipt_live as remote
from lan_review_sink import review
from lan_review_session import deployment as open_deployment
from resident_checkpoint import Controller
from windows_summary import digest, wire

FIXTURE = ROOT/'tests/fixtures/warehouse-body-replay.json'


def deployment(out,host,faults):
    return open_deployment(out,host,faults,fixture=FIXTURE)


def main(args):
    out=args.out.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    faults={secrets.token_hex(32):name for name in ('partial','lost-end')}
    rows=[]
    sequence=[]
    cmd=[str(ROOT/'build/draftctl'),'--model',str(args.model.resolve()),'--backend',str(args.backend.resolve()),
         '--threads','2','--gpu-layers','0']
    with deployment(out,args.host,faults) as (routes,base):
        with closing(Controller(routes[0])) as ctrl, closing(Controller(routes[1])) as body, native(cmd) as (proc,observe):
            engine=observe(time.monotonic()+30)[1]['engine']
            for pair in range(args.pairs+1):
                modes=('wait-all','stable') if pair%2==0 else ('stable','wait-all')
                for mode in modes:
                    op=secrets.token_hex(32)
                    sequence.append(op)
                    row=review(ctrl,body,proc,observe,out,op,mode)
                    receipt=ctrl.exchange(dict(action='id',op=op))
                    assert receipt==dict(op=op,status='confirmed',version=row['versions'],sha256=row['body_sha256'])
                    assert digest(wire(row['ids']))==row['output_sha256']
                    rows.append(dict(kind='timing',pair=pair,warmup=pair==0,**row))
                    (out/'rows.json').write_bytes(wire(rows))
                print('pair',pair,flush=True)
        results={}
        for op,fault in faults.items():
            with closing(Controller(routes[0])) as ctrl, closing(Controller(routes[1])) as body, native(cmd) as (proc,observe):
                assert observe(time.monotonic()+30)[1]['event']=='ready'
                try: review(ctrl,body,proc,observe,out,op,'stable')
                except (EOFError,ConnectionError): pass
                else: raise AssertionError('expected lost stream')
            # Reconnect only the control lane. No body start or inference after uncertainty.
            with closing(Controller(routes[0])) as ctrl:
                ack=ctrl.exchange(dict(action='id',op=op))
            events=[json.loads(x) for x in (out/(op+'.jsonl')).read_bytes().splitlines()]
            assert events[-1]['event']=='unknown' and not any(e['event']=='commit_input' for e in events)
            assert ack['op']==op and ack['status']==('confirmed' if fault=='lost-end' else 'unknown')
            results[fault]=dict(source=ack['status'],mac='unknown',received=events[-1]['version'],commits=0)
        # Independent source journal, copied after the timed runs. Keep both private traces.
        script=base+'''import json,sys,sqlite3
d=sqlite3.connect(p/'source.sqlite3')
print(json.dumps({op:[json.loads(x) for x in (p/(op+'.jsonl')).read_bytes().splitlines()] for op, in d.execute('SELECT op FROM ops')}))
'''
        remote_data=remote.native(args.host,script)
        (out/'windows-views.json').write_bytes(remote_data)
        windows=json.loads(remote_data)
        assert set(windows)==set(sequence)|set(faults)
        fixture=json.loads(FIXTURE.read_bytes())
        expected=[v for _,v in fixture['frames']]
        for op in sequence+list(faults):
            mac=[json.loads(x) for x in (out/(op+'.jsonl')).read_bytes().splitlines()]
            source=[(r['version'],r['text']) for r in windows[op] if r['op']==op]
            dest=[(r['version'],r['text']) for r in mac if r['event']=='received']
            limit=2 if faults.get(op)=='partial' else len(expected)
            assert source==dest==list(enumerate(expected[:limit],1))
        (out/'operation-order.json').write_bytes(wire(sequence))
    assert len({(r['input_sha256'],tuple(r['ids'])) for r in rows})==1
    assert all(r['early']>0 if r['mode']=='stable' else r['early']==0 for r in rows)
    sources=[Path(__file__),ROOT/'tools/lan_review.py',ROOT/'tools/lan_review_sink.py',ROOT/'tools/resident_checkpoint.py',
             ROOT/'tools/windows_summary.py',ROOT/'tools/draftctl.c',FIXTURE]
    data=dict(experiment='E107',measured_on='2026-11-29',rows=rows,faults=results,views_verified=len(windows),
              source_sha256={str(p.relative_to(ROOT)):file_sha(p) for p in sources},engine=engine,
              binary_sha256=file_sha(Path(cmd[0])),model=args.model.name,model_sha256=file_sha(args.model),
              runtime_sha256=file_sha(args.backend/'libllama.dylib'),lease_ms=2000)
    (out/'verified.json').write_text(json.dumps(data,indent=2)+'\n')
    for mode in ('wait-all','stable'):
        group=[r for r in rows if not r['warmup'] and r['mode']==mode]
        print(mode,{k:round(p95([r[k] for r in group]),2) for k in ('first_ms','after_end_ms','task_ms')})

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='win-lan')
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--model',required=True,type=Path)
    parser.add_argument('--backend',required=True,type=Path)
    parser.add_argument('--pairs',type=int,default=20)
    main(parser.parse_args())
