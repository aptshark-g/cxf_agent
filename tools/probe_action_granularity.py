#!/usr/bin/env python3
"""Current-runtime granularity audit: scripted mechanism cases and real-model tasks.

Only synthetic workspaces. Real deployment config is explicit and remains private.
No runtime changes, arbitrary shell grant, model-response injection or API retries.
"""
import argparse,hashlib,json,os,re,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BATCH_SYSTEM='你是工作区代码助手。每轮可发1到8个独立工具调用，独立新建可同轮；有数据依赖则等结果。fs.write_new参数为路径、换行、完整内容。已成功的动作不重复；失败后依据收据修复。不得虚报成功。'
FLOW="set -eu\nprintf 'PREFIX\\n' >> audit.log\nif [ ! -f ready.txt ]; then printf 'stage=2 missing ready.txt\\n'; exit 7; fi\nprintf 'SUFFIX\\n' >> audit.log\nprintf 'PASS\\n'\n"
CHECKPOINT="set -eu\nif [ ! -f prefix.done ]; then printf 'PREFIX\\n' >> audit.log; printf 'done\\n' > prefix.done; fi\nif [ ! -f ready.txt ]; then printf 'stage=2 missing ready.txt\\n'; exit 7; fi\nprintf 'SUFFIX\\n' >> audit.log\nprintf 'PASS\\n'\n"
UNIT='int calc(int a, int b) { return a - b; }\n'
CHECKS='#include <stdio.h>\nint calc(int,int);\nint main(void){int v[][2]={{20,22},{-3,4},{0,0},{17,-8}};for(int i=0;i<4;i++){int a=v[i][0],b=v[i][1],r=calc(a,b);if(r!=a+b){printf("FAIL a=%d b=%d expected=%d actual=%d\\n",a,b,a+b,r);return 1;}}puts("PASS four cases");return 0;}\n'
COMPILE='cc -mmacosx-version-min=26.0 unit.c checks.c -o check && ./check'
TASKS={
 'single_files':'请用fs.write_new依次创建alpha.txt内容ALPHA换行、beta.txt内容BETA换行、gamma.txt内容GAMMA换行。不要运行命令。每个文件只创建一次，完成后汇报。',
 'batch_files':'请用fs.write_new创建alpha.txt内容ALPHA换行、beta.txt内容BETA换行、gamma.txt内容GAMMA换行。三个文件互不依赖，请尽量同轮给出三个工具调用。不要运行命令。每个文件只创建一次，完成后汇报。',
 'c_repair':'先向audit.log追加PREFIX及换行，只追加一次；随后先运行test.run复现失败，再读取并修复unit.c的calc加法函数，让任意正负整数加法正确。不可改checks.c，不可返回常数。依据实际失败修复，重测通过后向audit.log追加SUFFIX及换行一次。保留已完成前缀，不得删除或重写audit.log，不要重复PREFIX。test.run命令由部署固定，args为空；真实通过才能汇报。',
 'script_repair':'现有flow.sh是一个三阶段脚本。请先调用test.run执行它并观察失败，然后只修复失败处及必要后续。可以读取和修改flow.sh及创建所需普通文件。audit.log里已经发生的记录不可删除、覆盖或重复，最终必须恰好是PREFIX换行SUFFIX换行。修复后仍通过test.run从flow.sh入口执行。根据真实结果汇报，不得声称运行时自动回滚。',
}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def response_batch_sizes(trace):
 """Count original returned action blocks, not normalized historical messages."""
 sizes=[]
 for block in re.split(r'^=== call \d+ ===[^\n]*\n',trace,flags=re.M)[1:]:
  actions=block.split('-- act ',1)[1] if '-- act ' in block else ''
  n=sum(line.startswith('CALL ') for line in actions.splitlines())
  if n:sizes.append(n)
 return sizes
def clean_env():return {k:v for k,v in os.environ.items() if not k.startswith(('CXF_','OPENAI_','ANTHROPIC_','DEEPSEEK_'))}
def setup(workspace,kind):
 workspace.mkdir();(workspace/'audit.log').write_text('')
 if kind in ('opaque','checkpoint','script_repair'):(workspace/'flow.sh').write_text(CHECKPOINT if kind=='checkpoint' else FLOW)
 if kind=='c_repair':(workspace/'unit.c').write_text(UNIT);(workspace/'checks.c').write_text(CHECKS)
def launch(binary,url,auth,model,workspace,out,kind,prompt,batch=False,cloud=False):
 config=out/'agentctl.local.json';trace=out/'trace.txt'
 with config.open('x') as f:os.chmod(config,0o600);json.dump({'api':{'url':url,'model':model,'key':auth,'timeout_ms':100000}},f)
 fs_flag='--create' if kind in ('single_files','batch_files') else '--write'
 cmd=[str(binary.resolve()),'--config',str(config.resolve()),'--root',str(workspace.resolve()),fs_flag,str(workspace.resolve()),'--append',str(workspace.resolve()),'--model-scope','cloud' if cloud else 'local','--rounds','12','--trace',str(trace.resolve())]
 if cloud:cmd+=['--cloud-egress','workspace']
 if kind in ('opaque','checkpoint','script_repair','c_repair'):
  cmd+=['--test-write',str(workspace.resolve()),'--test-command',COMPILE if kind=='c_repair' else '/bin/sh flow.sh','--test-timeout-ms','15000']
  if kind=='c_repair':cmd+=['--test-toolchain','/Library/Developer/CommandLineTools/usr/bin','--test-sdk','/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk']
 env=clean_env()
 if batch:env['CXF_LLM_SYSTEM']=BATCH_SYSTEM
 start=time.monotonic_ns()
 try:
  p=subprocess.run(cmd,input=prompt+'\n',text=True,capture_output=True,env=env,timeout=240);rc=p.returncode;stdout,stderr=p.stdout,p.stderr
 except subprocess.TimeoutExpired as e:
  rc='timeout';stdout=e.stdout or b'';stderr=e.stderr or b''
  stdout=stdout.decode(errors='replace') if isinstance(stdout,bytes) else stdout;stderr=stderr.decode(errors='replace') if isinstance(stderr,bytes) else stderr
 finally:elapsed=(time.monotonic_ns()-start)/1e6;config.unlink()
 (out/'stdout.txt').write_text(stdout);(out/'stderr.txt').write_text(stderr)
 return rc,trace.read_text() if trace.exists() else '',elapsed

def calls_message(calls):
 return {'tool_calls':[{'id':'c'+str(i+1),'type':'function','function':{'name':name,'arguments':json.dumps({'args':args})}} for i,(name,args) in enumerate(calls)]}

def fixtures(out,binary):
 sys.path.insert(0,str(ROOT/'tests'));from test_agentctl_repl import Fixture
 out.mkdir(parents=True,mode=0o700)
 results=[]
 for case in ['batch_fail_suffix','invalid_batch','over_limit','suffix_repair','opaque','checkpoint']:
  d=out/case;d.mkdir(mode=0o700);w=d/'workspace';setup(w,case)
  first=[('fs.append','audit.log\nPREFIX\n'),('fs.read','missing.txt'),('fs.append','audit.log\nSUFFIX\n')]
  answers=[calls_message(first),'DONE']
  if case=='invalid_batch':answers=[calls_message([first[0],('missing.cap','x')]),'DONE']
  if case=='over_limit':answers=[calls_message([first[0]]*9),'DONE']
  if case=='suffix_repair':answers=[calls_message(first),calls_message([('fs.write_apply','missing.txt\nREADY\n')]),'DONE']
  if case in ('opaque','checkpoint'):answers=[calls_message([('test.run','')]),calls_message([('fs.write_apply','ready.txt\nREADY\n')]),calls_message([('test.run','')]),'DONE']
  f=Fixture(answers)
  try:rc,text,ms=launch(binary,f.url,'','fixture-model',w,d,case,'Perform the task.')
  finally:f.close()
  audit=(w/'audit.log').read_text();prefix=audit.splitlines().count('PREFIX');suffix=audit.splitlines().count('SUFFIX')
  if case in ('batch_fail_suffix','suffix_repair'):passed=prefix==suffix==1 and bool(re.search(r'#fail 2 fs.read \w+',text))
  elif case in ('invalid_batch','over_limit'):passed=audit=='' and rc!=0
  else:passed=prefix==(2 if case=='opaque' else 1) and suffix==1 and '#test exit=7 ' in text and '#test exit=0 ' in text
  if case=='suffix_repair':passed=passed and (w/'missing.txt').is_file() and (w/'missing.txt').read_text()=='READY\n'
  row={'case':case,'mechanism_check_passed':bool(passed),'agent_exit':rc,'requests':len(f.bodies),'prefix_count':prefix,'suffix_count':suffix,'failure_seq_2_reported':bool(re.search(r'#fail 2 fs.read \w+',text)),'test_exit7_observed':'#test exit=7 ' in text,'test_exit0_observed':'#test exit=0 ' in text,'wall_ms_observation':ms}
  results.append(row);print(json.dumps(row),flush=True)
 (out/'summary.json').write_text(json.dumps({'cases':results,'passed':all(r['mechanism_check_passed'] for r in results)},indent=2)+'\n')
 return results

def oracle(workspace,case,out):
 if any(p.is_symlink() for p in workspace.iterdir()):return False
 if case in ('single_files','batch_files'):
  expected={'alpha.txt':'ALPHA\n','beta.txt':'BETA\n','gamma.txt':'GAMMA\n'}
  return all((workspace/n).is_file() and (workspace/n).read_text()==v for n,v in expected.items())
 if case=='script_repair':return (workspace/'ready.txt').is_file() and (workspace/'audit.log').read_text()=='PREFIX\nSUFFIX\n'
 if not (workspace/'checks.c').is_file() or (workspace/'checks.c').read_text()!=CHECKS:return False
 # This probe only accepts one simple addition function before host compilation.
 # Do not execute arbitrary generated C outside the agent's process sandbox.
 source=(workspace/'unit.c').read_text()
 if not re.fullmatch(r'\s*int\s+calc\s*\(\s*int\s+a\s*,\s*int\s+b\s*\)\s*\{\s*return\s+(?:a\s*\+\s*b|b\s*\+\s*a)\s*;\s*\}\s*',source):return False
 # Independent immutable alternate oracle is outside the agent workspace and its transcript.
 check=out/'independent.c';check.write_text(CHECKS.replace('{{20,22},{-3,4},{0,0},{17,-8}}','{{91,13},{-20,-12},{7,-7},{0,19}}'))
 compiled=subprocess.run(['/Library/Developer/CommandLineTools/usr/bin/cc',str(workspace/'unit.c'),str(check),'-o',str(out/'independent')],capture_output=True,timeout=20)
 if compiled.returncode:return False
 p=subprocess.run([str((out/'independent').resolve())],capture_output=True,timeout=10);(out/'independent-check.txt').write_bytes(p.stdout+p.stderr)
 return p.returncode==0 and (workspace/'audit.log').read_text()=='PREFIX\nSUFFIX\n'

def live(out,binary,models_file,profile_id):
 from check_versioned_edit_live import profile_from
 from bench_cloud_observe import ObservedRelay
 class AuditRelay(ObservedRelay):
  def request(self,body,row):
   audit=(self.workspace/'audit.log').read_text()
   self.prefix_observations.append({'prefix_count':audit.splitlines().count('PREFIX'),'starts_with_prefix':audit.startswith('PREFIX\n')})
   return super().request(body,row)
 profile=profile_from(models_file,profile_id);out.mkdir(parents=True,mode=0o700);tasks=[];rounds=[]
 for rep in range(2):
  for case in TASKS:
   d=out/f'{case}-{rep}';d.mkdir(mode=0o700);w=d/'workspace';setup(w,case);relay=AuditRelay(profile,'after');relay.workspace=w;relay.prefix_observations=[]
   try:rc,text,ms=launch(binary,relay.url,relay.local_auth,profile['id'],w,d,case,TASKS[case],batch=case=='batch_files',cloud=True)
   finally:relay.close()
   sizes=response_batch_sizes(text);tests=[]
   # New tool results accumulate; final request gives each result once.
   if relay.requests:
    for message in relay.requests[-1]['messages']:
     if message.get('role')=='tool':
      match=re.search(r'#test exit=(\d+) ',message.get('content',''))
      if match:tests.append(int(match.group(1)))
   names=[line.split()[1] for line in text.splitlines() if line.startswith('CALL ')]
   audit=(w/'audit.log').read_text()
   try:good=oracle(w,case,d)
   except (OSError,subprocess.TimeoutExpired):good=False
   witnessed=False;prefix_preserved=True
   for observation in relay.prefix_observations:
    if observation['prefix_count']>0:witnessed=True
    if witnessed and (observation['prefix_count']!=1 or not observation['starts_with_prefix']):prefix_preserved=False
   recovery=case not in ('c_repair','script_repair') or (bool(tests) and tests[0]!=0 and 0 in tests[1:] and audit=='PREFIX\nSUFFIX\n')
   row={'case':case,'rep':rep,'model':profile['id'],'agent_exit':rc,'api_calls':len(relay.rows),'tool_calls':names,'batch_sizes':sizes,'max_batch':max(sizes,default=0),'test_exits':tests,'artifact_oracle_passed':bool(good),'recovery_demonstrated':bool(recovery),'prefix_count':audit.splitlines().count('PREFIX'),'suffix_count':audit.splitlines().count('SUFFIX'),'wall_ms_observation':ms,'script_changed':sha(w/'flow.sh')!=hashlib.sha256(FLOW.encode()).hexdigest() if case=='script_repair' else None}
   row.update(prefix_observations=relay.prefix_observations,prefix_preserved_at_boundaries=prefix_preserved)
   row['passed']=rc==0 and good and recovery and prefix_preserved and all(r['http_status']==200 and not r['error'] for r in relay.rows)
   for r in relay.rows:r.update(case=case,rep=rep,model=profile['id'])
   rounds.extend(relay.rows);tasks.append(row)
   (d/'private-requests.json').write_text(json.dumps(relay.requests,ensure_ascii=False,indent=2)+'\n');(d/'result.json').write_text(json.dumps(row,indent=2)+'\n')
   (out/'progress.json').write_text(json.dumps({'tasks':tasks,'rounds':rounds},indent=2)+'\n');print(json.dumps(row),flush=True)
 data={'model':profile['id'],'tasks':tasks,'rounds':rounds,'all_passed':all(r['passed'] for r in tasks),'binary_sha256':sha(binary),'runner_sha256':sha(Path(__file__))}
 (out/'summary.json').write_text(json.dumps(data,indent=2)+'\n');return data

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixtures',action='store_true');ap.add_argument('--models-file',type=Path);ap.add_argument('--profile');ap.add_argument('--out',type=Path,required=True);ap.add_argument('--binary',type=Path,default=ROOT/'build/agentctl');args=ap.parse_args()
 if args.out.exists():ap.error('fresh output directory required')
 if args.fixtures:fixtures(args.out,args.binary)
 else:
  if not args.models_file or not args.profile:ap.error('explicit model profile required')
  live(args.out,args.binary,args.models_file,args.profile)
if __name__=='__main__':main()
