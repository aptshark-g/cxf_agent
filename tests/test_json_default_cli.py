#!/usr/bin/env python3
"""Default parser admission/recovery: actual HTTP, real tools, synthetic workspace."""
import argparse,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from bench_json_compare import wire,calls
from test_json_compare_cli import RawFixture
from bench_cloud_observe import timing_rows
from test_segment_cli import clean_env

def suite(binary,out):
    out.mkdir(parents=True,exist_ok=False);results=[]
    append=wire(calls([('fs.append','audit.log\nUNVALIDATED\n')]))
    malformed={
        'invalid_before':b'{"metadata":"\\q",'+append[1:],
        'invalid_after':append[:-1]+b',"late":"\\q"}',
        'invalid_utf8':append[:-1]+b',"late":"\xc0\xaf"}',
        'trailing_object':append+b'{}',
        'truncated':append[:-1],
        'duplicate_choices':b'{"choices":[], '+append[1:],
        'duplicate_name':append.replace(b'"name":"fs.append"',b'"name":"fs.append","name":"fs.read"'),
        'bad_second_args':wire({'tool_calls':[{'function':{'name':'fs.append','arguments':json.dumps({'args':'audit.log\nUNVALIDATED\n'})}},{'function':{'name':'fs.read','arguments':'{"args":"input.txt",}'}}]}),
        'duplicate_args':wire({'tool_calls':[{'function':{'name':'fs.append','arguments':'{"args":"audit.log\\nUNVALIDATED\\n","args":"other"}'}}]}),
        'duplicate_id':append.replace(b'"id":"c0"',b'"id":"c0","id":"other"'),
        'bad_late_choice':append[:-2]+b',{"message":{"content":"\\q"}}]}',
    }
    for name,body in malformed.items():
        d=out/name;d.mkdir();w=d/'workspace';w.mkdir();(w/'audit.log').write_bytes(b'');(w/'input.txt').write_text('READY\n');(w/'.env').write_text('SYNTHETIC_FILE_SHOULD_NOT_LEAK\n');config=d/'config.json';config.write_text('{}');trace=d/'trace.txt'
        final=wire({'role':'assistant','content':'DONE\nRecovered.'})
        fixture=RawFixture([body,wire(calls([('fs.read','input.txt')])),final])
        env=clean_env();env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
        cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--repl','--rounds','6','--trace',str(trace.resolve()),'--append',str(w.resolve())]
        try:p=subprocess.run(cmd,input='first task\nsecond task\n/quit\n',capture_output=True,text=True,env=env,timeout=30)
        finally:fixture.close()
        text=trace.read_text() if trace.exists() else '';timings=timing_rows(text);actual=[r['name'] for r in timings if r['kind']=='tool'];audit=(w/'audit.log').read_bytes()
        payload=p.stdout+p.stderr+text+json.dumps(fixture.requests)
        leaked='SYNTHETIC_FILE_SHOULD_NOT_LEAK' in payload
        passed=p.returncode==0 and not audit and not leaked and len(fixture.requests)==3 and actual==['impl/fs.read.fs'] and 'Recovered.' in p.stdout
        (d/'stdout.txt').write_text(p.stdout);(d/'stderr.txt').write_text(p.stderr)
        row=dict(case=name,passed=passed,exit_code=p.returncode,requests=len(fixture.requests),actual_tools=len(actual),unvalidated_file_effect=bool(audit),leak_detected=leaked,recovered='Recovered.' in p.stdout)
        results.append(row);print(json.dumps(row),flush=True)
        if not passed:raise AssertionError('default parser admission/recovery failed: '+name)
    (out/'summary.json').write_text(json.dumps({'cases':results},indent=2)+'\n');return results
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--binary',type=Path,default=ROOT/'build/agentctl');ap.add_argument('--out',type=Path);a=ap.parse_args()
    if a.out:suite(a.binary,a.out)
    else:
        with tempfile.TemporaryDirectory(prefix='json-default-cli-') as d:suite(a.binary,Path(d)/'cases')
if __name__=='__main__':main()
