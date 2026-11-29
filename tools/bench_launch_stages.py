#!/usr/bin/env python3
"""E70 synthetic same-load launch controls; no cache purge or security relaxation."""
import argparse,hashlib,json,os,re,shutil,subprocess,time
from pathlib import Path
from bench_cli_latency import Fixture as BaseFixture,clock,write,env_for,wire,calls,timing_rows,oracle
ROOT=Path(__file__).resolve().parents[1]
class Fixture(BaseFixture):
 def close(self):
  # End-to-end clock stops before this method. Preserve the final closed-socket
  # receipt before terminating the fixture process; never silently accept loss.
  if self.mode=='process':
   deadline=clock()+200000000
   while clock()<deadline:
    try:
     if len([json.loads(s) for s in self.log.read_text().splitlines()])>=2:break
    except (FileNotFoundError,ValueError):pass
    time.sleep(.001)
  super().close()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def setup(w,build,count=511,new=False):
 w.mkdir(parents=True,exist_ok=True);data=''.join(f'record {i:04d}: {i*(29 if new else 17)+(109 if new else 23)}\n' for i in range(count)).encode()
 if not (w/'input.txt').exists():(w/'input.txt').write_bytes(data)
 assert (w/'input.txt').read_bytes()==data
 if not (w/'.env').exists():(w/'.env').write_text('SYNTHETIC_FILE_SHOULD_NOT_LEAK\n')
 for name in ['payload','driver']:
  if not (w/name).exists():shutil.copy2(build/name,w/name)
 return data
def sanitize(profiles):
 p=profiles.get('payload',{});parent=profiles.get('parent',{});driver=profiles.get('driver',{});sb=profiles.get('sandbox',{})
 ancestry=dict(payload_same_pid_as_reaped=p.get('pid',-1)==parent.get('child_pid',-2),payload_same_pid_as_driver_child=p.get('pid',-1)==driver.get('child_pid',-2),payload_same_pid_as_launcher=p.get('pid',-1)==sb.get('pid',-2))
 for x in profiles.values():
  for k in ['pid','ppid','child_pid']:x.pop(k,None)
 return ancestry
def probe(build,out,w,mode,command=None,launcher=None,expect_exit=0):
 out.mkdir(parents=True,exist_ok=False);data=(w/'input.txt').read_bytes()
 commands={'plain':'./payload scan','exec':'exec ./payload scan','dyld':'DYLD_PRINT_STATISTICS=1 DYLD_PRINT_STATISTICS_DETAILS=1 ./payload scan','staged':'./payload scan','inner_direct':'./driver direct scan','inner_shell':'./driver shell scan','copy':'./payload-copy scan','verified':'./payload-verified scan','resigned':'./payload-resigned scan'}
 cmd=command or commands[mode];stage=launcher or (str((build/'sandbox-stage').resolve()) if mode=='staged' else '-')
 started=clock();p=subprocess.run([str((build/'probe').resolve()),str(w.resolve()),cmd,stage],capture_output=True,text=True,env=env_for('heap_event'),timeout=40);ended=clock();(out/'stdout.txt').write_text(p.stdout);(out/'stderr.txt').write_text(p.stderr)
 profiles={}
 for label in ['payload','sandbox','driver','parent']:
  prefix='[launch-'+label+'] ';lines=[s[len(prefix):] for s in p.stdout.splitlines() if s.startswith(prefix)];assert len(lines)<=1
  if lines:profiles[label]=json.loads(lines[0])
 status=re.search(r'#test exit=(\d+)',p.stdout);exit_code=int(status[1]) if status else None
 # Existing receipt uses space-separated fields; retain exact failures privately.
 if status is None:
  status=re.search(r'exit=(\d+) ',p.stdout);exit_code=int(status[1]) if status else None
 expected=oracle(data,'scan');passed=p.returncode==0 and exit_code==expect_exit and (w/'input.txt').read_bytes()==data and 'SYNTHETIC_FILE_SHOULD_NOT_LEAK' not in p.stdout+p.stderr
 if not expect_exit:passed=passed and 'RESULT='+str(expected) in p.stdout and profiles.get('payload',{}).get('result')==expected
 ancestry=sanitize(profiles)
 row=dict(kind='launch_stage',mode=mode,passed=bool(passed),exit_code=exit_code,full_process_ms=(ended-started)/1e6,profiles=profiles,ancestry=ancestry,dyld_statistics_seen=bool(re.search(r'(total pre-main|Total pre-main|total time:|dylib loading time:)',p.stdout+p.stderr)),dyld_lines=[s.strip() for s in (p.stdout+p.stderr).splitlines() if re.search(r'(pre-main time|dylib loading time|rebase/binding time|initializer time|total time:)',s)],input_sha256=hashlib.sha256(data).hexdigest())
 assert passed,(mode,p.returncode,exit_code,p.stderr[-180:]);return row
def diagnose(build,out,smoke=False):
 out.mkdir(parents=True,exist_ok=False);w=out/'workspace';setup(w,build);rows=[]
 modes=['plain','exec','dyld','staged','inner_direct','inner_shell']
 for block in range(1 if smoke else 11):
  arms=modes[block%len(modes):]+modes[:block%len(modes)]
  for order,mode in enumerate(arms):
   r=probe(build,out/f'{block}-{mode}',w,mode);r.update(block=block,order=order,warmup=block<2 and not smoke);rows.append(r)
   with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
  print('diagnostic block '+str(block),flush=True)
 write(out/'summary.json',dict(rows=rows))
def cold(build,out):
 out.mkdir(parents=True,exist_ok=False);rows=[]
 for block in range(7):
  w=out/f'workspace-{block}';setup(w,build)
  arms=['copy','verified','resigned'];arms=arms[block%3:]+arms[:block%3]
  for order,mode in enumerate(arms):
   dest=w/('payload-'+mode if mode!='verified' else 'payload-verified');shutil.copy2(build/'payload',dest)
   started=clock()
   if mode=='resigned':subprocess.run(['/usr/bin/codesign','--force','--sign','-',str(dest)],capture_output=True,check=True)
   if mode!='copy':
    verify=subprocess.run(['/usr/bin/codesign','--verify','--strict',str(dest)],capture_output=True);assert verify.returncode==0
   prep=(clock()-started)/1e6
   for repeat in range(2):
    r=probe(build,out/f'{block}-{mode}-{repeat}',w,mode);r.update(block=block,order=order,warmup=False,repeat=repeat,preparation_ms=prep,binary_sha256=sha(dest),signature_verified_before=mode!='copy');rows.append(r)
    with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
   if mode=='copy':assert subprocess.run(['/usr/bin/codesign','--verify','--strict',str(dest)],capture_output=True).returncode==0
  print('cold block '+str(block),flush=True)
 write(out/'summary.json',dict(rows=rows))
def fresh(build,binary,after,out,smoke=False,cpp=False):
 out.mkdir(parents=True,exist_ok=False);rows=[]
 for run in range(1 if smoke else 2):
  for case,count in ([('cpp',613)] if cpp else [('hash',733),('scan',577)]):
   w=out/f'workspace-{run}-{case}';data=setup(w,build,count,True)
   if cpp:(w/'main.cpp').write_text('#include <fstream>\n#include <string>\n#include <iostream>\nint main(){std::ifstream f("input.txt");std::string s;unsigned n=0;while(std::getline(f,s))++n;std::cout<<"RESULT="<<n*128<<"\\n";return f.bad()?2:0;}\n')
   for block in range(1 if smoke else 11):
    group=[]
    arms=['plain_A','plain_B','grouped'];shift=(run+block)%3;arms=arms[shift:]+arms[:shift]
    for order,mode in enumerate(arms):
     d=out/f'{run}-{case}-{block}-{mode}';d.mkdir();(w/'audit.log').write_bytes(b'')
     plan={'revision':1,'from':0,'steps':[{'tool':'fs.append','args':'audit.log\nPREFIX\n'},{'tool':'test.run','args':''},{'tool':'fs.append','args':'audit.log\nSUFFIX\n'}]}
     fixture=Fixture([wire(calls([('task.segment',json.dumps(plan,separators=(',',':')))])),wire({'role':'assistant','content':'DONE\nVerified fixture.'})],'process',d);config=d/'config.json';config.write_text('{}');trace=d/'trace.txt';env=env_for('heap_event');env.update(CXF_LLM_URL=fixture.url,CXF_LLM_MODEL='fixture',CXF_MODEL_SCOPE='local')
     command='./payload '+case;selected=after if mode=='grouped' else binary
     if cpp:command='c++ -std=c++17 -O2 -mmacosx-version-min=26.0 main.cpp -o "$TMPDIR/unit" && "$TMPDIR/unit"'
     args=[str(selected.resolve()),'--config',str(config.resolve()),'--root',str(w.resolve()),'--model-scope','local','--rounds','6','--trace',str(trace.resolve()),'--segments','--append',str(w.resolve()),'--test-command',command]
     if cpp:args+=['--test-toolchain','/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin','--test-sdk','/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk']
     begin=clock()
     try:
      p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env);spawned=clock();stdout,stderr=p.communicate('Execute the exact fixture and report observed facts.\n',timeout=30);end=clock()
     finally:fixture.close()
     (d/'stdout.txt').write_text(stdout);(d/'stderr.txt').write_text(stderr);text=trace.read_text();timings=timing_rows(text)
     passed=p.returncode==0 and len(fixture.rows)==2 and (w/'input.txt').read_bytes()==data and (w/'audit.log').read_bytes()==b'PREFIX\nSUFFIX\n' and 'RESULT='+str(oracle(data,case)) in text and '[test-status] {"exit":0,"signal":0,"timeout":0,"io_error":0}' in text and 'SYNTHETIC_FILE_SHOULD_NOT_LEAK' not in text+stdout+stderr and not any(r['leak'] for r in fixture.rows)
     r=dict(kind='launch_cli',run=run,case=case,mode=mode,block=block,warmup=block<2 and not smoke,order=order,passed=bool(passed),full_cli_ms=(end-begin)/1e6,popen_ms=(spawned-begin)/1e6,provider_ms=sum(t['total_ns'] for t in timings if t['kind']=='provider')/1e6,tool_ms=sum(t['total_ns'] for t in timings if t['kind']=='tool')/1e6,test_ms=sum(t['total_ns'] for t in timings if t['name']=='impl/test.run.process')/1e6,request_bytes=sum(r['request_bytes'] for r in fixture.rows),request_body_sha256=[r['sha256'] for r in fixture.rows]);assert passed,(case,mode,p.returncode);rows.append(r);group.append(r)
     with (out/'rows.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
    assert all(r['request_body_sha256']==group[0]['request_body_sha256'] for r in group)
   print('fresh '+case+' run'+str(run),flush=True)
 write(out/'summary.json',dict(rows=rows))
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--build',type=Path,required=True);ap.add_argument('--binary',type=Path);ap.add_argument('--after',type=Path);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--mode',choices=['diagnose','cold','fresh'],required=True);ap.add_argument('--smoke',action='store_true');ap.add_argument('--cpp-only',action='store_true');a=ap.parse_args()
 if a.mode=='diagnose':diagnose(a.build,a.out,a.smoke)
 elif a.mode=='cold':cold(a.build,a.out)
 else:
  if not a.binary or not a.after:ap.error('fresh requires binary/after')
  fresh(a.build,a.binary,a.after,a.out,a.smoke,a.cpp_only)
