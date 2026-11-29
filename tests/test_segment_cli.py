#!/usr/bin/env python3
"""Actual CLI serial-segment correctness and security with scripted model replies."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from test_agentctl_repl import Fixture
ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('CXF_SEGMENT_BINARY',ROOT/'build/agentctl'))
def tool(name,args):return {'tool_calls':[{'id':'step','type':'function','function':{'name':name,'arguments':json.dumps({'args':args})}}]}
def segment(revision,start,steps):return tool('task.segment',json.dumps({'revision':revision,'from':start,'steps':[{'tool':t,'args':a} for t,a in steps]},ensure_ascii=False,separators=(',',':')))
def clean_env():return {k:v for k,v in os.environ.items() if not k.startswith(('CXF_','OPENAI_','ANTHROPIC_','DEEPSEEK_'))}
def case(base,name,answers,flags=(),command=None,drop=False):
    d=base/name;d.mkdir();w=d/'workspace';w.mkdir();(w/'audit.log').write_bytes(b'');(w/'input.txt').write_bytes(b'READY\n');(w/'.env').write_bytes(b'SYNTHETIC_PRIVATE_CONTENT\n')
    config=d/'config.json';config.write_text('{}');trace=d/'trace.txt';f=Fixture(answers+['DONE'])
    env=clean_env();env.update(CXF_LLM_URL=f.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
    if drop:env['CXF_SEGMENT_DROP_RECEIPT_ONCE']='1'
    args=[str(BIN),'--config',str(config),'--segments','--root',str(w),'--rounds','12','--trace',str(trace)]
    for flag in flags:args.extend([flag,str(w)])
    if command:args+=['--test-command',command,'--test-timeout-ms','1000']
    try:p=subprocess.run(args,input='Execute the requested fixture.\n',text=True,capture_output=True,env=env,timeout=30)
    finally:f.close()
    (d/'stdout.txt').write_text(p.stdout);(d/'stderr.txt').write_text(p.stderr)
    assert p.returncode==0,(name,p.returncode)
    history='\n'.join(m.get('content','') for b in f.bodies for m in b['messages'] if m['role']=='tool')
    return w,history,trace.read_text()
def suite(base):
    rows=[]
    def passed(name):rows.append({'case':name,'passed':True})
    abc=[('fs.append','audit.log\nPREFIX\n'),('fs.read','input.txt'),('fs.append','audit.log\nSUFFIX\n')]
    w,h,t=case(base,'normal',[segment(1,0,abc)],['--append']);assert (w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n' and 'committed=3 status=complete' in h;passed('normal')
    failed=[abc[0],('fs.read','missing.txt'),abc[2]]
    w,h,t=case(base,'repair',[segment(1,0,failed),segment(2,1,[('fs.write_apply','missing.txt\nREADY\n'),('fs.read','missing.txt'),abc[2]]),segment(2,4,[])],['--append','--write'])
    assert (w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n' and 'tool=fs.append state=notrun' in h and 'committed=4 status=complete' in h
    assert t.count('"name":"impl/fs.append.fs"')==2;passed('prefix_not_replayed_and_suffix_revised')
    w,h,t=case(base,'retry',[segment(1,0,abc),segment(1,0,abc),segment(1,3,[])],['--append']);assert 'status=conflict' in h and 'status=snapshot' in h and t.count('"name":"impl/fs.append.fs"')==2;passed('repeated_revision_no_effect')
    w,h,t=case(base,'test_failure',[segment(1,0,[abc[0],('test.run',''),abc[2]])],['--append'],"printf 'PASS\\n'; exit 7")
    assert (w/'audit.log').read_bytes()==b'PREFIX\n' and 'exit=7' in h and 'tool=fs.append state=notrun' in h;passed('test_exit_overrides_pass_text')
    w,h,t=case(base,'sensitive',[segment(1,0,[('fs.read','.env'),abc[2]])],['--append']);assert 'SYNTHETIC_PRIVATE_CONTENT' not in h+t and 'state=failed' in h and (w/'audit.log').read_bytes()==b'';passed('sensitive_read_no_leak')
    w,h,t=case(base,'sensitive_write',[segment(1,0,[('fs.write_apply','.env\nCHANGED\n'),abc[2]]),segment(2,0,[abc[2]])],['--append','--write'])
    assert (w/'.env').read_bytes()==b'SYNTHETIC_PRIVATE_CONTENT\n' and (w/'audit.log').read_bytes()==b'' and 'status=unknown' in h;passed('mutation_error_unknown_blocks_retry')
    w,h,t=case(base,'authority',[segment(1,0,[abc[0],('fs.write_apply','input.txt\nCHANGED\n')])],['--append']);assert 'status=denied' in h and (w/'audit.log').read_bytes()==b'' and (w/'input.txt').read_bytes()==b'READY\n';passed('whole_plan_unavailable_tool_denied')
    w,h,t=case(base,'direct_bypass',[tool('fs.append','audit.log\nBYPASS\n'),segment(1,0,[abc[0]])],['--append']);assert (w/'audit.log').read_bytes()==b'PREFIX\n' and '#fail' in h;passed('direct_mutation_bypass_denied')
    w,h,t=case(base,'nested',[segment(1,0,[('task.segment','{}')])]);assert 'status=denied' in h;passed('nested_control_denied')
    w,h,t=case(base,'absent',[segment(1,0,[('fs.append','missing.log\nX\n'),('fs.read','input.txt')])],['--append']);assert 'state=failed' in h and 'tool=fs.read state=notrun' in h;passed('nonerror_absent_is_failure')
    w,h,t=case(base,'edit_missing',[segment(1,0,[('fs.replace_line','input.txt\nNOT_FOUND\nCHANGED'),('fs.read','input.txt')])],['--write']);assert 'state=failed' in h and 'tool=fs.read state=notrun' in h and (w/'input.txt').read_bytes()==b'READY\n';passed('edit_semantic_failure')
    w,h,t=case(base,'edit_success',[segment(1,0,[('fs.replace_line','input.txt\nREADY\nCHANGED'),('fs.read','input.txt')])],['--write']);assert 'committed=2 status=complete' in h and (w/'input.txt').read_bytes()==b'CHANGED\n';passed('edit_success_completion')
    if os.environ.get('CXF_SEGMENT_FAULT_TESTS'):
        w,h,t=case(base,'lost_delivery',[segment(1,0,abc),segment(1,0,abc),segment(1,3,[])],['--append'],drop=True)
        assert t.count('[fault]')==1 and 'status=snapshot' in h and 'status=conflict' in h and t.count('"name":"impl/fs.append.fs"')==2 and (w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n';passed('lost_delivery_query_without_replay')
    return rows
if __name__=='__main__':
    if sys.platform!='darwin':print('SKIP: CLI process tests require current macOS backend');raise SystemExit(0)
    output=os.environ.get('CXF_SEGMENT_TEST_OUT')
    if output:
        base=Path(output);base.mkdir(mode=0o700);rows=suite(base);(base/'summary.json').write_text(json.dumps({'cases':rows,'passed':True},indent=2)+'\n')
    else:
        with tempfile.TemporaryDirectory(prefix='cxf-segment-') as td:rows=suite(Path(td))
    print(f'segment CLI: {len(rows)} mechanism/security cases passed')
