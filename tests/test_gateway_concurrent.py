"""Two live KV sessions: cancel one after both prefill, and verify the survivor."""
import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
import tempfile
from threading import Event, Thread
from time import monotonic

from test_gateway_resident import stub_reviewer
from test_gateway_sse import ROOT, deployment, DONE, event


@contextmanager
def monitor_slots(pool, lose_ack):
    """Tee both native event queues. Release the source only after actual KV work."""
    drafted = [Event(), Event()]
    logs = [[], []]
    threads = []
    for i,(worker,receive) in enumerate(pool.free):
        queue = Queue()
        def forward(slot=i, incoming=receive, outgoing=queue):
            while True:
                stamp,row = incoming(monotonic()+120)
                if row is None:
                    outgoing.put((stamp,None))
                    return
                logs[slot].append(row)
                if row['event']=='drafted' and row['evaluated']>0:
                    drafted[slot].set()
                if row['event']=='aborted' and lose_ack.is_set():
                    row = None   # only the receipt is lost
                outgoing.put((stamp,row))
        t = Thread(target=forward,daemon=True)
        t.start()
        threads.append(t)
        pool.free[i] = (worker,lambda until,q=queue: q.get(timeout=max(.001,until-monotonic())))
    try:
        yield drafted,logs
    finally:
        pool.close()
        for thread in threads:
            thread.join(5)
            assert not thread.is_alive()


def cases(folder, args, budget='per-slot'):
    binary = args.binary if args.model else stub_reviewer(folder)
    options = dict(review_model=args.model or binary,review_binary=binary,review_backend=args.backend or folder,
                   review_policy='adaptive',review_resident=True)
    first,second = 'Crate A contains six apples. '*21,'Crate B contains nineteen spoons. '*19
    entered = {k:Event() for k in ('drop','stay')}
    release = {k:Event() for k in entered}
    def source(body):
        task = body['messages'][-1]['content']
        case = next((k for k in entered if k in task),None)
        yield 0,event({'content':first if case=='drop' else second})
        if case:
            entered[case].set()
            assert release[case].wait(12)
        if case!='drop':
            yield 0,event({'content':' The receipt is signed.'},'stop')
            yield 0,DONE

    cold = folder/'serial'
    cold.mkdir()
    def signature(rows, result):
        assert result.returncode==0 and rows[-1]['event']=='done'
        tokens=[r for r in rows if r['event']=='token']
        reply=''.join(r['text'] for r in tokens)
        assert reply and reply in result.stdout
        return rows[-1]['input_sha256'],[r['id'] for r in tokens],reply

    with deployment(cold,None,source,review_options=options) as (run,bridge,_,_):
        baseline=[]
        bridge.review_observer=lambda t,r: baseline.append(r)
        expected=signature(baseline,run('independent'))
    for index,(start_order,missing_ack) in enumerate([(('drop','stay'),False),(('stay','drop'),True)]):
        for e in (*entered.values(),*release.values()):
            e.clear()
        sub=folder/str(index)
        sub.mkdir()
        lose_ack=Event()
        if missing_ack:
            lose_ack.set()
        with deployment(sub,None,source,review_options=dict(options,review_slots=2,review_kv_budget=budget)) as (run,bridge,_,requests):
            pool=bridge.reviewer
            original=pool.process
            with monitor_slots(pool,lose_ack) as (drafted,logs), ThreadPoolExecutor(2) as jobs:
                tasks={}
                for label in start_order:
                    tasks[label]=jobs.submit(run,label)
                    assert entered[label].wait(8)
                assert all(e.wait(8) for e in drafted) and pool.active==2 and pool.loads==1
                before=len(requests)
                assert run('third').returncode and len(requests)==before
                release['drop'].set()
                assert tasks['drop'].result().returncode and not tasks['stay'].done()
                assert original.poll() is None
                if missing_ack:
                    assert pool.retiring and run('busy').returncode and len(requests)==before
                release['stay'].set()
                result=tasks['stay'].result()
                good=next(rows for rows in logs if any(r['event']=='done' for r in rows))
                assert good[-1]=={'event':'idle'} and signature(good[:-1],result)==expected
                bad=next(rows for rows in logs if rows is not good)
                assert [r['event'] for r in bad][-2:]==['aborted','idle']
                assert not any(r['event'] in ('token','done') for r in bad) and len(requests)==2
                next_rows=[]
                bridge.review_observer=lambda t,r: next_rows.append(r)
                assert signature(next_rows,run('independent'))==expected
                assert pool.loads==(2 if missing_ack else 1)
                assert (pool.process is original)==(not missing_ack)
    launcher = [str(ROOT/'cxf.sh'),'gateway','--demo','--review-resident','--review-slots','2',
                '--review-kv-budget',budget,'--review-binary',str(binary),'--review-model',str(options['review_model']),
                '--review-backend',str(options['review_backend']),'--root',str(cold)]
    repl=subprocess.run(launcher,input='Review the receipt.\n/quit\n',text=True,capture_output=True,timeout=70)
    assert repl.returncode==0 and 'llm calls 1 executed 1 failed 0' in repl.stderr
    assert '[llm] 最后一次调用没成' not in repl.stderr
    print('PASS two native drafts, both slot assignments, third refused before upstream, isolated abort, '
          'survivor and fresh request match serial tokens, lost cancel confirmation drains before replacement')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-dual')
    p.add_argument('--model',type=Path)
    p.add_argument('--backend',type=Path)
    args=p.parse_args()
    if bool(args.model)!=bool(args.backend):
        p.error('model and backend must be supplied together')
    with tempfile.TemporaryDirectory() as tmp:
        cases(Path(tmp),args)
