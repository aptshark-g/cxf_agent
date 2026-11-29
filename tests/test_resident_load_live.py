"""Measure warm receipts and concurrent lease renewals on the two E106 resident transports."""
import argparse
from contextlib import closing, contextmanager
from pathlib import Path
import json
import secrets
import threading
import time

from test_node_window_disconnect import ledger,save
from resident_checkpoint_live import fixture
from resident_checkpoint import Controller
from windows_summary import wire,digest


@contextmanager
def traffic(route):
    with closing(Controller(route)) as body:
        received=[0]
        started=threading.Event()
        stop=threading.Event()
        def drain():
            while not stop.is_set():
                data=body.sock.recv(65536)
                if not data:break
                received[0]+=len(data)
                started.set()
        body.sock.sendall(b'G')
        thread=threading.Thread(target=drain,daemon=True)
        thread.start()
        try:
            assert started.wait(4)
            yield received
        finally:
            stop.set()
            thread.join(4)
            assert not thread.is_alive()


def run(args):
    out=args.out.resolve()
    out.mkdir(mode=0o700)
    window=args.bench.resolve()/'00-reuse'
    cfg=json.loads((window/'fault-config.json').read_bytes())
    _,read,analysis,final=ledger(window/'state')
    pin=cfg['windows_summary']
    rows=[]
    starts={}
    with fixture(out,args.host,pin,body=True) as routes:
        for mode in ('tunnel','direct'):
            start=time.monotonic_ns()
            with closing(Controller(routes[mode])) as ctrl:
                starts[mode]=(time.monotonic_ns()-start)/1e6
                task=secrets.token_hex(16)+'-1'
                op=digest(wire([task,'summary',analysis['op']]))
                primary=secrets.token_hex(16)
                cp=dict(op=op,task=task,node='windows',action='summary',deployment=pin,model=final['model'],
                        policy=final['policy'],parent_op=analysis['op'],analysis_sha256=digest(analysis['analysis'].encode()),
                        read_op=read['op'],file_sha256=read['sha256'])
                ack=ctrl.exchange(dict(action='sync',op=op,deployment=pin,checkpoint=cp,primary_id=primary))
                assert ack['status']=='synced'
                beat=dict(action='heartbeat',op=op,deployment=pin,epoch=1,primary_id=primary)
                query=dict(action='id',op=final['op'],deployment=pin)
                def measure(busy,progress):
                    for _ in range(10):
                        before=progress[0]
                        begin=time.monotonic_ns()
                        receipt=ctrl.exchange(query)
                        middle=time.monotonic_ns()
                        renewed=ctrl.exchange(beat)
                        end=time.monotonic_ns()
                        assert receipt['op']==final['op'] and receipt['answer_sha256']==final['answer_sha256']
                        assert renewed['status']=='renewed' and renewed['op']==op
                        rows.append(dict(mode=mode,busy=busy,receipt_ms=(middle-begin)/1e6,
                                         renewal_ms=(end-middle)/1e6,body_bytes=progress[0]-before))
                for busy in (False,True,True,False):
                    if busy:
                        with traffic(routes[mode+'_body']) as progress:
                            measure(True,progress)
                    else:
                        measure(False,[0])
    assert len(rows)==80 and all(r['body_bytes']>0 for r in rows if r['busy'])
    save(out/'verified.json',dict(rows=rows,connection_ready_ms=starts,control_frames_per_connection=81))
    print('PASS continuous receipts and concurrent body transfer',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bench',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--host',default='win-lan')
    run(parser.parse_args())
