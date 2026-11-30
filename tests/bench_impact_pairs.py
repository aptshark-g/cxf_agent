"""E122. Forty live Windows diagnoses with an independently timed wait-all replay per output."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
from threading import Barrier
from time import monotonic_ns, sleep

from bench_impact_windows import ARCHIVE, FOOTER, ROOT, pool, generate, ssh_service, backend_env, health, save
from native_launcher import digest

BASE=ROOT/'docs/evidence/impact-windows-20261129.json'
WINDOWS_INTRO='\nWindows is independently diagnosing the same confirmed failure. Its answer follows:\n'


def materials():
    previous=json.loads(BASE.read_bytes())
    assert digest(ARCHIVE)==previous['e120_sha256']
    ref=json.loads(ARCHIVE.read_bytes())
    case=previous['cases']['allocation']
    assert case['receipt_sha256']==ref['cases']['allocation']['tool']['receipt_sha256'] and case['exit']==1
    return (case['prompt']+WINDOWS_INTRO,ref['untimed_explanation']['records'][0]['prompt'],previous)


def playback(trace,start,clock):
    worst=0
    for offset,part in trace['frames']:
        sleep(max(0,(start+offset-monotonic_ns())/1e9))
        worst=max(worst,abs(monotonic_ns()-start-offset))
        yield part
    offset=trace['done_ns']
    sleep(max(0,(start+offset-monotonic_ns())/1e9))
    clock['done']=monotonic_ns()-start
    clock['jitter']=max(worst,abs(clock['done']-offset))


def review(engine,source,start,clock):
    events=[]
    engine.review_local(source,lambda ts,event:events.append((ts-start,event)))
    end=monotonic_ns()
    tokens=[(at,e) for at,e in events if e['event']=='token']
    _,done=events[-1]
    assert done['event']=='done' and tokens and done['prompt_tokens']==done['reused']+done['evaluated']
    assert tokens[0][0]>=clock['done']
    drafts=[dict(at_ns=t,begin=e['reused'],end=e['cached_tokens'],evaluated=e['evaluated'])
            for t,e in events if e['event']=='drafted']
    return dict(answer=''.join(e['text'] for _,e in tokens).strip(),ids=[e['id'] for _,e in tokens],
                input_sha256=done['input_sha256'],prompt_tokens=done['prompt_tokens'],reused=done['reused'],
                drafts=drafts,seen_done_ns=clock['done'],replay_jitter_ns=clock.get('jitter',0),
                first_ms=tokens[0][0]/1e6,task_ms=(end-start)/1e6)


def benchmark(args):
    prefix,focused,base=materials()
    if digest(args.binary)!=base['mac_binary_sha256'] or digest(args.model)!=base['mac_model_sha256']:
        raise ValueError('E121 Mac binary and model required')
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    win=json.loads((args.state/'windows.json').read_bytes())['profiles']['win-27b']
    if win['model']!=base['model']:
        raise ValueError('Windows profile does not match E121')
    seed=dict(frames=base['pair']['frames'],done_ns=round(base['pair']['windows_done_ms']*1e6))
    counters={1:0,2:0}
    phases=[]
    def turn(engine,part,begin,clock):
        def inputs():
            yield prefix
            yield from part
            yield FOOTER
        return review(engine,inputs(),begin,clock)
    with ssh_service(win['ssh_host'],win['port'],backend_env()) as (_,port):
        health(port,win['model'],False,require_model=True)
        for block,width in enumerate((1,2,2,1)):
            keys=[f"w{width}-{n:02}" for n in range(counters[width],counters[width]+10)]
            counters[width]+=10
            traces={}
            for mode in ('adaptive','wait-all'):
                with closing(pool(args,mode,'--review-host-question')) as engine, ThreadPoolExecutor(width) as jobs:
                    def warm(_):
                        t=monotonic_ns()
                        clock={}
                        return turn(engine,playback(seed,t,clock),t,clock)
                    list(jobs.map(warm,range(width)))
                    for i in range(0,len(keys),width):
                        wave=keys[i:i+width]
                        gate=Barrier(width+1)
                        def task(key):
                            clock={}
                            if mode=='adaptive':
                                (args.out/(key+'.started')).touch(exist_ok=False)
                            gate.wait(timeout=15)
                            start=monotonic_ns()
                            def live():
                                frames=[]
                                usage={}
                                for at,piece in generate(dict(model=win['model'],port=port,generation_limit=256),focused,start,usage):
                                    if piece is None:
                                        clock['done']=at
                                    else:
                                        frames.append((at,piece))
                                        yield piece
                                traces[key]=dict(frames=frames,done_ns=clock['done'],windows_tokens=usage['completion_tokens'])
                            part=live() if mode=='adaptive' else playback(traces[key],start,clock)
                            row=turn(engine,part,start,clock)
                            return start,round(start+row['task_ms']*1e6),row
                        pending=[jobs.submit(task,key) for key in wave]
                        gate.wait(timeout=15)
                        group=[job.result() for job in pending]
                        span=max(end for _,end,_ in group)-min(start for start,_,_ in group)
                        phases.append(dict(width=width,mode=mode,block=block,keys=wave,span_ns=span,
                                           start_skew_ns=max(x[0] for x in group)-min(x[0] for x in group)))
                        for key,(_,_,row) in zip(wave,group):
                            save(args.out/(key+'.'+mode+'.json'),row)
                            if mode=='adaptive':
                                save(args.out/(key+'.source.json'),traces[key])
                print(block,width,mode,len(keys),'confirmed',flush=True)
    save(args.out/'phases.json',phases)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ('out','backend','model'):
        cli.add_argument('--'+key,required=True,type=Path)
    cli.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-impact-final')
    cli.add_argument('--state',type=Path,default=ROOT/'.cxf-launcher')
    benchmark(cli.parse_args())
