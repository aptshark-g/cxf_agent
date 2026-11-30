"""E120. Reuse E119 plans; compare local diagnoses on two paced black-box test logs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import re
import tempfile
from time import monotonic_ns, sleep

from bench_impact_review import PHASES, SLO_MS, fixture, measure, pool, receipt_end, replay, tool_stream
from impact_plan_capture import CASES, ROOT, validate
from native_launcher import digest
from impact_failure_excerpt import explains_boundary, host_question, with_excerpt

PLANS=ROOT/'docs/evidence/impact-review-20261129.json'
PROFILE='--review-test-failure'
BATCHES=24
PER_BATCH=24
EXPECTED_FAILURE='not ok inventory input=12 expected=ACCEPT actual=REJECT'


def install(root,case):
    fixture(root,case)
    for module,suite,limit,*_ in CASES.values():
        (root/(suite+'.sh')).write_text(f'''set -eu
failed=0
n=0
while [ "$n" -lt {BATCHES*PER_BATCH} ]; do
    value=$((n * 181 % {BATCHES*PER_BATCH}))
    expected=REJECT
    if [ "$value" -ge {limit} ]; then expected=ACCEPT; fi
    actual=$(/bin/sh ./{module}/policy.sh "$value")
    if [ "$expected" != "$actual" ]; then
        echo "not ok {module} input=$value expected=$expected actual=$actual"
        failed=1
    fi
    n=$((n+1))
    if [ $((n % {PER_BATCH})) -eq 0 ]; then
        echo "{suite} batch $((n/{PER_BATCH})) complete; checked $n inputs"
    fi
done
exit "$failed"
''')


def audit(case,planner,frames):
    module,suite,*_=CASES[case]
    assert validate(planner['plan'])==suite
    times=[ns for ns,_ in frames]
    assert times==sorted(times) and times[0]>=0
    assert frames[0][1]==f'Module: {module}\nSelected suite: {suite}\n'
    body=''.join(text for _,text in frames[1:-1])
    receipt=(body+'\n'+frames[-1][1]).encode()
    code,_=receipt_end(body.encode(),receipt)
    lines=body.splitlines()
    batches=[line for line in lines if not line.startswith('not ok ')]
    mismatches=[line for line in lines if line.startswith('not ok ')]
    assert batches==[f'{suite} batch {i} complete; checked {i*PER_BATCH} inputs' for i in range(1,BATCHES+1)]
    assert mismatches==([EXPECTED_FAILURE] if case=='allocation' else [])
    assert code==int(bool(mismatches))
    return code


def diagnosis(code,answer):
    if code==0:
        return answer.strip().upper().rstrip('.')=='NONE'
    if code!=1:
        raise ValueError('unconfirmed exit')
    return bool(re.fullmatch(r'(?:not ok\s+)?inventory\s+input=12\s+expected=ACCEPT\s+actual=REJECT[.]?',
                             answer.strip(),re.IGNORECASE))


def review(engine,parts,start):
    terminal=[]
    def marked():
        for part in parts:
            if part.startswith('#test '):
                terminal.append(monotonic_ns())
            yield part
    def receipt_time():
        stamp,=terminal
        return stamp
    return measure(engine,marked(),start,receipt_time)


def capture(args):
    original=json.loads(PLANS.read_bytes())
    caps={}
    with closing(pool(args,'adaptive',PROFILE)) as engine,tempfile.TemporaryDirectory() as tmp:
        for case in CASES:
            planner=original['cases'][case]['planner']
            root=Path(tmp)/case
            root.mkdir()
            install(root,case)
            frames,info=[],{}
            (args.out/(case+'.started')).touch(exist_ok=False)
            live=review(engine,tool_stream(root,planner['plan'],frames,info),monotonic_ns())
            code=audit(case,planner,frames)
            assert code==info['exit']
            caps[case]=dict(planner=planner,frames=frames,tool=dict(exit=code,end_ns=info['end_ns'],
                assertions=BATCHES*PER_BATCH,receipt_sha256=info['receipt_sha256']),live=live)
            save(args.out/(case+'.json'),caps[case])
            print(case,'exit',code,'log ms',round(info['end_ns']/1e6),'diagnosis',repr(live['answer']),flush=True)
    return caps


def save(path,data):
    with path.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')


def run(args):
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    profile='--review-host-question' if args.host_question else PROFILE
    def prepare(parts,case):
        if args.host_question:
            return host_question(parts,case)
        return with_excerpt(parts) if args.archived else parts
    grade=explains_boundary if args.host_question else diagnosis
    if args.archived:
        baseline=json.loads(args.archived.read_bytes())
        if baseline['experiment']!='E120' or baseline['plans_sha256']!=digest(PLANS):
            raise ValueError('wrong planning archive')
        caps=baseline['cases']
        previous=json.loads(PLANS.read_bytes())['cases']
        with closing(pool(args,'wait-all',profile)) as engine:
            for case,cap in caps.items():
                if cap['planner']!=previous[case]['planner'] or audit(case,cap['planner'],cap['frames'])!=cap['tool']['exit']:
                    raise ValueError('archived plan or receipt mismatch')
                cap['reference']=review(engine,prepare(replay(cap),case),monotonic_ns())
                print(case,'host exit',cap['tool']['exit'],'focused diagnosis',repr(cap['reference']['answer']),flush=True)
    else:
        caps=capture(args)
    rows,phases=[],[]
    for block in range(2):
        for policy,width in (PHASES if block==0 else reversed(PHASES)):
            def task(case):
                cap=caps[case]
                start=monotonic_ns()
                sleep(cap['planner']['planning_ns']/1e9)
                validate(cap['planner']['plan'])
                parts=prepare(replay(cap),case)
                reference=cap.get('reference',cap['live'])
                result=review(engine,parts,start)
                assert result['input_sha256']==reference['input_sha256']
                return dict(case=case,correct=grade(cap['tool']['exit'],result['answer']),
                            tokens_match=result['ids']==reference['ids'],**result)
            with closing(pool(args,policy,profile)) as engine, ThreadPoolExecutor(width) as jobs:
                list(jobs.map(task,CASES))
                start=monotonic_ns()
                group=list(jobs.map(task,list(CASES)*5))
                seconds=(monotonic_ns()-start)/1e9
                assert engine.loads==1
            phase=dict(policy=policy,width=width,block=block,seconds=seconds)
            phases.append(phase)
            rows.extend(dict(kind='timing',trial=i,policy=policy,width=width,block=block,**r) for i,r in enumerate(group))
            save(args.out/f'{block}-{policy}-{width}.json',dict(phase=phase,rows=group))
            print(block,policy,width,'correct',sum(r['correct'] for r in group),'of',len(group),flush=True)
    paths=['tests/bench_impact_long.py','tests/bench_impact_review.py','tests/impact_plan_capture.py',
           'tests/tool_receipt_capture.c','tests/agent_basic.c','tests/agent_sandbox.c','tools/draftctl.c',
           'tests/impact_failure_excerpt.py','tools/draft_review_sse.c','tools/gateway_review_slots.py','tools/native_review_process.py','src/llama.c']
    save(args.out/'measured.json',dict(experiment='E120',measured_on='2026-11-29',
        scope='Archived Flash plans; two real local suites with progress; local Metal inference per replay.',
        limits=['Two unique synthetic change sets. Planner waits, tool bytes and timing are replayed in formal arms.',
                'Correct diagnostic throughput uses the measured model output; host exit determines test status.'],
        cloud_requests=0,tool_executions=0 if args.archived else 2,slo_ms=SLO_MS,plans_sha256=digest(PLANS),model_sha256=digest(args.model),
        binary_sha256=digest(args.binary),driver_sha256=digest(ROOT/'build/tool-receipt-capture'),
        runtime_sha256=digest(args.backend/'libllama.0.4.0.dylib'),model='Qwen3-1.7B Tool Q3_K_M',
        total_kv=2080,threads=4,gpu_layers=99,sources={p:digest(ROOT/p) for p in paths},cases=caps,phases=phases,rows=rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for field in ('out','model','backend'):
        parser.add_argument('--'+field,required=True,type=Path)
    parser.add_argument('--host-question',action='store_true',help='Attach the verified host question and policy diff at final commit.')
    parser.add_argument('--archived',type=Path,help='Use a confirmed E120 run, adding the observed assertion after its host receipt.')
    parser.add_argument('--binary',type=Path,default=ROOT/'build/draftctl-impact-long')
    args=parser.parse_args()
    if args.host_question and not args.archived:
        parser.error('--host-question requires a captured run')
    run(args)
