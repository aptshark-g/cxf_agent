#!/usr/bin/env python3
"""Pinned upstream JSON experiment dependencies/builds; no production replacement."""
import argparse,concurrent.futures,hashlib,json,subprocess,urllib.request,shlex,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCES={
 'simdjson':{'tag':'v5.1.1','repository':'simdjson/simdjson','files':{'simdjson.h':'singleheader/simdjson.h','simdjson.cpp':'singleheader/simdjson.cpp','LICENSE-MIT':'LICENSE-MIT','LICENSE':'LICENSE'}},
 'yyjson':{'tag':'0.13.0','repository':'ibireme/yyjson','files':{'yyjson.h':'src/yyjson.h','yyjson.c':'src/yyjson.c','LICENSE':'LICENSE'}}}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fetch(out):
 if out.exists():raise ValueError('fresh dependency directory required')
 out.mkdir(parents=True);jobs=[]
 for name,spec in SOURCES.items():
  d=out/name;d.mkdir()
  for local,path in spec['files'].items():jobs.append((d/local,f"https://raw.githubusercontent.com/{spec['repository']}/{spec['tag']}/{path}"))
 def one(job):
  p,u=job
  with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'cxf-json-comparison'}),timeout=90) as r:p.write_bytes(r.read())
  return {'path':str(p.relative_to(out)),'url':u,'bytes':p.stat().st_size,'sha256':sha(p)}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:files=list(pool.map(one,jobs))
 manifest={'versions':SOURCES,'files':files}
 lock=ROOT/'docs/dependencies/json-libraries-20261113.json'
 if lock.exists() and json.loads(lock.read_text())!=manifest:raise ValueError('official source bytes differ from the committed dependency lock')
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Pinned simdjson v5.1.1 and yyjson0.13.0; downloaded7 source/license files')
def build(out,deps,kind,cli=False):
 if out.exists():raise ValueError('fresh build directory required')
 out.mkdir(parents=True);out=out.resolve();deps=deps.resolve();manifest=json.loads((deps/'manifest.json').read_text())
 assert all(sha(deps/f['path'])==f['sha256'] for f in manifest['files'])
 legacy_path=ROOT/'tests/fixtures/agent_llm_legacy_20261113.c'
 assert sha(legacy_path)=='54ff43400142e5f3698beac6229b0326d4f347f176a750b9364e82ce438dc23c'
 source=legacy_path.read_text();old='cxf_result agent_llm_actions_from_response(';assert source.count(old)==1
 source=source.replace(old,'cxf_result jc_legacy_actions(',1)
 if kind=='diagnostic':
  source='#include <string.h>\n#include "json_compare.h"\n#undef memcpy\n#undef memmove\n#define memcpy jc_legacy_memcpy\n#define memmove jc_legacy_memmove\n'+source
  hooks=[('static cxf_result parse_one_call(JCur arr, uint32_t idx, AgentToolCall *out) {','call_decodes'),('static int j_str_copy(JCur *c, char *out, uint32_t cap, uint32_t *olen) {','string_decodes'),('static bool j_obj_key(JCur *c, const char *key, uint32_t klen) {','key_lookups')]
  for anchor,field in hooks:
   assert source.count(anchor)==1;source=source.replace(anchor,anchor+'\n    if(jc_legacy_stats)jc_legacy_stats->'+field+'++;',1)
  source=source.replace('        a.p = raw;','        if(jc_legacy_stats)jc_legacy_stats->argument_parses++;\n        a.p = raw;',1)
  source=source.replace('            *olen = w;','            if(jc_legacy_stats)jc_legacy_stats->legacy_decoded_bytes+=w;\n            *olen = w;',1)
 (out/'legacy.c').write_text(source)
 flags=['-O2','-g','-Wall','-Wextra','-I'+str(ROOT/'include'),'-I'+str(ROOT/'tests'),'-I'+str(deps/'simdjson'),'-I'+str(deps/'yyjson')]
 if kind=='diagnostic':flags+=['-DJC_DIAG']
 if kind=='san':flags+=['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer']
 commands=[]
 def compile(path,name,cpp=False,extra=()):
  target=out/(name+'.o');cmd=['c++' if cpp else 'cc','-std=c++17' if cpp else '-std=c11',*flags,*extra,'-c',str(path),'-o',str(target)]
  reused=False
  if name in ['simdjson','yyjson']:
   for prior in (ROOT/'build').glob('json-compare-*/build.json'):
    info=json.loads(prior.read_text())
    if info['kind']==kind and info['dependencies']==manifest:
     for old in info['commands']:
      candidate=Path(old[-1])
      if old[:-1]==cmd[:-1] and candidate.is_file():shutil.copyfile(candidate,target);reused=True;break
    if reused:break
  if not reused:subprocess.run(cmd,cwd=ROOT,check=True)
  commands.append(cmd);return target
 objects=[compile(out/'legacy.c','legacy'),compile(ROOT/'tests/json_compare.c','projection'),compile(ROOT/'tests/json_compare_yyjson.c','yy_adapter'),compile(ROOT/'tests/json_compare_simdjson.cpp','simd_adapter',True),compile(deps/'yyjson/yyjson.c','yyjson',False,['-DYYJSON_READER_DEPTH_LIMIT=65','-DYYJSON_DISABLE_NON_STANDARD=1']),compile(deps/'simdjson/simdjson.cpp','simdjson',True),compile(ROOT/'tests/agent_http.c','http'),compile(ROOT/'tests/agent_policy.c','policy'),compile(ROOT/'tests/bench_json_compare.c','bench'),compile(ROOT/'tests/json_compare_cli.c','cli')]
 cmd=['c++',*flags,'-o',str(out/'json_compare'),*map(str,objects),'-lm'];subprocess.run(cmd,cwd=ROOT,check=True);commands.append(cmd)
 if cli:
  subprocess.run(['make','build/agentctl'],cwd=ROOT,check=True)
  line=next(s for s in subprocess.check_output(['make','-Bn','build/agentctl'],cwd=ROOT,text=True).splitlines() if ' -o build/agentctl ' in s)
  base=shlex.split(line);core=[ROOT/s for s in base if s.endswith('.o') and s not in ['tests/agent_llm.o','tests/agent_json.o','tests/agent_yyjson.o']]
  if kind=='san':core=[compile(p.with_suffix('.c'),'core_'+str(p.relative_to(ROOT)).replace('/','_').replace('.','_')) for p in core]
  ctl=compile(ROOT/'tests/agentctl.c','agentctl',False,['-DCXF_SEGMENT_TEST']);cfg=compile(ROOT/'tests/agentctl_config.c','config')
  shared=[out/(n+'.o') for n in ['legacy','projection','yy_adapter','simd_adapter','yyjson','simdjson']]
  for backend in range(3):
   adapter=compile(ROOT/'tests/json_compare_cli.c','cli'+str(backend),False,['-DJC_CLI_BACKEND='+str(backend)])
   cmd=['c++',*flags,'-o',str(out/('agentctl-'+str(backend))),*map(str,core+shared+[ctl,cfg,adapter]),'-lm'];subprocess.run(cmd,cwd=ROOT,check=True);commands.append(cmd)
 (out/'build.json').write_text(json.dumps({'kind':kind,'commands':commands,'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'tests').glob('json_compare*') if p.is_file()},'legacy_original_sha256':sha(legacy_path),'dependencies':manifest},indent=2)+'\n');print('Built '+kind+' JSON comparison binary')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fetch',type=Path);ap.add_argument('--build',type=Path);ap.add_argument('--deps',type=Path);ap.add_argument('--kind',choices=['timing','diagnostic','san'],default='timing');ap.add_argument('--cli',action='store_true');args=ap.parse_args()
 if args.fetch:fetch(args.fetch)
 if args.build:
  if not args.deps:ap.error('--deps required')
  build(args.build,args.deps,args.kind,args.cli)
if __name__=='__main__':main()
