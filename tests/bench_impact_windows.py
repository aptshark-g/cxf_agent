"""Cross-host acceptance: Flash plans, Mac tests, Windows diagnosis and a streamed Mac review."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from time import monotonic_ns, sleep

from bench_impact_long import CASES, ROOT, audit, install, pool, save
from bench_impact_review import tool_stream
from bench_review_content import windows_review
from bonsai_stream import generate
from impact_failure_excerpt import host_question
from impact_plan_capture import validate
from launch_tui import backend_env, health
from native_launcher import digest
from ssh_service import ssh_service

ARCHIVE=ROOT/'docs/evidence/impact-long-20261129.json'
FOOTER='\nEnd of Windows diagnosis. In one sentence identify the failing input, expected and actual values, and the change at equality.'


def run_once(folder,operation,call):
    mark=folder/(operation+'.started')
    mark.touch(exist_ok=False)
    result=call()
    save(folder/(operation+'.json'),result)
    return result


def suite(case,planner,ref):
    if validate(planner['plan'])!=CASES[case][1]:
        raise ValueError('planner selected a different suite')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        install(root,case)
        frames,info=[],{}
        list(tool_stream(root,planner['plan'],frames,info))
    code=audit(case,planner,frames)
    if info['receipt_sha256']!=ref['tool']['receipt_sha256']:
        raise ValueError('receipt differs from E120')
    parts=[text for _,text in frames]
    if ''.join(parts)!=''.join(text for _,text in ref['frames']):
        raise ValueError('changed input')
    return dict(exit=code,receipt_sha256=info['receipt_sha256'],tool_ms=info['end_ns']/1e6,
                assertions=ref['tool']['assertions'],prompt='Test execution log:\n'+''.join(host_question(parts,case)))


def measured(engine,source,start,clock):
    events=[]
    engine.review_local(source,lambda t,e:events.append((t,e)))
    end=monotonic_ns()
    tokens=[(t,e) for t,e in events if e['event']=='token']
    drafts=[(t,e['evaluated']) for t,e in events if e['event']=='drafted']
    done=events[-1][1]
    assert done['event']=='done' and tokens and done['prompt_tokens']==done['reused']+done['evaluated']
    return dict(answer=''.join(e['text'] for _,e in tokens).strip(),ids=[e['id'] for _,e in tokens],
                input_sha256=done['input_sha256'],prompt_tokens=done['prompt_tokens'],reused=done['reused'],
                before_first=sum(n for t,n in drafts if t<clock['first']),
                before_done=sum(n for t,n in drafts if t<clock['done']),
                first_ms=(tokens[0][0]-start)/1e6,task_ms=(end-start)/1e6)


def stream_pair(args,port,model,focused,context):
    prefix=context+'\nWindows is independently diagnosing the same confirmed failure. Its answer follows:\n'
    frames=[]
    clock={}
    usage={}
    def live():
        yield prefix
        for offset,part in generate(dict(port=port,model=model,generation_limit=256),focused,start,usage):
            if part is None:
                clock['done']=start+offset
            else:
                clock.setdefault('first',start+offset)
                frames.append((offset,part))
                yield part
        yield FOOTER
    with closing(pool(args,'adaptive','--review-host-question')) as engine:
        start=monotonic_ns()
        adaptive=measured(engine,live(),start,clock)
    done_offset=clock['done']-start
    def replay():
        yield prefix
        for offset,part in frames:
            sleep(max(0,(start+offset-monotonic_ns())/1e9))
            clock.setdefault('first',monotonic_ns())
            yield part
        sleep(max(0,(start+done_offset-monotonic_ns())/1e9))
        clock['done']=monotonic_ns()
        yield FOOTER
    clock={}
    with closing(pool(args,'wait-all','--review-host-question')) as engine:
        start=monotonic_ns()
        baseline=measured(engine,replay(),start,clock)
    return dict(windows_answer=''.join(t for _,t in frames),windows_tokens=usage['completion_tokens'],
        first_windows_ms=frames[0][0]/1e6,windows_done_ms=done_offset/1e6,frames=frames,
        same_prompt=adaptive['input_sha256']==baseline['input_sha256'],same_tokens=adaptive['ids']==baseline['ids'],
        adaptive=adaptive,wait_all=baseline,focused_prompt_sha256=sha256(focused.encode()).hexdigest())


def main(args):
    src=json.loads(ARCHIVE.read_bytes())
    win=json.loads((args.state/'windows.json').read_bytes())['profiles']['win-27b']
    if win['model']!='bonsai2-27b':
        raise ValueError('wrong Windows model')
    args.out.mkdir(mode=0o700,parents=True,exist_ok=False)
    plans={c:json.loads((args.plans/(c+'.json')).read_bytes()) for c in CASES}
    cases={}
    with ssh_service(win['ssh_host'],win['port'],backend_env()) as (_,port):
        health(port,win['model'],False,require_model=True)
        for case,planner in plans.items():
            receipt=run_once(args.out,'test-'+case,lambda:suite(case,planner,src['cases'][case]))
            def infer():
                start=monotonic_ns()
                reply=windows_review(port,win['model'],receipt['prompt'],limit=96)
                return dict(request_ms=(monotonic_ns()-start)/1e6,**reply)
            result=run_once(args.out,'full-'+case,infer)
            cases[case]=dict(planner=planner,**receipt,windows=result)
        failure,=src['untimed_explanation']['records']
        assert cases[failure['case']]['exit']==1
        pair=run_once(args.out,'focused-stream',lambda:stream_pair(args,port,win['model'],failure['prompt'],
                     cases[failure['case']]['prompt']))
    files=('tests/bench_impact_windows.py','tests/bench_review_content.py','tests/bench_impact_long.py',
           'tests/bench_impact_review.py','tests/impact_plan_capture.py','tools/bonsai_stream.py','tools/ssh_service.py')
    data=dict(verified_on='2026-11-29',scope='Two synthetic cases on a Mac and a real Windows node; single observed stream pair.',
              model=win['model'],mac_model_sha256=digest(args.model),mac_binary_sha256=digest(args.binary),
              e120_sha256=digest(ARCHIVE),sources={p:digest(ROOT/p) for p in files},cases=cases,pair=pair)
    save(args.out/'confirmed.json',data)
    for case,c in cases.items():print(case,c['exit'],c['windows'],flush=True)
    print('focused:',pair['windows_answer'], 'Mac:',pair['adaptive']['answer'],'same tokens:',pair['same_tokens'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('plans','model','backend','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-impact-final')
    p.add_argument('--state',type=Path,default=ROOT/'.cxf-launcher')
    main(p.parse_args())
