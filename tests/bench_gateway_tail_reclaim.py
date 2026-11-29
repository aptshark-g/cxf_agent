"""E116. Offline regular-agentctl pressure pairs with E115 work, order and output budget."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import platform
import subprocess
import tempfile
from threading import Event
from time import monotonic_ns

from test_gateway_concurrent import monitor_slots
from test_gateway_sse import ROOT, BINARY, deployment, DONE, event, digest


class PressureSource:
    texts = {'alpha':' a'*1550,'bravo':' b'*1350}

    def __init__(self):
        self.release = {key:Event() for key in self.texts}
        self.hold = False
        self.drop_alpha = False

    def __call__(self, body):
        key = next(k for k in self.texts if k in body['messages'][-1]['content'])
        yield 0,event({'content':self.texts[key]})
        if self.hold:
            assert self.release[key].wait(20)
        if self.drop_alpha and key=='alpha':
            return
        yield 0,event({'content':' End.'},'stop')
        yield 0,DONE


def checked_reply(events, result):
    assert result.returncode==0, result.stderr[-320:]
    tokens=[row for row in events if row['event']=='token']
    answer=''.join(row['text'] for row in tokens)
    assert answer and answer in result.stdout
    done,=[r for r in events if r['event']=='done']
    signature=dict(input_sha256=done['input_sha256'],output_ids=[r['id'] for r in tokens],
                   answer_sha256=hashlib.sha256(answer.encode()).hexdigest())
    return signature,done


def config(args, binary):
    return dict(review_model=args.model,review_binary=binary,review_backend=args.backend,
                review_policy='adaptive',review_resident=True)


def references(directory, args):
    directory.mkdir()
    refs={}
    with deployment(directory,None,PressureSource(),review_options=config(args,args.binary)) as (run,bridge,_,requests):
        for key in PressureSource.texts:
            rows=[]
            bridge.review_observer=lambda _,r: rows.append(r)
            refs[key],_=checked_reply(rows,run(key))
        assert len(requests)==2
    return refs


def phase(directory, args, binary, mode, rounds, refs, *, footprint=None, faults=False):
    directory.mkdir()
    options=dict(config(args,binary),review_slots=2,review_kv_budget='shared')
    source=PressureSource()
    source.hold=True
    rows=[]
    with deployment(directory,None,source,review_options=options) as (run,bridge,_,requests):
        pool=bridge.reviewer
        def timed(key):
            start=monotonic_ns()
            result=run(key)
            return result,start,monotonic_ns()

        with monitor_slots(pool,Event()) as (drafted,logs), ThreadPoolExecutor(2) as jobs:
            def pair(index, interrupt=False):
                before=len(requests)
                source.drop_alpha=interrupt
                for e in [*drafted,*source.release.values()]:
                    e.clear()
                for log in logs:
                    log.clear()
                try:
                    alpha=jobs.submit(timed,'alpha')
                    assert drafted[1].wait(10)
                    bravo=jobs.submit(timed,'bravo')
                    assert drafted[0].wait(10)
                    live=[next(r['cached_tokens'] for r in log if r['event']=='drafted') for log in logs]
                    assert live==[512,1536]
                    source.release['bravo'].set()
                    b_result,b_start,b_end=bravo.result()
                    b_sig,b_done=checked_reply(logs[0],b_result)
                    assert b_sig==refs['bravo'] and not alpha.done()
                    keep=2080-b_done['prompt_tokens']-32 if mode=='tail' else 0
                    assert b_done['peer_evicted']==live[1]-keep
                    source.release['alpha'].set()
                    a_result,a_start,a_end=alpha.result()
                    assert len(requests)==before+2 and pool.loads==1
                    if interrupt:
                        kinds=[r['event'] for r in logs[1]]
                        assert a_result.returncode and kinds[-2:]==['aborted','idle'] and 'token' not in kinds and 'done' not in kinds
                        return
                    a_sig,a_done=checked_reply(logs[1],a_result)
                    assert a_sig==refs['alpha'] and a_done['reused']==keep
                    assert a_done['evaluated']==a_done['prompt_tokens']-keep
                    for key,start,end,done,sig,actions in (
                        ('alpha',a_start,a_end,a_done,a_sig,logs[1]),('bravo',b_start,b_end,b_done,b_sig,logs[0])):
                        rows.append(dict(mode=mode,pair=index,warmup=index==0,role=key,
                            start_ns=start,end_ns=end,task_ms=(end-start)/1e6,
                            prefill_evaluated=sum(r['evaluated'] for r in actions if r['event']=='drafted'),
                            **{k:done[k] for k in ('evaluated','reused','prompt_tokens','peer_evicted')},**sig))
                finally:
                    for unblock in source.release.values():
                        unblock.set()

            for index in range(rounds+1):
                pair(index)
            if faults:
                pair(-1,interrupt=True)
                pair(-2)  # both slots reusable after the trimmed alpha stream was lost
            peak=int(subprocess.check_output([str(footprint),str(pool.process.pid)])) if footprint else None
            assert pool.loads==1 and pool.process.poll() is None
    origin=min(r['start_ns'] for r in rows)
    for row in rows:
        row['start_ns']-=origin
        row['end_ns']-=origin
    return rows,peak


def benchmark(directory,args):
    previous=ROOT/'docs/evidence/gateway-kv-budget-20261129.json'
    e115=json.loads(previous.read_bytes())
    assert digest(args.baseline)==e115['native_sha256'] and digest(args.model)==e115['model_sha256']
    assert digest(BINARY)==e115['agentctl_sha256']
    probe=directory/'footprint'
    subprocess.run(['cc',str(ROOT/'tests/mac_review_footprint.c'),'-o',str(probe)],check=True)
    refs=references(directory/'serial',args)
    rows,phases=[],[]
    for block,mode in enumerate(('whole','tail','tail','whole')):
        binary=args.baseline if mode=='whole' else args.binary
        tasks,peak=phase(directory/str(block),args,binary,mode,10,refs,footprint=probe)
        for row in tasks:
            row['block']=block
        measured=[r for r in tasks if not r['warmup']]
        span=max(r['end_ns'] for r in measured)-min(r['start_ns'] for r in measured)
        phases.append(dict(block=block,mode=mode,peak_bytes=peak,span_ns=span,model_loads=1))
        rows.extend(tasks)
        print(mode,block,'tasks/s',20e9/span,'peak MiB',peak/2**20,flush=True)
    paths=['tests/bench_gateway_tail_reclaim.py','tests/test_gateway_concurrent.py','tests/test_gateway_sse.py',
           'tests/mac_review_footprint.c','tools/draftctl.c','src/llama.c','src/llama_internal.h',
           'tools/gateway_review_slots.py','tools/gateway_sse.py','tools/inference_gateway.py']
    data=dict(experiment='E116',measured_on='2026-11-29',cloud_requests=0,macos=platform.mac_ver()[0],
              agentctl_sha256=digest(BINARY),native_sha256=digest(args.binary),model_sha256=digest(args.model),
              baseline_sha256=digest(args.baseline),e115_sha256=digest(previous),references=refs,rows=rows,phases=phases,
              scope='Mac Metal, E115 synchronized long draft pair, two slots sharing 2080 logical tokens.',
              limits=['Ordered two-request waves, no supplier traffic. Phase startup and one warmup pair excluded from timing.',
                      'Peak is native lifetime physical footprint and includes preload and warmup.'],
              source_sha256={p:digest(ROOT/p) for p in paths})
    with args.out.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--backend',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,default=ROOT/'build/draftctl-e115-whole')
    parser.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-shared')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        parser.error('output already exists')
    with tempfile.TemporaryDirectory() as tmp:
        benchmark(Path(tmp),args)
