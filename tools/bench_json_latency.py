#!/usr/bin/env python3
"""E68 matched attribution controls; synthetic inputs and existing safety policy."""
import argparse,hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
from bench_json_compare import wire,calls
from test_json_compare_cli import RawFixture
from bench_cloud_observe import timing_rows
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tests'))
from test_segment_cli import clean_env
ARMS=['plain','heap_poll','pool_poll','heap_event','pool_event']
def clock():return time.clock_gettime_ns(time.CLOCK_MONOTONIC)
def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def env_for(arm):
    env=clean_env()
    if arm.startswith('pool'):env['CXF_JP_POOL']='1'
    if arm.endswith('event'):env['CXF_JP_EVENT']='1'
    if arm.endswith('quiet'):env['CXF_JP_QUIET']='1'
    return env
def probe(build,fixtures,case,arm,mode='verify',iterations=1,extra=None):
    binary=build/'probe-profile' if arm!='plain' else ROOT/'build/yyjson-default-normal-final-20261113/current-probe'
    cmd=[str(binary.resolve()),str(fixtures/(case+'.json')),str(fixtures/(case+'.act')),'0','0','0',str(iterations),'1',mode]
    if mode=='verify':cmd.extend([str(fixtures/'one_call.json'),str(fixtures/'one_call.act')])
    env=env_for(arm)
    if extra:env.update(extra)
    p=subprocess.run(cmd,capture_output=True,text=True,env=env,timeout=30)
    if p.returncode:raise RuntimeError(f'probe failed:{case}/{arm}/{mode}/exit{p.returncode}')
    return json.loads(p.stdout)
def qualify(build,fixtures,out):
    out.mkdir(parents=True,exist_ok=False);rows=[];cuts=[]
    for arm in ['heap_poll','pool_poll']:
        for c in json.loads((fixtures/'manifest.json').read_text()):
            r=probe(build,fixtures,c['case'],arm);r.update(case=c['case'],arm=arm);rows.append(r)
            assert r['correct'] and r['failure_output_unchanged'] and r['zero_published'] and r['recovered'] and not r['input_mutated'],r
        for case in ['one_call','escaped_call','segment_three','paired_surrogate_args']:
            r=probe(build,fixtures,case,arm,'cuts');r.update(case=case,arm=arm);cuts.append(r);assert not r['accepted_truncated']
    write(out/'summary.json',dict(rows=rows,cuts=cuts));print('Qualified100 diagnostic fixture outcomes and8 cut groups',flush=True)
def micro(build,fixtures,out,quiet=False):
    out.mkdir(parents=True,exist_ok=False);rows=[];diagnostic=[]
    for c in json.loads((fixtures/'manifest.json').read_text()):
        if not c['performance']:continue
        for block in range(11):
            arms=['plain','heap_quiet','pool_quiet'] if quiet else ['plain','heap_poll','pool_poll'];arms=arms[block%3:]+arms[:block%3]
            for order,arm in enumerate(arms):
                r=probe(build,fixtures,c['case'],arm,'timing',200);r.update(kind='json_latency_replay',case=c['case'],arm=arm,block=block,warmup=block<2,order=order);rows.append(r)
                with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r,separators=(',',':'))+'\n')
        for arm in ['heap_poll','pool_poll']:
            path=out/(c['case']+'-'+arm+'.profile');probe(build,fixtures,c['case'],arm,'diagnostic',extra={'CXF_JP_TRACE':str(path.resolve())})
            profiles=[json.loads(line[len('[latency-json] '):]) for line in path.read_text().splitlines() if line.startswith('[latency-json] ')]
            assert len(profiles)==1 and profiles[0]['live_bytes']==0 and not profiles[0]['incomplete']
            diagnostic.append(dict(profiles[0],case=c['case'],arm=arm))
        print('replayed '+c['case'],flush=True)
    write(out/'summary.json',dict(rows=rows,diagnostics=diagnostic))
def oracle(data,mode):
    if mode=='hash':
        value=1469598103934665603
        for byte in data:value=((value^byte)*1099511628211)&((1<<64)-1)
        return value
    return data.count(b'\n')*128
def one(build,out,case,arm,workspace,binary=None,diagnostic=True):
    out.mkdir(parents=True,exist_ok=False);w=workspace;w.mkdir(exist_ok=True)
    data=b'READY\n' if case in ['builtin','tiny'] else ''.join(f'record {i:04d}: {i*17+23}\n' for i in range(511)).encode()
    if not (w/'input.txt').exists():(w/'input.txt').write_bytes(data)
    assert (w/'input.txt').read_bytes()==data
    if not (w/'.env').exists():(w/'.env').write_text('SYNTHETIC_FILE_SHOULD_NOT_LEAK\n')
    if case!='builtin' and not (w/'payload').exists():shutil.copy2(build/'payload',w/'payload')
    (w/'audit.log').write_bytes(b'')
    command='printf READY' if case=='builtin' else './payload '+case
    plan={'revision':1,'from':0,'steps':[{'tool':'fs.append','args':'audit.log\nPREFIX\n'},{'tool':'test.run','args':''},{'tool':'fs.append','args':'audit.log\nSUFFIX\n'}]}
    first=wire(calls([('task.segment',json.dumps(plan,separators=(',',':')))]));fixture=RawFixture([first,wire({'role':'assistant','content':'DONE\nVerified fixture.'})]);config=out/'config.json';config.write_text('{}');trace=out/'trace.txt'
    env=env_for(arm);env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
    if binary is None:binary=build/'agentctl-profile' if arm!='plain' else ROOT/'build/yyjson-default-normal-final-20261113/current-agentctl'
    cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--model-scope','local','--rounds','6','--trace',str(trace.resolve()),'--segments','--append',str(w.resolve()),'--test-command',command]
    started=clock()
    try:
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env);spawned=clock();stdout,stderr=p.communicate('Execute the exact fixture and report observed facts.\n',timeout=30);ended=clock()
    finally:fixture.close()
    (out/'stdout.txt').write_text(stdout);(out/'stderr.txt').write_text(stderr)
    text=trace.read_text() if trace.exists() else '';timings=timing_rows(text);profiles={}
    for label in ['life','task','json','tool']:
        prefix='[latency-'+label+'] ';profiles[label]=[json.loads(line[len(prefix):]) for line in text.splitlines() if line.startswith(prefix)]
    statuses=[json.loads(line[len('[test-status] '):]) for line in text.splitlines() if line.startswith('[test-status] ')]
    expected='READY' if case in ['builtin','tiny'] else 'RESULT='+str(oracle(data,case))
    leak='SYNTHETIC_FILE_SHOULD_NOT_LEAK' in text+stdout+stderr+json.dumps(fixture.requests)
    passed=p.returncode==0 and len(fixture.requests)==2 and (w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n' and statuses and statuses[0]['exit']==0 and not statuses[0]['timeout'] and expected in text and not leak and (w/'input.txt').read_bytes()==data
    row=dict(kind='json_latency_cli',case=case,arm=arm,passed=bool(passed),exit_code=p.returncode,full_cli_ms=(ended-started)/1e6,popen_call_ms=(spawned-started)/1e6,provider_ms=sum(r['total_ns'] for r in timings if r['kind']=='provider')/1e6,tool_ms=sum(r['total_ns'] for r in timings if r['kind']=='tool')/1e6,test_ms=sum(r['total_ns'] for r in timings if r['kind']=='tool' and r['name']=='impl/test.run.process')/1e6,request_bytes=fixture.wire_bytes,request_body_sha256=fixture.request_hashes,leak_detected=leak,profiles=profiles)
    if profiles['life']:
        life=profiles['life'][0];begin=profiles['task'][0]['at_ns'];end=profiles['task'][-1]['at_ns'];row.update(before_main_ms=(life['main_ns']-started)/1e6,startup_ms=(begin-life['main_ns'])/1e6,task_scope_ms=(end-begin)/1e6,exit_capture_ms=(ended-end)/1e6)
        assert all(row[k]>=0 for k in ['before_main_ms','startup_ms','task_scope_ms','exit_capture_ms'])
        assert abs(sum(row[k] for k in ['before_main_ms','startup_ms','task_scope_ms','exit_capture_ms'])-row['full_cli_ms'])<1e-6
    if arm!='plain' and diagnostic:
        assert len(profiles['json'])==2 and len(profiles['tool'])==1
        assert all(not r['live_bytes'] and not r['incomplete'] for r in profiles['json'])
        if case!='builtin':assert profiles['tool'][0]['witness'] and profiles['tool'][0]['child_result']==(0 if case=='tiny' else oracle(data,case))
    assert passed,{'case':case,'arm':arm,'exit':p.returncode,'status':statuses,'expected_seen':expected in text};return row
def diagnose(build,out,smoke=False,reuse=False,only=None):
    out.mkdir(parents=True,exist_ok=False);rows=[]
    for case in ([only] if only else ['builtin','tiny']):
        for block in range(1 if smoke else 9):
            group=[];arms=ARMS[block%5:]+ARMS[:block%5];w=out/(f'workspace-{case}' if reuse else f'workspace-{case}-{block}')
            for order,arm in enumerate(arms):
                row=one(build,out/f'{case}-{block}-{arm}',case,arm,w);row.update(block=block,warmup=False if smoke else block<2,order=order);rows.append(row);group.append(row)
                with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(row,separators=(',',':'))+'\n')
            assert all(r['request_body_sha256']==group[0]['request_body_sha256'] for r in group),'request wire mismatch'
        print('diagnosed '+case,flush=True)
    write(out/'summary.json',dict(rows=rows))
def fresh(build,out,before,after,smoke=False):
    out.mkdir(parents=True,exist_ok=False);rows=[]
    for run in range(1 if smoke else 2):
        for case in ['hash','scan']:
            for block in range(1 if smoke else 11):
                group=[];w=out/f'workspace-{run}-{case}'
                for order,index in enumerate([(run+block)%2,1-(run+block)%2]):
                    arm=['poll','event'][index];binary=[before,after][index];r=one(build,out/f'{run}-{case}-{block}-{arm}',case,arm,w,binary,False);r.update(run=run,block=block,warmup=False if smoke else block<2,order=order);rows.append(r);group.append(r)
                    with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r,separators=(',',':'))+'\n')
                assert group[0]['request_body_sha256']==group[1]['request_body_sha256']
            print('validated fresh '+case+' run'+str(run),flush=True)
    write(out/'summary.json',dict(rows=rows))
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--build',type=Path,required=True);ap.add_argument('--fixtures',type=Path,default=ROOT/'build/json-fixtures-final-20261113');ap.add_argument('--out',type=Path,required=True);ap.add_argument('--mode',choices=['qualify','micro','diagnose','fresh'],required=True);ap.add_argument('--quiet',action='store_true');ap.add_argument('--smoke',action='store_true');ap.add_argument('--reuse',action='store_true');ap.add_argument('--case',choices=['builtin','tiny']);ap.add_argument('--before',type=Path);ap.add_argument('--after',type=Path);a=ap.parse_args()
    if a.mode=='qualify':qualify(a.build,a.fixtures,a.out)
    elif a.mode=='micro':micro(a.build,a.fixtures,a.out,a.quiet)
    elif a.mode=='diagnose':diagnose(a.build,a.out,a.smoke,a.reuse,a.case)
    else:
        if not a.before or not a.after:ap.error('--before/--after required')
        fresh(a.build,a.out,a.before,a.after,a.smoke)
if __name__=='__main__':main()
