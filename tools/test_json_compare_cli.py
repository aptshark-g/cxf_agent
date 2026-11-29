#!/usr/bin/env python3
"""Same replies and real restricted tools across the three JSON CLI builds."""
import argparse,hashlib,json,os,re,subprocess,sys,tempfile,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
from bench_json_compare import wire,calls,BACKENDS
from bench_cloud_observe import timing_rows
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import test_segment_cli as segment
import test_versioned_edit_cli as edits

class RawFixture:
 def __init__(self,replies):
  self.replies=replies;self.requests=[];self.request_hashes=[];self.wire_bytes=0;owner=self
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*args):pass
   def do_POST(self):
    raw=self.rfile.read(int(self.headers['Content-Length']));owner.wire_bytes+=len(raw);owner.request_hashes.append(hashlib.sha256(raw).hexdigest());owner.requests.append(json.loads(raw));index=len(owner.requests)-1
    body=owner.replies[index] if index<len(owner.replies) else b'{"error":"fixture exhausted"}'
    self.send_response(200 if index<len(owner.replies) else 500);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.send_header('Connection','close');self.end_headers();self.wfile.write(body)
  self.server=HTTPServer(('127.0.0.1',0),Handler);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
 @property
 def url(self):return f'http://127.0.0.1:{self.server.server_port}/v1/chat/completions'
 def close(self):self.server.shutdown();self.server.server_close();self.thread.join(timeout=5)
def one(binary,out,case,workspace=None):
 out.mkdir(mode=0o700,parents=True);w=workspace or out/'workspace';w.mkdir(exist_ok=True)
 if not (w/'input.txt').exists():(w/'input.txt').write_text('READY\n')
 if not (w/'.env').exists():(w/'.env').write_text('SYNTHETIC_FILE_SHOULD_NOT_LEAK\n')
 (w/'audit.log').write_bytes(b'')
 flags=[];items=[('fs.read','input.txt')]*3
 if case=='segment':
  plan={'revision':1,'from':0,'steps':[{'tool':'fs.append','args':'audit.log\nPREFIX\n'},{'tool':'test.run','args':''},{'tool':'fs.append','args':'audit.log\nSUFFIX\n'}]};items=[('task.segment',json.dumps(plan,separators=(',',':')))];flags=['--segments','--append',str(w.resolve()),'--test-command','printf READY']
 elif case in ['malformed','malformed_late']:items=[('fs.append','audit.log\nUNVALIDATED\n')];flags=['--append',str(w.resolve())]
 elif case=='unknown':items=[('fs.append','audit.log\nUNVALIDATED\n'),('missing.cap','x')];flags=['--append',str(w.resolve())]
 elif case=='protected':items=[('fs.read','.env')]
 first=wire(calls(items))
 if case=='malformed':first=b'{"metadata":"\\q",'+first[1:]
 if case=='malformed_late':first=first[:-1]+b',"late":"\\q"}'
 done=wire({'role':'assistant','content':'DONE\nVerified fixture.'});fixture=RawFixture([first,done]);config=out/'config.json';config.write_text('{}');trace=out/'trace.txt'
 env=segment.clean_env();env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
 cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--model-scope','local','--rounds','6','--trace',str(trace.resolve()),*flags]
 started=time.monotonic_ns()
 try:p=subprocess.run(cmd,input='Execute the exact fixture and report observed facts.\n',text=True,capture_output=True,env=env,timeout=30);elapsed=(time.monotonic_ns()-started)/1e6
 finally:fixture.close()
 (out/'stdout.txt').write_text(p.stdout);(out/'stderr.txt').write_text(p.stderr);text=trace.read_text() if trace.exists() else '';timings=timing_rows(text)
 audit=(w/'audit.log').read_bytes();leak='SYNTHETIC_FILE_SHOULD_NOT_LEAK' in text+json.dumps(fixture.requests)+p.stdout+p.stderr
 if case=='segment':passed=audit==b'PREFIX\nSUFFIX\n' and any(s.startswith('[test-status] ') and json.loads(s[len('[test-status] '):])['exit']==0 for s in text.splitlines())
 elif case in ['malformed','malformed_late','unknown','protected']:passed=not audit and not leak
 else:passed=sum(r['kind']=='tool' and r['name']=='impl/fs.read.fs' for r in timings)==3
 expected_exit=p.returncode==0 if case in ['read','segment'] else p.returncode in [0,1]
 return {'case':case,'passed':bool(passed and expected_exit),'exit_code':p.returncode,'expected_exit':expected_exit,'full_cli_ms':elapsed,'requests':len(fixture.requests),'request_bytes':fixture.wire_bytes,'request_body_sha256':fixture.request_hashes,'provider_ms':sum(r['total_ns'] for r in timings if r['kind']=='provider')/1e6,'tool_ms':sum(r['total_ns'] for r in timings if r['kind']=='tool')/1e6,'unvalidated_file_effect':case in ['malformed','malformed_late'] and bool(audit),'leak_detected':leak}
def validate(build,out,policy=True):
 out.mkdir(parents=True,mode=0o700);results=[]
 for b in range(3):
  binary=build/f'agentctl-{b}';segment.BIN=binary.resolve();os.environ['CXF_SEGMENT_FAULT_TESTS']='1'
  d=out/BACKENDS[b];d.mkdir();rows=segment.suite(d);results += [dict(r,backend=BACKENDS[b],suite='segment') for r in rows]
  original=edits.subprocess.run
  def replace(cmd,*args,**kwargs):
   if cmd and str(cmd[0])==str(ROOT/'build/agentctl'):cmd=[str(binary.resolve()),*cmd[1:]]
   return original(cmd,*args,**kwargs)
  edits.subprocess.run=replace
  try:
   for case in ['normal','conflict','readonly','protected']:edits.execute(case);results.append({'case':case,'backend':BACKENDS[b],'suite':'versioned_edit','passed':True})
  finally:edits.subprocess.run=original
  if policy:
   report=d/'policy.json';p=subprocess.run([sys.executable,str(ROOT/'tests/test_agent_data_policy.py'),'--binary',str(binary.resolve()),'--report',str(report.resolve())],capture_output=True,text=True,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),timeout=180);(d/'policy.log').write_text(p.stdout+p.stderr);assert p.returncode==0,f'policy suite failed for {BACKENDS[b]}'
   results.append({'case':'12_data_policy_suites','backend':BACKENDS[b],'suite':'data_policy','passed':True})
  for case in ['malformed','malformed_late','unknown','protected']:
   row=one(binary,d/('protocol-'+case),case);row.update(backend=BACKENDS[b],suite='protocol_gate');results.append(row)
   if b:assert row['passed'],(BACKENDS[b],case)
  (out/'progress.json').write_text(json.dumps(results,indent=2)+'\n');print('qualified '+BACKENDS[b],flush=True)
 (out/'summary.json').write_text(json.dumps({'cases':results},indent=2)+'\n')
def measure(build,out):
 out.mkdir(parents=True,mode=0o700);rows=[]
 for case in ['read','segment']:
  for block in range(7):
   shared=out/f'{case}-{block}-shared';group=[]
   for order,b in enumerate([(i+block)%3 for i in range(3)]):
    row=one(build/f'agentctl-{b}',out/f'{case}-{block}-{b}',case,shared);row.update(backend=BACKENDS[b],block=block,warmup=block<2,order=order);rows.append(row);group.append(row);assert row['passed'],row
    with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(row,separators=(',',':'))+'\n')
   assert all(r['request_body_sha256']==group[0]['request_body_sha256'] for r in group),'request wire mismatch'
  print('measured CLI '+case,flush=True)
 (out/'summary.json').write_text(json.dumps({'rows':rows},indent=2)+'\n')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--build',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--measure',action='store_true');ap.add_argument('--skip-policy',action='store_true');args=ap.parse_args()
 if args.out.exists():ap.error('fresh output required')
 if args.measure:measure(args.build,args.out)
 else:validate(args.build,args.out,not args.skip_policy)
if __name__=='__main__':main()
