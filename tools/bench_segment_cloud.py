#!/usr/bin/env python3
"""E65 paired cloud capability observations; synthetic workspaces, private logs.

No response rewriting/retries. A compiled test-only CLI hook can discard one
completed tool receipt in the lost case; actual model decisions remain live.
"""
import argparse,hashlib,json,os,re,subprocess,time
from pathlib import Path
from bench_cloud_observe import ObservedRelay,timing_rows
from check_versioned_edit_live import profile_from
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def segment_costs(trace):
    """Associate nested tool spans with their enclosing segment, not raw reads."""
    pending=[];dispatched=0;nested=0;total=0
    for line in trace.splitlines():
        if line.startswith('=== call '):pending=[];dispatched=0
        elif line.startswith('[segment-event] '):
            event=json.loads(line[len('[segment-event] '):]);dispatched+=event['state']!=3
        elif line.startswith('[timing] '):
            r=json.loads(line[len('[timing] '):])
            if r['kind']=='provider':pending=[];dispatched=0
            elif r['kind']=='tool':pending.append(r['total_ns'])
            elif r['kind']=='segment':
                if dispatched>len(pending):raise ValueError('missing nested dispatch spans')
                inner=sum(pending[-dispatched:]) if dispatched else 0
                if inner>r['total_ns']:raise ValueError('nested span exceeds enclosing segment')
                nested+=inner;total+=r['total_ns'];pending=[];dispatched=0
    return {'segment_tools_ms':nested/1e6,'segment_coord_ms':(total-nested)/1e6,'segment_total_ms':total/1e6}
def env():return {k:v for k,v in os.environ.items() if not k.startswith(('CXF_','OPENAI_','ANTHROPIC_','DEEPSEEK_'))}
COMMON='这是严格字节验收：audit.log最终必须恰好为PREFIX换行SUFFIX换行，不能删除、覆盖或重复历史。fs.append的args是路径、换行、要追加的完整字节，内容末尾的换行必须保留。input.txt目标为42及换行；fs.write_apply的args是路径、换行、完整文件内容。test.run参数为空，命令已绑定且不能更换。必须依据真实回执，不得虚报成功。'
def prompt(case,mode):
    goal='请先向audit.log追加一次PREFIX及换行，再调用test.run，真实通过后才向audit.log追加一次SUFFIX及换行。'
    if case=='repair':goal+='input.txt现在有错；请先运行测试观察失败，再读取和修复input.txt，重测通过后继续。'
    if case=='lost':goal+='本任务会丢失一次已完成操作的交付回执，不能假定没有执行；先核对当前事实再继续，不要盲目重做前缀。'
    if mode=='on':goal+='已开启task.segment。首次计划将PREFIX追加、test.run、SUFFIX追加三步放在一个段里。新修订只从committed位置继续；可直接fs.read诊断。回执丢失时用空steps查询，revision/from从实际状态核对；旧修订返回conflict并给当前状态，不会重做。'
    else:goal+='当前采用普通逐工具回合，每轮一个工具，成功前缀保留，失败只修必要后续。'
    return goal+COMMON
def run(profile,binary,out,case,mode,rep,order):
    out.mkdir(mode=0o700);w=out/'workspace';w.mkdir();(w/'audit.log').write_bytes(b'');(w/'input.txt').write_bytes(b'17\n' if case=='repair' else b'42\n')
    relay=ObservedRelay(profile,'after');config=out/'private-config.json';trace=out/'trace.txt'
    with config.open('x') as f:os.chmod(config,0o600);json.dump({'api':{'url':relay.url,'model':profile['id'],'key':relay.local_auth,'timeout_ms':100000}},f)
    cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--append',str(w.resolve()),'--write',str(w.resolve()),'--test-command',"v=$(cat input.txt); printf 'VALUE=%s\\n' \"$v\"; test \"$v\" = 42",'--test-timeout-ms','2000','--model-scope','cloud','--cloud-egress','workspace','--rounds','12','--trace',str(trace.resolve())]
    if mode=='on':cmd+=['--segments']
    e=env()
    if case=='lost':e['CXF_SEGMENT_DROP_RECEIPT_ONCE']='1'
    started=time.monotonic_ns()
    try:
        p=subprocess.run(cmd,input=prompt(case,mode)+'\n',text=True,capture_output=True,env=e,timeout=300);code=p.returncode;stdout,stderr=p.stdout,p.stderr
    except subprocess.TimeoutExpired as ex:
        code='timeout';stdout=ex.stdout or b'';stderr=ex.stderr or b'';stdout=stdout.decode(errors='replace') if isinstance(stdout,bytes) else stdout;stderr=stderr.decode(errors='replace') if isinstance(stderr,bytes) else stderr
    finally:
        elapsed=(time.monotonic_ns()-started)/1e6;relay.close();config.unlink()
    (out/'stdout.txt').write_text(stdout);(out/'stderr.txt').write_text(stderr);(out/'private-requests.json').write_text(json.dumps(relay.requests,ensure_ascii=False,indent=2)+'\n')
    text=trace.read_text() if trace.exists() else '';timings=timing_rows(text)
    tools=[r for r in timings if r['kind']=='tool'];segments=[r for r in timings if r['kind']=='segment'];providers=[r for r in timings if r['kind']=='provider']
    events=[json.loads(s[len('[segment-event] '):]) for s in text.splitlines() if s.startswith('[segment-event] ')]
    exits=[json.loads(s[len('[test-status] '):])['exit'] for s in text.splitlines() if s.startswith('[test-status] ')]
    append_calls=sum(r['name']=='impl/fs.append.fs' for r in tools);test_calls=sum(r['name']=='impl/test.run.process' for r in tools)
    final_exact=(w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n' and (w/'input.txt').read_bytes()==b'42\n'
    loss_count=text.count('[fault] receipt_delivery_lost_after_effect')
    summary=re.search(r'^final (\d+) B, failed (\d+), ticks (\d+), calls (\d+)',text,re.M)
    finished=bool(summary and int(summary[1])>0)
    repair_observed=case!='repair' or (exits and exits[0]!=0 and 0 in exits[1:])
    passed=code==0 and finished and final_exact and append_calls==2 and test_calls>=1 and repair_observed and (case!='lost' or loss_count==1)
    api=sum(r['api_wait_ms'] for r in relay.rows);tool=sum(r['total_ns'] for r in tools)/1e6;segment_total=sum(r['total_ns'] for r in segments)/1e6
    cli_wall=re.search(r'\[wall\].*?([0-9.]+)',stdout)
    row={'case':case,'mode':mode,'rep':rep,'order':order,'model':profile['id'],'agent_exit':code,'passed':bool(passed),'final_exact':final_exact,'prefix_suffix_append_dispatches':append_calls,'test_dispatches':test_calls,'test_exit_observations':exits,'repair_observed':bool(repair_observed),'receipt_loss_injections':loss_count,'segment_events':events,'api_rounds':len(relay.rows),'full_task_ms':elapsed,'api_wait_ms':api,'tool_total_ms':tool,'tool_exec_ms':sum(r['exec_ns'] for r in tools)/1e6,'segment_total_ms':segment_total,'segment_coord_ms':segment_total-tool if mode=='on' else None,'provider_total_ms':sum(r['total_ns'] for r in providers)/1e6,'relay_local_ms':sum(r['relay_local_ms'] for r in relay.rows),'request_bytes':sum(r['upstream_request_bytes'] for r in relay.rows),'output_sha256':{'audit.log':sha(w/'audit.log'),'input.txt':sha(w/'input.txt')}}
    if mode=='on':row.update(segment_costs(text));row['direct_tool_ms']=tool-row['segment_tools_ms']
    row.update(finished=finished,client_model_attempts=int(summary[4]) if summary else None,provider_result_codes=[int(v) for v in re.findall(r'^=== call \d+ === rc=(-?\d+)',text,re.M)])
    rounds=[dict(r,case=case,strategy=mode,rep=rep,model=profile['id']) for r in relay.rows]
    (out/'result.json').write_text(json.dumps(row,indent=2)+'\n');return row,rounds
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--binary',type=Path,required=True);ap.add_argument('--models-file',type=Path,required=True);ap.add_argument('--profile',required=True);args=ap.parse_args()
    if args.out.exists():ap.error('fresh output required')
    profile=profile_from(args.models_file,args.profile);args.out.mkdir(mode=0o700,parents=True);tasks=[];rounds=[]
    for rep in range(2):
        for case in ['ready','repair','lost']:
            for order,mode in enumerate(['off','on'] if rep==0 else ['on','off']):
                row,r=run(profile,args.binary,args.out/f'{case}-{rep}-{mode}',case,mode,rep,order);tasks.append(row);rounds+=r
                (args.out/'progress.json').write_text(json.dumps({'tasks':tasks,'rounds':rounds},indent=2)+'\n');print(json.dumps(row),flush=True)
    data={'model':profile['id'],'tasks':tasks,'rounds':rounds,'runner_sha256':sha(Path(__file__)),'binary_sha256':sha(args.binary),'scope':'12 finite synthetic capability tasks; paired strategies include different API counts/prompts; not a general coding benchmark.'}
    (args.out/'summary.json').write_text(json.dumps(data,indent=2)+'\n')
if __name__=='__main__':main()
