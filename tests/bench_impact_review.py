"""Measure local change-impact reviews against the same captured planner and tool timeline."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
from time import monotonic_ns, sleep

from impact_plan_capture import CASES, ROOT, change, validate
from gateway_review_slots import TwoSessionReviewer
from native_launcher import digest
from windows_summary import wire

SLO_MS=5000
PHASES=(('wait-all',1),('adaptive',2),('wait-all',2),('adaptive',1))


def fixture(root,case):
    for candidate,(module,suite,limit,_,_) in CASES.items():
        folder=root/module
        folder.mkdir()
        reference=change(candidate)[2 if candidate=='shipping' else 1]
        effective=change(candidate)[2] if candidate==case else reference
        (folder/'policy.sh').write_text(effective+'\n')
        suite_script(root,module,suite,limit)


def suite_script(root,module,suite,limit):
    (root/(suite+'.sh')).write_text(f'''set -eu
bad=0
i={limit-12}
while [ "$i" -le {limit+20} ]; do
    expected=REJECT
    if [ "$i" -ge {limit} ]; then expected=ACCEPT; fi
    observed=$(/bin/sh ./{module}/policy.sh "$i")
    if [ "$observed" = "$expected" ]; then mark=ok; else mark="not ok"; bad=1; fi
    echo "$mark {module} input=$i expected=$expected actual=$observed"
    i=$((i+1))
done
exit "$bad"
''')


def receipt_end(body,receipt):
    prefix,sep,status=receipt.rpartition(b'\n#test ')
    match=re.fullmatch(rb'exit=([01]) signal=0 timeout=0 io_error=0 bytes=([0-9]+)\n',status)
    if not sep or not match or prefix!=body or len(body)!=int(match[2]):
        raise ValueError('unconfirmed or truncated tool receipt')
    return int(match[1]), '#test '+status.decode()


def tool_stream(root,plan,frames,info):
    suite=validate(plan)
    start=monotonic_ns()
    def add(text):
        frames.append([(monotonic_ns()-start),text])
        return text
    yield add(f"Module: {plan['affected_module']}\nSelected suite: {suite}\n")
    output=b''
    with subprocess.Popen([str(ROOT/'build/tool-receipt-capture'),str(root),suite],stdout=subprocess.PIPE) as proc:
        for header in iter(proc.stdout.readline,b''):
            kind,count=header.split()
            length=int(count)
            if not 0<length<=8192:
                raise ValueError('invalid host frame length')
            value=proc.stdout.read(length)
            if len(value)!=length:
                raise EOFError('partial host frame')
            if kind==b'D' and 'exit' not in info:
                output+=value
                yield add(value.decode())
            elif kind==b'R' and 'exit' not in info:
                code,status=receipt_end(output,value)
                info.update(exit=code,receipt_sha256=sha256(value).hexdigest(),checks=output.count(b'\n'),
                            failures=output.count(b'not ok '),boundary_failure=b'not ok inventory input=12 expected=ACCEPT actual=REJECT\n' in output)
            else:
                raise ValueError('unexpected host record')
        if proc.wait()!=0 or 'exit' not in info:
            raise RuntimeError('test.run did not confirm a terminal receipt')
    yield add(status)
    info['end_ns']=monotonic_ns()-start


def pool(args,policy,profile='--review-test-receipt'):
    return TwoSessionReviewer([str(args.binary.resolve()),'--model',str(args.model.resolve()),'--backend',str(args.backend.resolve()),
        '--gpu-layers','99','--threads','4','--review-sse',policy,'--review-shared-kv',profile],monotonic_ns)


def review(engine,source,case,info,plan,start):
    result=measure(engine,source,start)
    ok=(plan['affected_module']==CASES[case][0] and plan['suite']==CASES[case][1]
        and info['checks']==33 and info['failures']==int(case=='allocation') and info['boundary_failure']==(case=='allocation')
        and info['exit']==int(case=='allocation') and result['answer']==('FAIL' if info['exit'] else 'PASS'))
    return dict(case=case,correct=ok,receipt_sha256=info['receipt_sha256'],**result)


def measure(engine,source,start,receipt_seen=None):
    events=[]
    terminal_times=[]
    def confirmed():
        yield from source
        terminal_times.append(monotonic_ns())
    engine.review_local(confirmed(),lambda t,e:events.append((t,e)))
    end=monotonic_ns()
    if receipt_seen is not None:
        terminal_times=[receipt_seen()]
    tokens=[(t,e) for t,e in events if e['event']=='token']
    answer=''.join(e['text'] for _,e in tokens).strip()
    _,done=events[-1]
    assert done['event']=='done' and done['reused']+done['evaluated']==done['prompt_tokens']
    drafts=[e for _,e in events if e['event']=='drafted']
    evaluated=done['evaluated']+sum(e['evaluated'] for e in drafts)
    return dict(answer=answer,ids=[e['id'] for _,e in tokens],input_sha256=done['input_sha256'],
                first_ms=(tokens[0][0]-start)/1e6,task_ms=(end-start)/1e6,
                pre_end_evaluated=sum(e['evaluated'] for t,e in events if t<terminal_times[0] and e['event']=='drafted'),
                after_end_ms=(tokens[0][0]-terminal_times[0])/1e6,reused=done['reused'],prompt=done['prompt_tokens'],evaluated=done['evaluated'],extra_evaluations=evaluated-done['prompt_tokens'])


def replay(cap):
    start=monotonic_ns()
    for ns,text in cap['frames']:
        sleep(max(0,(start+ns-monotonic_ns())/1e9))
        yield text
    sleep(max(0,(start+cap['tool']['end_ns']-monotonic_ns())/1e9))


def capture(args):
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    with closing(pool(args,'adaptive')) as reviewer,tempfile.TemporaryDirectory() as tmp:
        for case in CASES:
            plan=json.loads((args.plans/(case+'.json')).read_bytes())
            folder=Path(tmp)/case
            folder.mkdir()
            fixture(folder,case)
            info,frames={},[]
            start=monotonic_ns()
            live=review(reviewer,tool_stream(folder,plan['plan'],frames,info),case,info,plan['plan'],start)
            data=dict(planner=plan,frames=frames,tool=info,live=live)
            with (args.out/(case+'.json')).open('x') as f: json.dump(data,f)
            print('live',case,'exit',info['exit'],'checks',info['checks'],'verdict',repr(live['answer']),
                  'correct',live['correct'],flush=True)


def bench(args):
    caps={k:json.loads((args.captures/(k+'.json')).read_bytes()) for k in CASES}
    sources={c['planner']['source'] for c in caps.values()}
    if len(sources)!=1 or not sources <= {'live-provider','fixture'}:
        raise ValueError('mixed or unrecognized plan source')
    live_provider = sources == {'live-provider'}
    rows,phases=[],[]
    for block in range(2):
        for policy,width in (PHASES if block==0 else reversed(PHASES)):
            def task(case):
                c=caps[case]
                start=monotonic_ns()
                sleep(c['planner']['planning_ns']/1e9)
                validate(c['planner']['plan'])
                r=review(engine,replay(c),case,c['tool'],c['planner']['plan'],start)
                if any(r[k]!=c['live'][k] for k in ('ids','input_sha256','receipt_sha256')):
                    raise ValueError('replay diverged from confirmed local execution')
                return r
            with closing(pool(args,policy)) as engine,ThreadPoolExecutor(width) as workers:
                list(workers.map(task,CASES))
                start=monotonic_ns()
                group=list(workers.map(task,list(CASES)*5))
                seconds=(monotonic_ns()-start)/1e9
                assert engine.loads==1
            for i,r in enumerate(group): rows.append(dict(kind='timing',policy=policy,width=width,block=block,trial=i,**r))
            phases.append(dict(policy=policy,width=width,block=block,seconds=seconds))
            print(block,policy,width,'correct',sum(r['correct'] for r in group),'of',len(group),flush=True)
    paths=['tests/impact_plan_capture.py','tests/bench_impact_review.py','tests/tool_receipt_capture.c','tests/agent_basic.c',
        'tools/draftctl.c','tools/gateway_review_slots.py','tools/inference_gateway.py','tools/gateway_sse.py']
    data=dict(experiment='E119',measured_on='2026-11-29',slo_ms=SLO_MS,plan_source=next(iter(sources)),cloud_requests=len(caps) if live_provider else 0,tool_executions=len(caps),
              scope='Synthetic change-impact tasks, sandboxed test.run, local Qwen review, paired timing replay.',
              limits=['Two unique plans and two unique tool executions. Timed arms replay measured planner wait and actual local log offsets.',
                      'Closed loop, one resident model, two physical slots with a shared logical budget of 2080 tokens. Model load excluded.'],
              model_sha256=digest(args.model),binary_sha256=digest(args.binary),driver_sha256=digest(ROOT/'build/tool-receipt-capture'),
              sources={p:digest(ROOT/p) for p in paths},cases={k:{s:c[s] for s in ('planner','tool','live')} for k,c in caps.items()},
              phases=phases,rows=rows)
    for k in caps:
        data['cases'][k]['offset_ns_and_bytes']=[[ns,len(text.encode())] for ns,text in caps[k]['frames']]
        data['cases'][k]['trace_sha256']=sha256(wire(caps[k]['frames'])).hexdigest()
    with args.out.open('x') as f: json.dump(data,f,indent=2);f.write('\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('capture','bench'))
    p.add_argument('--plans',type=Path);p.add_argument('--captures',type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--model',required=True,type=Path);p.add_argument('--backend',required=True,type=Path)
    p.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-impact')
    a=p.parse_args()
    if a.out.exists():p.error('use a new destination')
    (capture if a.action=='capture' else bench)(a)
