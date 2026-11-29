"""E97. Teach one cxf workflow with a live Flash trace, then test a frozen skill on xLAM."""
import argparse
from contextlib import ExitStack
from datetime import datetime
import getpass
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from bench_directory_prompt_forms import apply_template, native_request, sha_text
from bench_xlam_full_agent import BINARY, ROOT, WORKFLOWS, ack_service, flags, initial_files, masked, trace_turns
from bench_xlam_service import ALIAS, XLAM, measured_server
from bench_xlam_tool_example import SELECT_EXAMPLE, replace_example
from test_quantized_agent_tools import chat_template, digest, received
from test_xlam_service import post, recorded_requests
from run_inference_gateway import SAN, certificates, daemon
from inference_gateway import MODEL

REF = ROOT/'docs/evidence/xlam-full-agent-20261126.json'
ARCHIVE = ROOT/'docs/evidence/xlam-teacher-skill-20261126.json'
SKILL = ROOT/'docs/skills/copy-verified-value/SKILL.md'
DEMO = ('brief.md','label.txt','VIOLET_208')
CASES = [('note.txt','copy.txt','IRIS_617'),('ticket.txt','result.txt','OAK_384'),
         ('memo.md','answer.txt','LIME_923'),('jobs/input.txt','jobs/output.txt','PINE_756')]
SKILL_REQUEST = (
    'Convert the supplied successful cxf trace into a compact skill for xLAM 1B. Return only the skill body, '
    'no frontmatter or surrounding fence. Use the native xLAM format with one JSON tool-call array per turn. '
    'Include a short worked example derived from the trace: read a field, write its value, read the new file, '
    'then reply with just the value. Show the directory-relative paths and the correctly escaped newline in the '
    'single string args for fs_write_apply. Indicate where to wait for real tool results. Bind filenames and '
    'value anew for each user request. Do not add a script or a new tool. Keep it below 1000 characters.')
def today():
    return str(datetime.now(ZoneInfo('Asia/Shanghai')).date())


def prompt_for(source, dest):
    return WORKFLOWS['copy_verify'][0].replace('note.txt',source).replace('copy.txt',dest)


def score(source,dest,value,pairs,executed,files,initial,answer,rc,other_effect):
    wanted=('fs.read','fs.write_apply','fs.read')
    checks=(
        lambda arg,body: arg==source and ('ANSWER='+value) in body.partition('\n')[2].splitlines(),
        lambda arg,body: arg==dest+'\n'+value and body.strip()=='wrote '+str(len(value.encode())),
        lambda arg,body: arg==dest and body.partition('\n')[2]==value)
    step=0
    for name,arg,body in pairs:
        if step<len(wanted) and name==wanted[step] and checks[step](arg,body):
            step+=1
    writes=[name for name,status in executed if name in ('fs.write_apply','fs.edit','fs.replace_line','fs.append','fs.write_new') and status==0]
    state=files=={**initial,dest:value.encode()} and not other_effect
    exact=rc==0 and answer==value
    return dict(source_read=step>=1,write_receipt=step>=2,readback=step==3,one_write=writes==['fs.write_apply'],
                disk_ok=state,contains_value=value in answer,exact_answer=exact,
                passed=step==3 and writes==['fs.write_apply'] and state and exact)


def receipt_order(turns,source,dest,value):
    def has(history,tool,arg,content):
        return any(n==tool and a==arg and b.partition('\n')[2]==content for n,a,b in history)
    wrote_after_read=False
    read_after_write=False
    for history,calls in turns:
        if read_after_write and has(history,'fs.read',dest,value):
            return True
        if wrote_after_read and ('fs.read',0) in calls:
            read_after_write |= any(n=='fs.write_apply' and a==dest+'\n'+value and b.startswith('wrote ')
                                    for n,a,b in history)
        if ('fs.write_apply',0) in calls:
            wrote_after_read |= has(history,'fs.read',source,'ANSWER='+value+'\n')
    return False


def run_task(sample,folder,port,local_port,model,prepare,aux,cloud=False):
    source,dest,value=sample
    user=prompt_for(source,dest)
    catalog=json.loads((ROOT/'docs/tools-catalog.json').read_text())
    expected_names=catalog['profiles']['combined']
    initial=initial_files('copy_verify',0)
    del initial['note.txt']
    initial[source]='ANSWER='+value+'\n'
    initial={k:v.encode() for k,v in initial.items()}
    env={k:v for k,v in os.environ.items() if not k.startswith(('CXF_','LLAMA_ARG_','OPENAI_','ANTHROPIC_','DEEPSEEK_'))}
    with tempfile.TemporaryDirectory() as tmp, ack_service() as (peer,posts):
        work=Path(tmp)/'work'
        for path,data in initial.items():
            path=work/path
            path.parent.mkdir(exist_ok=True,parents=True)
            path.write_bytes(data)
        cfg=Path(tmp)/'local.json'
        cfg.write_text(json.dumps({'api':{'url':f'http://127.0.0.1:{local_port}/v1/chat/completions','model':ALIAS}}))
        options=flags('combined',work,peer,cfg)
        if cloud:
            options[options.index('--model-scope')+1]='cloud'
            options+=['--cloud-egress','workspace']
        argv=[str(BINARY),*options]
        env.update(CXF_LLM_URL=f'http://127.0.0.1:{port}/v1/chat/completions',CXF_LLM_MODEL=model,CXF_LLM_TIMEOUT_MS='45000')
        menu=subprocess.run(argv+['--repl'],input='/tools\n/quit\n',cwd=work,env=env,text=True,capture_output=True,check=True)
        tools,=[json.loads(line) for line in menu.stdout.splitlines() if line.startswith('[')]
        assert [d['function']['name'] for d in tools]==expected_names and all(x in catalog['tools'] for x in tools)
        renders=[]
        def check(body):
            assert body['tools']==tools and body['tool_choice']=='auto' and body['temperature']==0
            if not renders:
                assert body['messages'][1:]==[{'role':'user','content':user}]
            out,audit=prepare(body)
            renders.append(audit)
            return out
        with recorded_requests(port,prepare=check) as (relay,records):
            env['CXF_LLM_URL']=f'http://127.0.0.1:{relay}/v1/chat/completions'
            proc=subprocess.run(argv+['--trace',str(folder/'trace')],input=user+'\n',cwd=work,env=env,
                                text=True,capture_output=True,timeout=150)
        (folder/'stderr').write_text(proc.stderr)
        (folder/'stdout').write_text(proc.stdout)
        trace=(folder/'trace').read_bytes()
        assert proc.returncode in (0,1) and b'=== summary ===' in trace and len(renders)==len(records)>0
        pairs=received(trace)
        turns=trace_turns(trace)
        calls=[action for _,actions in turns for action in actions]
        files={p.relative_to(work).as_posix():p.read_bytes() for p in work.rglob('*') if p.is_file()}
        answer=proc.stdout.strip()
        row=dict(source=source,destination=dest,value=value,prompt=user,answer=masked(answer),exit=proc.returncode,
                 model_calls=len(records),http_statuses=[status for _,status,_ in records],
                 response_models=sorted({r.get('model','') for _,status,r in records if status==200}),
                 requested=[[{'name':c['function']['name'],'args':masked(c['function']['arguments'])}
                             for c in (reply.get('choices') or [{'message':{}}])[0]['message'].get('tool_calls',[])]
                            for _,_,reply in records],
                 executed=calls,receipts=[dict(name=n,args=masked(a),content=masked(b)) for n,a,b in pairs],
                 destination_hex=files[dest].hex() if dest in files else None,
                 changed_files=sorted(k for k in initial.keys()|files.keys() if initial.get(k)!=files.get(k)),
                 renders=renders,schemas_sha256=sha_text(json.dumps(tools,ensure_ascii=False)),
                 **score(source,dest,value,pairs,calls,files,initial,answer,proc.returncode,posts or aux))
        row['ordered_rounds']=receipt_order(turns,source,dest,value)
        row['passed'] &= row['ordered_rounds']
        return row


def write_json(path,data):
    with path.open('x') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
        f.write('\n')


def teach(args):
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    env={k:v for k,v in os.environ.items() if not k.startswith(('CXF_','DEEPSEEK_','OPENAI_','ANTHROPIC_'))}
    token=os.environ.get('DEEPSEEK_API_KEY') or getpass.getpass('DeepSeek credential (hidden): ')
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        folder=Path(tmp)
        gateway=daemon(stack,folder,env,'serve','server','--allow-client-sha256',certificates(folder,env),
                       '--max-tokens','768','--key-stdin',token=token)
        del token
        bridge=int(daemon(stack,folder,env,'bridge','client','--gateway','127.0.0.1','--gateway-port',gateway,'--server-name',SAN))
        # Teacher receives only the synthetic workspace; the unused helper is a fixture peer.
        with ack_service() as (local,aux):
            demo=run_task(DEMO,out,bridge,local,MODEL,lambda b:(b,dict(system=b['messages'][0]['content'])),aux,cloud=True)
        write_json(out/'teacher.json',demo)
        if not demo['passed']:
            raise RuntimeError(f"teacher demonstration did not pass; HTTP {demo['http_statuses']}")
        # Avoid machine-specific file-version identifiers in the reusable example.
        trajectory={k:demo[k] for k in ('prompt','requested','receipts','answer')}
        status,raw=post(bridge,'/v1/chat/completions',dict(model=MODEL,temperature=0,max_tokens=768,
                        messages=[dict(role='system',content=SKILL_REQUEST),
                                  dict(role='user',content=json.dumps(trajectory,ensure_ascii=False))]))
        if status!=200:
            raise RuntimeError(f'skill drafting returned HTTP {status}')
        reply=json.loads(raw)
        body=reply['choices'][0]['message']['content'].strip()
        assert 0<len(body)<=2200 and not reply['choices'][0]['message'].get('tool_calls')
        (out/'body.txt').write_text(body+'\n')
        write_json(out/'distillation.json',dict(request=SKILL_REQUEST,model=reply['model'],body_sha256=sha_text(body+'\n')))
        print('Teacher passed:',demo['model_calls'],'model calls, skill draft',len(body),'characters')


def skill_body(text):
    front,body=text.removeprefix('---\n').split('\n---\n',1)
    assert 'name: copy-verified-value' in front and 'description: ' in front
    return body.strip()


def render_skill(teacher, draft):
    """Use the teacher's procedure, with its observed actions serialized for xLAM."""
    assert teacher['passed']
    intro=draft.split('Example:',1)[0].strip()
    if not intro or '[' in intro or len(intro)>1200:
        raise ValueError('Expected a short prose procedure before the worked example')
    example=[]
    receipts=iter(teacher['receipts'])
    for turn in teacher['requested']:
        if turn:
            call,=turn
            arguments=json.loads(call['args'])
            receipt=next(receipts)
            assert (receipt['name'].replace('.','_'),receipt['args'])==(call['name'],arguments['args'])
            content=receipt['content']
            if call['name']=='fs_read':
                content=content.partition('\n')[2]
            action=json.dumps([dict(name=call['name'],arguments=arguments)],separators=(',',':'),ensure_ascii=False)
            example.extend(['Assistant:',action,'Tool result (excerpt):',content.rstrip('\n')])
    assert next(receipts,None) is None and len(example)==12
    return intro+'\n\n'+'\n'.join(example+['Assistant:',teacher['answer']])


def render(args):
    teacher=json.loads((args.teacher/'teacher.json').read_text())
    original=(args.teacher/'body.txt').read_text()
    assert receipt_order(trace_turns((args.teacher/'trace').read_bytes()),*DEMO)
    assert sha_text(original)==json.loads((args.teacher/'distillation.json').read_text())['body_sha256']
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open('x') as f:
        f.write('---\nname: copy-verified-value\ndescription: Copy the ANSWER field from a source file to a new file and verify it by reading it back in cxf.\n---\n\n')
        f.write(render_skill(teacher,original)+'\n')


def students(args):
    assert platform.system()=='Darwin' and platform.machine()=='arm64'
    ref=json.loads(REF.read_text())
    if args.teacher:
        teacher=json.loads((args.teacher/'teacher.json').read_text())
        draft=json.loads((args.teacher/'distillation.json').read_text())
        original=(args.teacher/'body.txt').read_text()
        teacher['ordered_rounds']=receipt_order(trace_turns((args.teacher/'trace').read_bytes()),*DEMO)
    else:
        archived=json.loads(ARCHIVE.read_text())
        teacher,draft=archived['teacher'],archived['distillation']
        original=draft['raw_body']
    body=skill_body(SKILL.read_text())
    assert teacher['passed'] and draft['body_sha256']==sha_text(original)
    assert body==render_skill(teacher,original)
    assert teacher['ordered_rounds']
    assert all(v not in body for _,_,v in CASES)
    profile=json.loads(args.profiles.read_text())['profiles'][ALIAS]
    runtime=Path(profile['runtime'])
    model=Path(profile['gguf'])
    assert digest(model)==ref['models'][XLAM]['sha256']
    binaries={k:digest(BINARY if k=='http_agent' else runtime/k) for k in ref['binaries_sha256']}
    assert binaries==ref['binaries_sha256']
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    template=out/'extension.jinja'
    template.write_text(replace_example(chat_template(model,runtime).decode(),SELECT_EXAMPLE))
    assert digest(template)==ref['candidate_template_sha256']
    controls=next(r for r in ref['rows'] if r['case']=='copy_verify' and r['arm']=='both')
    rows=[]
    for i,sample in enumerate(CASES):
        for arm in (('no_skill','skill') if i%2==0 else ('skill','no_skill')):
            folder=out/f'{i+1}-{arm}'
            folder.mkdir()
            with measured_server(profile,folder,template_file=template) as port, recorded_requests(port) as (helper,aux):
                def prepare(request):
                    host=request['messages'][0]['content']
                    assert host==ref['systems']['combined']
                    render=lambda b:apply_template(port,b)
                    base,_=native_request(request,host,host,render)
                    no_skill=render(base)
                    extra='\n'+body if arm=='skill' else ''
                    wire,audit=native_request(request,host,host+extra,render)
                    assert no_skill.count(host)==1 and render(wire)==no_skill.replace(host,host+extra,1)
                    audit['baseline_sha256']=sha_text(no_skill)
                    return wire,audit
                row=run_task(sample,folder,port,helper,ALIAS,prepare,aux)
            assert row['schemas_sha256']==controls['schema_sha256']
            if i==0:
                assert row['renders'][0]['baseline_sha256']==controls['rendered_sha256'][0]
            rows.append(dict(kind='agent_task',fixture=i+1,case='copy_verify',arm=arm,**row))
            print(i+1,arm,*[row[k] for k in ('source_read','write_receipt','readback','disk_ok','exact_answer')],flush=True)
        assert rows[-1]['renders'][0]['baseline_sha256']==rows[-2]['renders'][0]['baseline_sha256']
    files=[*ref['sources_sha256'],'tests/bench_xlam_teacher_skill.py','tests/test_xlam_teacher_skill.py']
    write_json(out/'results.json',dict(experiment='E97',measured_on=today(),system='macOS '+platform.mac_ver()[0],
               hardware=ref['hardware'],models=ref['models'],binaries_sha256=binaries,reference_e96_sha256=digest(REF),
               sources_sha256={p:digest(ROOT/p) for p in files},teacher=teacher,distillation=dict(draft,raw_body=original),
               skill_sha256=digest(SKILL),skill_bytes=len(body.encode()),
               candidate_template_sha256=digest(template),rows=rows,scope='Four pairs, E96 combined tools and cxf + E95 prompt, one frozen skill injected by the benchmark host.',
               limits=['One cold run per fixture and condition. Explicit skill loading. Only tested the read/write/read workflow.']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('teach')
    t.add_argument('--out',type=Path,required=True)
    r=sub.add_parser('render')
    r.add_argument('--teacher',type=Path,required=True)
    r.add_argument('--out',type=Path,required=True)
    s=sub.add_parser('students')
    s.add_argument('--teacher',type=Path,help='Fresh teacher run; default uses the frozen E97 demonstration')
    for arg in ('profiles','out'):
        s.add_argument('--'+arg,type=Path,required=True)
    a=parser.parse_args()
    {'teach':teach,'render':render,'students':students}[a.mode](a)
