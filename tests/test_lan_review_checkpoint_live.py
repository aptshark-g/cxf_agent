"""Exercise the existing E106 Windows summary lease during a real E107 native review."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import secrets
import time

from bench_lan_review import deployment, ROOT, native
from lan_review_sink import review
from resident_checkpoint import Controller
from resident_checkpoint_live import fixture
from test_node_window_disconnect import ledger
from windows_summary import digest, wire


def main(args):
    out=args.out.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    window=args.bench.resolve()/'00-reuse'
    pin=json.loads((window/'fault-config.json').read_bytes())['windows_summary']
    _,read,analysis,final=ledger(window/'state')
    task=secrets.token_hex(16)+'-1'
    op=digest(wire([task,'summary',analysis['op']]))
    primary=secrets.token_hex(16)
    cp=dict(op=op,task=task,node='windows',action='summary',deployment=pin,
            model=final['model'],policy=final['policy'],parent_op=analysis['op'],
            analysis_sha256=digest(analysis['analysis'].encode()),read_op=read['op'],file_sha256=read['sha256'])
    with fixture(out,args.host,pin) as routes, deployment(out,args.host,{}) as (body_routes,_):
        with closing(Controller(routes['direct'])) as ctrl, closing(Controller(body_routes[1])) as body:
            ack=ctrl.exchange(dict(action='sync',op=op,deployment=pin,checkpoint=cp,primary_id=primary))
            assert ack['op']==op and ack['status']=='synced'
            class SummaryLease:
                def exchange(self,req):
                    assert req==dict(action='heartbeat',op=op)
                    ack=ctrl.exchange(dict(**req,deployment=pin,primary_id=primary,epoch=1))
                    assert ack['op']==op and ack['deployment']==pin
                    return dict(op=op,status=ack['status'])
            cmd=[str(ROOT/'build/draftctl'),'--model',str(args.model.resolve()),'--backend',str(args.backend.resolve()),
                 '--gpu-layers','0','--threads','2']
            with native(cmd) as (proc,observe):
                assert observe(time.monotonic()+30)[1]['event']=='ready'
                result=review(SummaryLease(),body,proc,observe,out,op,'stable')
            unknown=ctrl.exchange(dict(action='id',op=op,deployment=pin))
            assert unknown['op']==op and unknown['status']=='not_found'
            with closing(Controller(body_routes[0])) as source:
                receipt=source.exchange(dict(action='id',op=op))
                assert receipt==dict(op=op,status='confirmed',version=result['versions'],sha256=result['body_sha256'])
    checked=dict(lease_seconds=12,epoch=1,source_receipt='confirmed',summary_receipt='not_found',
                 policy='stable',renewal_ms=result['renewal_ms'],lease_failures=result['lease_failures'],
                 output_sha256=result['output_sha256'],body_sha256=result['body_sha256'],early=result['early'],
                 source_sha256={p.name:digest(p.read_bytes()) for p in (Path(__file__),ROOT/'tools/windows_summary.py',
                     ROOT/'tools/resident_checkpoint.py',ROOT/'tools/lan_review_sink.py')})
    (out/'verified.json').write_text(json.dumps(checked,indent=2)+'\n')
    print('Verified production lease, renewals during text:',len(result['renewal_ms']))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--host',default='win-lan')
    for flag in ('out','bench','model','backend'):
        ap.add_argument('--'+flag,type=Path,required=True)
    main(ap.parse_args())
