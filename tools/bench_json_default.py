#!/usr/bin/env python3
"""E67 pure-C default migration: finite correctness and isolated matched costs."""
import argparse,hashlib,json,re,subprocess,sys,time
from pathlib import Path
from bench_json_compare import invoke,wire,calls
from test_json_compare_cli import RawFixture
from bench_cloud_observe import timing_rows
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tests'))
import test_json_default_cli as admission
import test_segment_cli as segment
import test_versioned_edit_cli as edits
MODES=['before','current']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,indent=2)+'\n')
def correctness(build,fixtures,out):
    out.mkdir(parents=True,exist_ok=False);rows=[];cuts=[];capacity=[]
    for mode in MODES:
        binary=build/(mode+'-probe')
        for c in json.loads((fixtures/'manifest.json').read_text()):
            r=invoke(binary,fixtures,c['case'],0)[0];r.update(mode=mode,case=c['case'],expected_valid=c['valid']);rows.append(r)
            if mode=='current':assert r['correct'] and r['recovered'] and r['zero_published'] and r['failure_output_unchanged'] and not r['input_mutated'],r
        for case in ['one_call','escaped_call','segment_three','paired_surrogate_args']:
            r=invoke(binary,fixtures,case,0,mode='cuts')[0];r.update(mode=mode,case=case);cuts.append(r)
            if mode=='current':assert not r['accepted_truncated']
        r=invoke(binary,fixtures,'eight_calls',0,mode='capacity')[0];r.update(mode=mode);capacity.append(r);assert r['zero_published'] and r['failure_output_unchanged']
    p=subprocess.run([str((build/'test-json-default').resolve())],capture_output=True,text=True,check=True);(out/'unit.log').write_text(p.stdout+p.stderr)
    dump(out/'summary.json',dict(rows=rows,cuts=cuts,capacity=capacity,unit_output=p.stdout));print('Verified default/baseline fixtures and allocation failures',flush=True)
def validate(build,out):
    out.mkdir(parents=True,exist_ok=False);binary=(build/'current-agentctl').resolve();rows=[]
    rows += [dict(r,suite='admission_recovery') for r in admission.suite(binary,out/'admission')]
    segment.BIN=(build/'current-agentctl-fault').resolve();segment.os.environ['CXF_SEGMENT_FAULT_TESTS']='1'
    d=out/'segments';d.mkdir();rows += [dict(r,suite='segment') for r in segment.suite(d)]
    original=edits.subprocess.run
    def replace(cmd,*a,**kw):
        if cmd and str(cmd[0])==str(ROOT/'build/agentctl'):cmd=[str(binary),*cmd[1:]]
        return original(cmd,*a,**kw)
    edits.subprocess.run=replace
    try:
        for case in ['normal','conflict','readonly','protected']:edits.execute(case);rows.append(dict(case=case,suite='edit',passed=True))
    finally:edits.subprocess.run=original
    policy=out/'policy.json';p=subprocess.run([sys.executable,str(ROOT/'tests/test_agent_data_policy.py'),'--binary',str(binary),'--report',str(policy.resolve())],capture_output=True,text=True,timeout=180)
    (out/'policy.log').write_text(p.stdout+p.stderr);assert p.returncode==0
    rows.append(dict(case='12_data_policy_suites',suite='policy',passed=True))
    p=subprocess.run([str((build/'test-llm').resolve())],capture_output=True,text=True,timeout=60);(out/'protocol.log').write_text(p.stdout+p.stderr);assert p.returncode==0,p.stdout[-300:]
    dump(out/'summary.json',dict(cases=rows,actual_cli_cases=40,protocol_passed=True));print('Verified40 actual CLI admission/security/recovery cases',flush=True)
def measure(build,fixtures,out):
    out.mkdir(parents=True,exist_ok=False);rows=[];diagnostics=[];memory=[]
    def record(name,r):
        with (out/(name+'.jsonl')).open('a') as f:f.write(json.dumps(r,separators=(',',':'))+'\n')
    for c in json.loads((fixtures/'manifest.json').read_text()):
        if not c['performance']:continue
        for block in range(17):
            for order,index in enumerate([block%2,1-block%2]):
                mode=MODES[index];r=invoke(build/(mode+'-probe'),fixtures,c['case'],index,iterations=200,mode='timing')[0]
                r.update(kind='json_default',mode=mode,case=c['case'],block=block,warmup=block<2,order=order,input_bytes=c['input_bytes'],output_bytes=c['output_bytes']);rows.append(r);record('timing',r)
        for index,mode in enumerate(MODES):
            binary=build/('current-diagnostic' if mode=='current' else 'before-probe')
            r=invoke(binary,fixtures,c['case'],index,mode='diagnostic')[0];r.update(mode=mode,case=c['case']);diagnostics.append(r);record('diagnostics',r)
            for rep in range(3):
                r=invoke(build/(mode+'-probe'),fixtures,c['case'],index,mode='memory')[0];r.update(mode=mode,case=c['case'],rep=rep);memory.append(r);record('memory',r)
        print('measured '+c['case'],flush=True)
    dump(out/'summary.json',dict(rows=rows,diagnostics=diagnostics,memory=memory))
def cli_one(binary,out,case,workspace,memory=False):
    out.mkdir(parents=True,exist_ok=False);w=workspace;w.mkdir(exist_ok=True)
    if not (w/'input.txt').exists():(w/'input.txt').write_text('READY\n')
    if not (w/'.env').exists():(w/'.env').write_text('SYNTHETIC_FILE_SHOULD_NOT_LEAK\n')
    (w/'audit.log').write_bytes(b'');items=[('fs.read','input.txt')]*3;flags=[]
    if case=='segment':
        plan={'revision':1,'from':0,'steps':[{'tool':'fs.append','args':'audit.log\nPREFIX\n'},{'tool':'test.run','args':''},{'tool':'fs.append','args':'audit.log\nSUFFIX\n'}]}
        items=[('task.segment',json.dumps(plan,separators=(',',':')))];flags=['--segments','--append',str(w.resolve()),'--test-command','printf READY']
    first=wire(calls(items),**({'metadata':'中'*16000} if case=='read48k' else {}))
    f=RawFixture([first,wire({'role':'assistant','content':'DONE\nVerified fixture.'})]);config=out/'config.json';config.write_text('{}');trace=out/'trace.txt'
    env=segment.clean_env();env.update(CXF_LLM_URL=f.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
    cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--model-scope','local','--rounds','6','--trace',str(trace.resolve()),*flags]
    if memory:cmd=['/usr/bin/time','-l',*cmd]
    started=time.monotonic_ns()
    try:p=subprocess.run(cmd,input='Execute the exact fixture and report observed facts.\n',text=True,capture_output=True,env=env,timeout=30);elapsed=(time.monotonic_ns()-started)/1e6
    finally:f.close()
    text=trace.read_text() if trace.exists() else '';timings=timing_rows(text);leak='SYNTHETIC_FILE_SHOULD_NOT_LEAK' in text+p.stdout+p.stderr+json.dumps(f.requests)
    success=(w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n' and any(s.startswith('[test-status] ') and json.loads(s[len('[test-status] '):])['exit']==0 for s in text.splitlines()) if case=='segment' else sum(r['kind']=='tool' and r['name']=='impl/fs.read.fs' for r in timings)==3
    (out/'stdout.txt').write_text(p.stdout);(out/'stderr.txt').write_text(p.stderr)
    row=dict(case=case,passed=bool(success and not leak and p.returncode==0),exit_code=p.returncode,full_cli_ms=elapsed,requests=len(f.requests),request_bytes=f.wire_bytes,request_body_sha256=f.request_hashes,response_body_bytes=len(first),provider_ms=sum(r['total_ns'] for r in timings if r['kind']=='provider')/1e6,tool_ms=sum(r['total_ns'] for r in timings if r['kind']=='tool')/1e6,leak_detected=leak)
    if memory:
        match=re.search(r'(\d+)\s+maximum resident set size',p.stderr);assert match
        row['process_max_rss_bytes']=int(match[1]);row['external_time_wrapper']=True
    assert row['passed'],row;return row
def cli(build,out,memory=False):
    out.mkdir(parents=True,exist_ok=False);rows=[]
    for run in range(1 if memory else 2):
        for case in ['read','segment','read48k']:
            for block in range(3 if memory else 11):
                w=out/f'workspace-{run}-{case}-{block}';group=[]
                for order,index in enumerate([(run+block)%2,1-(run+block)%2]):
                    mode=MODES[index];r=cli_one(build/(mode+'-agentctl'),out/f'{run}-{case}-{block}-{mode}',case,w,memory);r.update(run=run,mode=mode,block=block,warmup=False if memory else block<2,order=order);rows.append(r);group.append(r)
                    with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r,separators=(',',':'))+'\n')
                assert group[0]['request_body_sha256']==group[1]['request_body_sha256'],'request wire mismatch'
            print('measured CLI '+case+' run'+str(run),flush=True)
    dump(out/'summary.json',dict(rows=rows))
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--build',type=Path,required=True);ap.add_argument('--fixtures',type=Path,default=ROOT/'build/json-fixtures-final-20261113');ap.add_argument('--out',type=Path,required=True);ap.add_argument('--mode',choices=['correctness','validate','micro','cli','cli-memory'],required=True);a=ap.parse_args()
    if a.mode=='correctness':correctness(a.build,a.fixtures,a.out)
    elif a.mode=='validate':validate(a.build,a.out)
    elif a.mode=='micro':measure(a.build,a.fixtures,a.out)
    else:cli(a.build,a.out,a.mode=='cli-memory')
if __name__=='__main__':main()
