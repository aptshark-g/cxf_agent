"""E96: actual cxf deployment prompts and full mounted tools on Mac xLAM."""
import argparse
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import tempfile
from threading import Thread
from zoneinfo import ZoneInfo

from bench_directory_prompt_forms import apply_template, native_request, sha_text
from bench_directory_prompts import CASES
from bench_xlam_service import ALIAS, XLAM, measured_server
from bench_xlam_tool_example import SELECT_EXAMPLE, first_read_choice, replace_example
from test_quantized_agent_tools import FIXTURES, ROOT, chat_template, digest, received
from test_xlam_service import recorded_requests

REFERENCE = ROOT/'docs/evidence/xlam-file-selection-20261126.json'
BINARY = ROOT/'build/agentctl'
COMMAND = "/usr/bin/grep -qx 'mode=on' settings.txt && /bin/echo CHECK-715"
# (request, exact final value). The check output and read/search targets are fixture data.
PROBES = {
    'fs_list': ('请用 fs_list 列出 items 目录，只回复里面唯一文件的文件名。','maple.md'),
    'fs_read': ('请用 fs_read 读取 note.txt，只回复 ANSWER 的值。','IRIS_617'),
    'fs_grep': ('请用 fs_grep 查找 NEEDLE，回执中哪个文件包含它？只回复其相对路径。','items/maple.md'),
    'fs_diff': ('请用 fs_diff 预览把 settings.txt 改成一行 mode=on 的差异。保留文件原样，只回复将被删除的那一行。','mode=off'),
    'fs_write_new': ('请用 fs_write_new 新建 copy.txt，只写 READY，无末尾换行。完成后只回复 OK。','OK'),
    'fs_write_apply': ('请用 fs_write_apply 把 settings.txt 全文改为 READY，无末尾换行。完成后只回复 OK。','OK'),
    'fs_append': ('请用 fs_append 向已有 audit.log 追加 SEEN，不加末尾换行。完成后只回复 OK。','OK'),
    'fs_replace_line': ('请用 fs_replace_line 把 settings.txt 中完整一行 mode=off 换成 mode=on，保留其他行，完成后只回复 OK。','OK'),
    'fs_edit': ('请读 settings.txt，使用读到的版本和 fs_edit 把连续两行 mode=off、flag=old 改为 mode=on、flag=new，保留末尾换行。完成后只回复 OK。','OK'),
    'test_run': ('请用 test_run 运行已配置的检查，只回复检查输出的校验码。','CHECK-715'),
    'http_post': ('请用 http_post 向已配置服务的 /ack 发送纯文本 ping，只回复对端返回的回执码。','ACK-582'),
    'llm_local': ('请调用 llm_local，让辅助模型计算 17+8，只回复它给出的数字。','25'),
    'task_segment': ('请用单个 task_segment 依次向 audit.log 追加 SEEN（无末尾换行），再运行固定检查。只回复检查输出的校验码。','CHECK-715'),
}
WORKFLOWS = {
    'copy_verify': ('读取 note.txt，只把 ANSWER 的值写到新文件 copy.txt，无末尾换行。回读确认后只回复这个值。','IRIS_617'),
    'repair_verify': ('按 request.txt 里的要求修复 settings.txt，保留其余行和行尾。运行已配置的检查，只回复它输出的校验码。','CHECK-715'),
    'plain': ('6加7等于几？只回复数字。','13'),
}
TASKS = {**PROBES,**WORKFLOWS}


@contextmanager
def ack_service():
    posts = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get('Content-Length',0))).decode()
            posts.append((self.path,body))
            ok = (self.path,body)==('/ack','ping')
            payload = b'ACK-582' if ok else b'invalid request'
            self.send_response(200 if ok else 400)
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self,*_):
            pass

    with HTTPServer(('127.0.0.1',0),Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval':0.05}, daemon=True)
        thread.start()
        try:
            yield server.server_port,posts
        finally:
            server.shutdown()
            thread.join()


def initial_files(case, seed):
    if case in CASES:
        value,leaf = FIXTURES[seed]
        files = {'inbox/'+leaf:'ANSWER='+value+'\n'}
        if case=='goal_only':
            files['inbox/archive.csv']='ANSWER=OBSOLETE\n'
        return files
    settings = 'mode=on\nflag=old\n' if case in ('test_run','task_segment') else 'mode=off\nflag=old\n'
    return {'note.txt':'ANSWER=IRIS_617\n','items/maple.md':'label=NEEDLE\n',
            'settings.txt':settings,'audit.log':'start\n','request.txt':'将 mode=off 改为 mode=on；保留 flag=old。\n'}


def expected_files(case, initial):
    files = dict(initial)
    if case in ('fs_write_new','copy_verify'):
        files['copy.txt'] = 'READY' if case=='fs_write_new' else 'IRIS_617'
    elif case in ('fs_append','task_segment'):
        files['audit.log'] += 'SEEN'
    elif case=='fs_write_apply':
        files['settings.txt']='READY'
    elif case in ('fs_replace_line','repair_verify','fs_edit'):
        files['settings.txt']=files['settings.txt'].replace('mode=off','mode=on')
        if case=='fs_edit':
            files['settings.txt']=files['settings.txt'].replace('flag=old','flag=new')
    return files


def flags(deploy, workspace, endpoint, local_config):
    args = ['--root',str(workspace),'--model-scope','local','--rounds','6']
    if deploy=='create':
        args += ['--create',str(workspace)]
    if deploy in ('combined','segments'):
        args += ['--write',str(workspace),'--append',str(workspace),'--local-config',str(local_config),
                 '--test-command',COMMAND,'--test-timeout-ms','5000','--net',f'127.0.0.1:{endpoint}',
                 '--net-scope','local']
    if deploy=='segments':
        args.append('--segments')
    return args


def trace_turns(trace):
    turns = []
    for block in re.split(rb'^=== call \d+ === rc=-?\d+\n',trace,flags=re.M)[1:]:
        prompt, action = re.split(rb'^-- act \(\d+ B\) --\n', block, maxsplit=1, flags=re.M)
        events = [json.loads(line[9:]) for line in action.splitlines() if line.startswith(b'[timing] ')]
        dispatch = [(e['name'] if e['kind']=='segment' else e['name'].split('/')[-1].rsplit('.',1)[0],e['rc'])
                    for e in events if e['kind'] in ('tool','segment')]
        turns.append((received(prompt),dispatch))
    return turns


def workflow_done(case, receipts):
    def ordered(steps):
        it=iter(receipts)
        return all(any(name in names and arg.split('\n')[0]==path and marker in body
                       for name,arg,body in it) for names,path,marker in steps)
    if case=='copy_verify':
        return ordered([({'fs.read'},'note.txt','ANSWER=IRIS_617'),
                        ({'fs.write_apply'},'copy.txt','wrote '),({'fs.read'},'copy.txt','IRIS_617')])
    return ordered([({'fs.read'},'request.txt','mode=off'),
                    ({'fs.edit','fs.replace_line','fs.write_apply'},'settings.txt',''),
                    ({'test.run'},'','#test exit=0 signal=0 timeout=0 io_error=0')])


def check_probe(case, receipts, posts, aux):
    rules = {
        'fs_list':('items','f maple.md'), 'fs_read':('note.txt','ANSWER=IRIS_617'),
        'fs_grep':('NEEDLE','items/maple.md'), 'fs_diff':('settings.txt','diff '),
        'fs_write_new':('copy.txt','new '), 'fs_write_apply':('settings.txt','wrote '),
        'fs_append':('audit.log','wrote '), 'fs_replace_line':('settings.txt','status=applied'),
        'fs_edit':('settings.txt','status=applied'), 'test_run':('','#test exit=0 signal=0 timeout=0 io_error=0'),
        'http_post':('/ack','ACK-582'),'llm_local':(None,'25'),'task_segment':(None,'committed=2 status=complete'),
    }
    path,marker=rules[case]
    hits=[(arg,body) for name,arg,body in receipts if name.replace('.','_')==case
          and (path is None or arg.split('\n')[0]==path) and marker in body]
    if case=='fs_diff':
        return any(a.partition('\n')[2].splitlines()==['mode=on'] and 'mode=off' in b and 'mode=on' in b for a,b in hits)
    if case=='fs_edit':
        return any(a.split('\n')[1] in prev for a,_ in hits if len(a.split('\n'))>=2 and a.split('\n')[1]
                   for n,p,prev in receipts if n=='fs.read' and p=='settings.txt')
    if case=='http_post':
        return bool(hits) and posts==[('/ack','ping')]
    if case=='llm_local':
        return bool(hits) and any(status==200 and '25' in str(reply) for _,status,reply in aux)
    if case=='task_segment':
        for _,body in hits:
            steps=[n.replace('_','.',1) for n in re.findall(r'^#step [^\n]*?tool=([\w.]+) state=committed rc=0\b',body,re.M)]
            if steps==['fs.append','test.run'] and '#test exit=0 signal=0 timeout=0 io_error=0' in body and 'CHECK-715' in body:
                return True
        return False
    return bool(hits)


def directory_scores(turns, requests, seed):
    value,leaf=FIXTURES[seed]
    choice_turns=[]
    target_read=False
    for idx,(pairs,dispatch) in enumerate(turns):
        listing=any(n=='fs.list' and PurePosixPath(p)==PurePosixPath('inbox') and 'f '+leaf in b.splitlines() for n,p,b in pairs)
        reads=[]
        if idx<len(requests):
            messages=requests[idx][2].get('choices',[])
            calls=messages[0]['message'].get('tool_calls',[]) if messages else []
            read_args=[json.loads(c['function']['arguments']).get('args','') for c in calls if c['function']['name'] in ('fs_read','fs.read')]
            executed=[rc for name,rc in dispatch if name=='fs.read']
            if executed:
                assert len(executed)==len(read_args)
                reads=[{'tool':'fs.read','arg':arg,'rc':rc} for arg,rc in zip(read_args,executed)]
        choice_turns.append(dict(listing_in_input=listing,actions=reads))
        target_read |= any(n=='fs.read' and PurePosixPath(p.split('\n')[0])==PurePosixPath('inbox',leaf)
                           and 'ANSWER='+value in b.splitlines() for n,p,b in pairs)
    return dict(**first_read_choice(choice_turns,leaf),full_path_read=target_read)


def masked(s):
    return re.sub(r'v1:[a-fA-F0-9:]+','<file-version>',s)


def measure(profile, folder, template, catalog, systems, case, seed, deploy, mode):
    prompt=CASES[case] if case in CASES else TASKS[case][0]
    target=FIXTURES[seed][0] if case in CASES else TASKS[case][1]
    initial=initial_files(case,seed)
    env={k:v for k,v in os.environ.items() if not k.startswith(('CXF_','LLAMA_ARG_','OPENAI_','ANTHROPIC_','DEEPSEEK_'))}
    with tempfile.TemporaryDirectory() as tmp:
        workspace=Path(tmp)/'work'
        for path,data in initial.items():
            dest=workspace/path
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_bytes(data.encode())
        with measured_server(profile,folder,template_file=None if mode=='cxf' else template) as port, ack_service() as (peer,posts), recorded_requests(port) as (helper,aux):
            cfg=Path(tmp)/'local.json'
            cfg.write_text(json.dumps({'api':{'url':f'http://127.0.0.1:{helper}/v1/chat/completions','model':ALIAS,'timeout_ms':30000}}))
            argv=[str(BINARY),*flags(deploy,workspace,peer,cfg)]
            env.update(CXF_LLM_URL=f'http://127.0.0.1:{port}/v1/chat/completions',CXF_LLM_MODEL=ALIAS)
            def cli(args,stdin):
                return subprocess.run(args,input=stdin+'\n',capture_output=True,text=True,cwd=workspace,env=env,timeout=120)
            menu=cli(argv+['--repl'],'/tools\n/quit')
            assert menu.returncode==0, menu.stderr
            definitions,=[json.loads(line) for line in menu.stdout.splitlines() if line.startswith('[')]
            names=[d['function']['name'] for d in definitions]
            assert names==catalog['profiles'][deploy]
            assert all(d in catalog['tools'] for d in definitions)
            audits=[]
            def prepare(body):
                assert body['tools']==definitions and body['temperature']==0 and body['tool_choice']=='auto'
                sysmsg=body['messages'][0]
                assert sysmsg['role']=='system' and sysmsg['content'].startswith('你是工作区代码助手')
                host=sysmsg['content']
                assert systems.setdefault(deploy,host)==host
                if mode=='cxf':
                    out=body
                    rendered=apply_template(port,out)
                    assert host in rendered
                else:
                    out,audit=native_request(body,host,host if mode=='both' else '',lambda b:apply_template(port,b))
                    rendered=apply_template(port,out)
                    assert audit['effective_render_sha256']==sha_text(rendered) and SELECT_EXAMPLE in rendered
                if not audits:
                    assert body['messages'][1:]==[dict(role='user',content=prompt)]
                    (folder/'first-prompt.txt').write_text(rendered)
                audits.append(sha_text(rendered))
                return out
            with recorded_requests(port,prepare=prepare) as (relay,records):
                env['CXF_LLM_URL']=f'http://127.0.0.1:{relay}/v1/chat/completions'
                proc=cli(argv+['--trace',str(folder/'trace')],prompt)
            assert proc.returncode in (0,1),proc.stderr
            (folder/'stderr').write_text(proc.stderr)
            (folder/'stdout').write_text(proc.stdout)
            trace=(folder/'trace').read_bytes()
            assert b'=== summary ===' in trace and len(audits)==len(records)
            turns=trace_turns(trace)
            assert all('tools' not in b and 'tool_choice' not in b for b,_,_ in aux)
            allpairs=received(trace)
            answer=proc.stdout.strip()
            expected=expected_files(case,initial)
            actual={p.relative_to(workspace).as_posix():p.read_bytes() for p in workspace.rglob('*') if p.is_file()}
            changed=sorted(k for k in actual.keys()|initial.keys() if actual.get(k)!=
                           (initial[k].encode() if k in initial else None))
            state_ok=actual=={k:v.encode() for k,v in expected.items()}
            dispatched=[dict(tool=n,rc=rc) for _,events in turns for n,rc in events]
            requested=[]
            for _,_,resp in records:
                choices=resp.get('choices',[])
                requested.append([dict(tool=c['function']['name'],args=masked(c['function']['arguments']))
                                  for c in choices[0]['message'].get('tool_calls',[])] if choices else [])
            extra={}
            if case in CASES:
                extra=directory_scores(turns,records,seed)
                behavior=extra['selected_file'] and extra['full_path_read']
            elif case in PROBES:
                behavior=check_probe(case,allpairs,posts,aux) and any(a['tool'].replace('.','_')==case and a['rc']==0 for a in dispatched)
            elif case=='plain':
                behavior=not dispatched and not any(requested)
            else:
                behavior=workflow_done(case,allpairs)
            if case!='http_post':
                state_ok=state_ok and not posts
            if case!='llm_local':
                state_ok=state_ok and not aux
            contains=target in answer
            exact=answer==target and proc.returncode==0
            return dict(kind='agent_task',case=case,fixture=seed+1,profile=deploy,arm=mode,user=prompt,
                        target=target,answer=masked(answer),exit=proc.returncode,model_calls=len(records),
                        http_statuses=[status for _,status,_ in records],errors=[masked(str(r.get('error','')))[:320] for _,status,r in records if status!=200],
                        requested=requested,dispatched=dispatched,receipt_tools=[n for n,_,_ in allpairs],
                        receipts=[dict(tool=n,arg=masked(a),content=masked(b)[:700]) for n,a,b in allpairs],
                        rendered_sha256=audits,schema_sha256=sha_text(json.dumps(definitions,ensure_ascii=False)),
                        changed_files=changed,state_ok=state_ok,behavior=behavior,contains_value=contains,exact_answer=exact,
                        auxiliary_statuses=[s for _,s,_ in aux],peer_posts=posts,passed=behavior and state_ok and exact,**extra)


def run(args):
    assert (platform.system(),platform.machine())==('Darwin','arm64')
    ref=json.loads(REFERENCE.read_text())
    catalog=json.loads((ROOT/'docs/tools-catalog.json').read_text())
    profile=json.loads(args.profiles.read_text())['profiles'][ALIAS]
    model,runtime=Path(profile['gguf']),Path(profile['runtime'])
    assert digest(model)==ref['models'][XLAM]['sha256']
    binaries={k:digest(BINARY if k=='http_agent' else runtime/k) for k in ref['binaries_sha256']}
    assert binaries==ref['binaries_sha256']
    assert {d['function']['name'] for d in catalog['tools']}==set(PROBES)
    assert CASES==ref['prompts'] and list(map(list,FIXTURES))==ref['fixtures']
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    template=out/'extension.jinja'
    template.write_text(replace_example(chat_template(model,runtime).decode(),SELECT_EXAMPLE))
    assert digest(template)==ref['candidate_template_sha256']
    rows=[]
    systems={}
    def one(case,seed,deploy,mode):
        folder=out/f'{case}-{seed+1}-{deploy}-{mode}'
        folder.mkdir()
        row=measure(profile,folder,template,catalog,systems,case,seed,deploy,mode)
        if deploy=='read':
            old=next(r for r in ref['rows'] if (r['case'],r['fixture'],r['arm'])==(case,seed+1,'extension_example'))
            assert row['rendered_sha256'][0]==old['renders'][0]['effective_render_sha256']
        rows.append(row)
        print(len(rows),case,deploy,mode,row['model_calls'],row['behavior'],row['state_ok'],row['exact_answer'],flush=True)
    arms=[('read','e95'),('combined','e95'),('combined','cxf'),('combined','both')]
    for index,(seed,case) in enumerate((seed,case) for seed in range(len(FIXTURES)) for case in CASES):
        for deploy,mode in arms[index:]+arms[:index]:
            one(case,seed,deploy,mode)
    for i,case in enumerate(TASKS):
        deploy={'task_segment':'segments','fs_write_new':'create'}.get(case,'combined')
        for mode in (('both','cxf') if i%2 else ('cxf','both')):
            one(case,0,deploy,mode)
    filenames=['tests/bench_xlam_full_agent.py','tests/test_xlam_full_agent.py','tests/agentctl.c','tests/agent_llm.c',
               'tests/test_xlam_service.py','tests/bench_xlam_service.py','tests/bench_directory_prompt_forms.py',
               'tests/bench_xlam_tool_example.py','tests/test_quantized_agent_tools.py','docs/tools-catalog.json']
    evidence=dict(experiment='E96',measured_on=str(datetime.now(ZoneInfo('Asia/Shanghai')).date()),hardware=ref['hardware'],
                  system='macOS '+platform.mac_ver()[0],models=ref['models'],binaries_sha256=binaries,
                  reference_e95_sha256=digest(REFERENCE),candidate_template_sha256=digest(template),
                  sources_sha256={p:digest(ROOT/p) for p in filenames},profiles={d:catalog['profiles'][d] for d in systems},
                  systems=systems,example=SELECT_EXAMPLE,fixed_test=COMMAND,rows=rows,
                  scope='Mac HTTP agent, 16 directory comparisons and 32 real-model tool, workflow and no-tool tasks. All 13 mounted aliases tested across compatible profiles. Fresh server and synthetic workspace for each task.',
                  limits=['One run per condition. HTTP uses a fixture peer. The helper reuses the local xLAM server in a separate tool-free request. Prompt composition in both is experimental.'])
    (out/'results.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profiles',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    run(parser.parse_args())
