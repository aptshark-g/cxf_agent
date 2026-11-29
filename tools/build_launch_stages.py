#!/usr/bin/env python3
"""E70 diagnostic-only stages; original profile and default objects unchanged."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from build_sandbox_group_candidate import OLD,NEW
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(base,out,san=False,grouped=False):
 base=base.resolve();out.mkdir(parents=True,exist_ok=False);out=out.resolve();info=json.loads((base/'build.json').read_text());assert info['sanitized']==san
 assert all(sha(ROOT/p)==h for p,h in info['sources'].items())
 flags=info['commands'][0][1:info['commands'][0].index('-c')];commands=[]
 def run(c):subprocess.run(c,check=True);commands.append(c)
 def obj(p,name,extra=[]):
  o=out/(name+'.o');run(['cc',*flags,*extra,'-c',str(p),'-o',str(o)]);return str(o)
 for name,src,libs in [('payload','tests/launch_stages_payload.c',[]),('sandbox-stage','tests/launch_stages_sandbox.c',['-lsandbox']),('driver','tests/launch_stages_driver.c',[])]:run(['cc',*flags,str(ROOT/src),*libs,'-o',str(out/name)])
 s=(ROOT/'tests/agent_basic.c').read_text()
 def replace(a,b):
  nonlocal s
  assert s.count(a)==1,a;s=s.replace(a,b)
 replace('#include "agent_basic.h"','#include "agent_basic.h"\nextern const char *ls_launcher;\nextern void ls_collect(const char *);\nextern pid_t ls_waitpid(pid_t,int *,int);')
 replace('    if(sandbox_rc!=CXF_OK)return sandbox_rc;','    if(sandbox_rc!=CXF_OK)return sandbox_rc;\n    if(ls_launcher&&!strcmp(job.executable,"/usr/bin/sandbox-exec")){job.executable=ls_launcher;job.argv[0]=(char *)ls_launcher;}')
 s=s.replace('waitpid(','ls_waitpid(').replace('extern pid_t ls_ls_waitpid','extern pid_t ls_waitpid')
 replace('    uint64_t cleanup=trace_ns();','    ls_collect(job.tmp);\n    uint64_t cleanup=trace_ns();');(out/'basic.c').write_text(s)
 basic=obj(out/'basic.c','basic');probe=obj(ROOT/'tools/probe_launch_stages.c','probe');helper=obj(ROOT/'tools/probe_launch_stages.c','helper',['-DLAUNCH_PROBE_NO_MAIN',f'-DLAUNCH_TEST_LAUNCHER="{out}/sandbox-stage"'])
 ctl=next(c[:] for c in info['commands'] if c[-1]==str(base/'current-agentctl'));old=next(c[-1] for c in info['commands'] if '-c' in c and c[c.index('-c')+1]==str(ROOT/'tests/agent_basic.c') and c[-1] in ctl)
 if grouped:
  sb=(ROOT/'tests/agent_sandbox.c').read_text();assert sb.count(OLD)==1;source=out/'sandbox_grouped.c';source.write_text(sb.replace(OLD,NEW));sb_obj=obj(source,'sandbox_grouped')
  original=next(c[-1] for c in info['commands'] if '-c' in c and c[c.index('-c')+1]==str(ROOT/'tests/agent_sandbox.c') and c[-1] in ctl);ctl=[sb_obj if v==original else v for v in ctl]
  normal=ctl[:];normal[-1]=str(out/'agentctl-grouped');run(normal)
  # Current C policy/profile gate against the same grouped implementation.
  unit=obj(ROOT/'tests/test_agent_sandbox.c','sandbox_unit');core_unit=[v for v in ctl[1:] if v.endswith('.o') and v not in [str(base/'ctl.o'),str(base/'config.o')]]
  run(['cc',*flags,*core_unit,unit,'-lm','-o',str(out/'test-sandbox-grouped')])
 # Public numeric comparison uses original pattern extraction helper.
 patterns=obj(ROOT/'tools/probe_sandbox_patterns.c','patterns');pattern_core=[v for v in ctl[1:] if v.endswith('.o') and v not in [str(base/'ctl.o'),str(base/'config.o')]]
 run(['cc',*flags,*pattern_core,patterns,'-lm','-o',str(out/'patterns')])
 core=[v for v in ctl[1:] if v.endswith('.o') and v not in [str(base/'ctl.o'),str(base/'config.o')]]
 core=[basic if v==old else v for v in core]
 run(['cc',*flags,*core,probe,'-lm','-o',str(out/'probe')])
 cli=[basic if v==old else v for v in ctl];cli[-1]=str(out/'agentctl-sandbox-stage');cli[-2:-2]=[helper];run(cli)
 sources={**info['sources'],**{p:sha(ROOT/p) for p in ['tests/launch_stages.h','tests/launch_stages_payload.c','tests/launch_stages_sandbox.c','tests/launch_stages_driver.c','tools/probe_launch_stages.c','tools/build_launch_stages.py','tools/build_sandbox_group_candidate.py']}}
 (out/'build.json').write_text(json.dumps(dict(sanitized=san,commands=commands,sources=sources,generated_sha256=sha(out/'basic.c'),binaries={p.name:sha(p) for p in out.iterdir() if p.is_file() and not p.suffix}),indent=2)+'\n');print('Built E70 trusted stage probes; default unchanged')
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--base',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--sanitize',action='store_true');ap.add_argument('--grouped',action='store_true');a=ap.parse_args();build(a.base,a.out,a.sanitize,a.grouped)
