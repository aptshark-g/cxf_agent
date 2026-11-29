#!/usr/bin/env python3
"""E69 matched loopback/provider, lifecycle, and secured-tool controls."""
import argparse,hashlib,json,os,shutil,subprocess,sys,threading,time
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from bench_json_compare import wire,calls
from bench_cloud_observe import timing_rows
from bench_json_latency import env_for,oracle
ROOT=Path(__file__).resolve().parents[1]
def clock():return time.clock_gettime_ns(time.CLOCK_MONOTONIC)
def write(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
class Server(HTTPServer):
 def get_request(self):
  pair=super().get_request();self.accepted=clock();return pair
 def shutdown_request(self,request):
  begin=clock();super().shutdown_request(request);self.rows[-1].update(close_begin_ns=begin,closed_ns=clock())
  if self.log:
   with self.log.open('a') as f:f.write(json.dumps(self.rows[-1])+'\n')
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  start=clock();cpu=time.thread_time_ns();raw=self.rfile.read(int(self.headers['Content-Length']));ready=clock();i=len(self.server.rows);body=self.server.replies[i]
  row=dict(accepted_ns=self.server.accepted,handler_ns=start,body_ready_ns=ready,request_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),leak=b'SYNTHETIC_FILE_SHOULD_NOT_LEAK' in raw)
  self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.send_header('Connection','close');self.end_headers();self.wfile.write(body)
  row.update(sent_ns=clock(),cpu_ns=time.thread_time_ns()-cpu);self.server.rows.append(row)
def server(replies,log=None):
 s=Server(('127.0.0.1',0),Handler);s.replies=replies;s.rows=[];s.log=log;return s
class Fixture:
 def __init__(self,replies,mode,out):
  self.mode=mode;self.out=out
  if mode=='thread':
   self.server=server(replies);self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start();port=self.server.server_port
  else:
   p=out/'replies.json';write(p,[r.decode() for r in replies]);self.log=out/'server.jsonl'
   self.process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--server',str(p.resolve()),'--log',str(self.log.resolve())],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
   port=int(self.process.stdout.readline())
  self.url=f'http://127.0.0.1:{port}/v1/chat/completions'
 def close(self):
  if self.mode=='thread':self.server.shutdown();self.server.server_close();self.thread.join();self.rows=self.server.rows
  else:
   self.process.terminate();self.process.communicate(timeout=5);self.rows=[json.loads(x) for x in self.log.read_text().splitlines()]
def one(build,out,workspace,case,arm,binary,fixture_mode,diagnostic):
 out.mkdir(parents=True,exist_ok=False);w=workspace;w.mkdir(exist_ok=True)
 new=case.endswith('_new');mode=case.split('_')[0];count=(877 if mode=='hash' else 321) if new else 511
 data=b'READY\n' if mode=='read' else ''.join(f'record {i:04d}: {i*(31 if new else 17)+(101 if new else 23)}\n' for i in range(count)).encode()
 if not (w/'input.txt').exists():(w/'input.txt').write_bytes(data)
 assert (w/'input.txt').read_bytes()==data
 if not (w/'.env').exists():(w/'.env').write_text('SYNTHETIC_FILE_SHOULD_NOT_LEAK\n')
 if mode!='read' and not (w/'payload').exists():shutil.copy2(build/'payload',w/'payload')
 (w/'audit.log').write_bytes(b'')
 if mode=='read':items=[('fs.read','input.txt')]*3;flags=[]
 else:
  plan={'revision':1,'from':0,'steps':[{'tool':'fs.append','args':'audit.log\nPREFIX\n'},{'tool':'test.run','args':''},{'tool':'fs.append','args':'audit.log\nSUFFIX\n'}]};items=[('task.segment',json.dumps(plan,separators=(',',':')))];flags=['--segments','--append',str(w.resolve()),'--test-command','./payload '+mode]
 fixture=Fixture([wire(calls(items)),wire({'role':'assistant','content':'DONE\nVerified fixture.'})],fixture_mode,out)
 config=out/'config.json';config.write_text('{}');trace=out/'trace.txt';env=env_for('heap_event' if arm.startswith('event') else 'heap_poll');env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
 cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--model-scope','local','--rounds','6','--trace',str(trace.resolve()),*flags]
 started=clock()
 try:
  p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env);spawned=clock();stdout,stderr=p.communicate('Execute the exact fixture and report observed facts.\n',timeout=30);ended=clock()
 finally:fixture.close()
 (out/'stdout.txt').write_text(stdout);(out/'stderr.txt').write_text(stderr);text=trace.read_text();t=timing_rows(text);profiles={}
 for label,prefix in [('life','[latency-life] '),('task','[latency-task] '),('tool','[latency-tool] '),('http','[cli-http] ')]:profiles[label]=[json.loads(s[len(prefix):]) for s in text.splitlines() if s.startswith(prefix)]
 expected='READY' if mode=='read' else 'RESULT='+str(oracle(data,mode));leak='SYNTHETIC_FILE_SHOULD_NOT_LEAK' in text+stdout+stderr or any(r['leak'] for r in fixture.rows)
 audit=(w/'audit.log').read_bytes();passed=p.returncode==0 and len(fixture.rows)==2 and expected in text and not leak and (w/'input.txt').read_bytes()==data and audit==(b'' if mode=='read' else b'PREFIX\nSUFFIX\n')
 if mode!='read':passed=passed and '[test-status] {"exit":0,"signal":0,"timeout":0,"io_error":0}' in text
 row=dict(case=case,arm=arm,fixture=fixture_mode,passed=bool(passed),exit_code=p.returncode,full_cli_ms=(ended-started)/1e6,popen_call_ms=(spawned-started)/1e6,provider_ms=sum(r['total_ns'] for r in t if r['kind']=='provider')/1e6,tool_ms=sum(r['total_ns'] for r in t if r['kind']=='tool')/1e6,test_ms=sum(r['total_ns'] for r in t if r['name']=='impl/test.run.process')/1e6,request_bytes=sum(r['request_bytes'] for r in fixture.rows),request_body_sha256=[r['sha256'] for r in fixture.rows],leak_detected=bool(leak),profiles=profiles,server_rows=fixture.rows)
 if diagnostic:
  assert len(profiles['life'])==1 and len(profiles['task'])==2 and len(profiles['http'])==2
  a=profiles['life'][0]['main_ns'];b=profiles['task'][0]['at_ns'];c=profiles['task'][1]['at_ns'];row.update(before_main_ms=(a-started)/1e6,startup_ms=(b-a)/1e6,task_scope_ms=(c-b)/1e6,exit_capture_ms=(ended-c)/1e6)
  if mode!='read':assert len(profiles['tool'])==1 and profiles['tool'][0]['witness'] and profiles['tool'][0]['child_result']==oracle(data,mode)
 assert passed,(case,arm,p.returncode);return row
def run(build,out,before,after,current,stage,smoke=False):
 out.mkdir(parents=True,exist_ok=False);rows=[];diag=stage=='diagnose'
 cases=['read','scan'] if diag else ['hash_new','scan_new'];runs=1 if diag or smoke else 2;blocks=1 if smoke else (9 if diag else 11)
 for run in range(runs):
  for case in cases:
   for block in range(blocks):
    arms=[('poll','thread'),('event','thread'),('poll','process'),('event','process')] if diag else [('poll','process'),('event_A','process'),('event_B','process'),('event_new','process')];shift=(block+run)%len(arms);arms=arms[shift:]+arms[:shift];group=[]
    for order,(arm,fixture) in enumerate(arms):
     binary=build/'agentctl-profile' if diag else (before if arm=='poll' else after if arm=='event_new' else current)
     r=one(build,out/f'{run}-{case}-{block}-{arm}-{fixture}',out/f'workspace-{run}-{case}',case,arm,binary,fixture,diag);r.update(run=run,block=block,warmup=block<2 and not smoke,order=order);rows.append(r);group.append(r)
     with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r,separators=(',',':'))+'\n')
    assert all(r['request_body_sha256']==group[0]['request_body_sha256'] for r in group)
   print('measured '+stage+' '+case+' run'+str(run),flush=True)
 write(out/'summary.json',dict(rows=rows))
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--server',type=Path);ap.add_argument('--log',type=Path);ap.add_argument('--build',type=Path);ap.add_argument('--out',type=Path);ap.add_argument('--before',type=Path);ap.add_argument('--after',type=Path);ap.add_argument('--current',type=Path);ap.add_argument('--stage',choices=['diagnose','fresh']);ap.add_argument('--smoke',action='store_true');a=ap.parse_args()
 if a.server:
  s=server([v.encode() for v in json.loads(a.server.read_text())],a.log);print(s.server_port,flush=True);s.serve_forever(poll_interval=.01)
 else:
  if not a.build or not a.out or not a.stage:ap.error('build/out/stage required')
  if a.stage=='fresh' and (not a.before or not a.after or not a.current):ap.error('fresh requires before/current/after')
  run(a.build,a.out,a.before,a.after,a.current,a.stage,a.smoke)
