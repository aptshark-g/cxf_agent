#!/usr/bin/env python3
"""Offline pure-C E67 builds against the frozen pre-migration fixture."""
import argparse,hashlib,json,shlex,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(out,san=False):
    out.mkdir(parents=True,exist_ok=False);out=out.resolve();commands=[]
    lock=json.loads((ROOT/'third_party/yyjson/UPSTREAM.json').read_text())
    for row in lock['files']:assert sha(ROOT/'third_party'/row['path'])==row['sha256']
    flags=['-std=c11','-O1' if san else '-O2','-g','-Wall','-Wextra','-Wpedantic','-I'+str(ROOT/'include'),'-I'+str(ROOT/'tests')]
    if san:flags+=['-fsanitize=address,undefined','-fno-omit-frame-pointer']
    sources={}
    def run(cmd):commands.append(cmd);subprocess.run(cmd,cwd=ROOT,check=True)
    def obj(path,name,extra=()):
        path=Path(path);sources[str(path.relative_to(ROOT))]=sha(path);dest=out/(name+'.o')
        run(['cc',*flags,*extra,'-c',str(path),'-o',str(dest)]);return str(dest)
    line=next(s for s in subprocess.check_output(['make','-Bn','build/agentctl'],cwd=ROOT,text=True).splitlines() if ' -o build/agentctl ' in s)
    names=[s for s in shlex.split(line) if s.endswith('.o') and s not in ['tests/agent_llm.o','tests/agent_json.o','tests/agent_yyjson.o']]
    core=[obj(ROOT/Path(n).with_suffix('.c'),'base'+str(i)) for i,n in enumerate(names)]
    old=ROOT/'tests/fixtures/agent_llm_legacy_20261113.c';assert sha(old)=='54ff43400142e5f3698beac6229b0326d4f347f176a750b9364e82ce438dc23c'
    legacy=obj(old,'legacy');llm=obj(ROOT/'tests/agent_llm.c','llm');projection=obj(ROOT/'tests/agent_json.c','json');yy=obj(ROOT/'tests/agent_yyjson.c','yyjson')
    ctl=obj(ROOT/'tests/agentctl.c','ctl');fault=obj(ROOT/'tests/agentctl.c','ctl_fault',['-DCXF_SEGMENT_TEST']);cfg=obj(ROOT/'tests/agentctl_config.c','config')
    probe=obj(ROOT/'tests/bench_json_default.c','probe')
    for mode,items in [('before',[legacy]),('current',[llm,projection,yy])]:
        for name,tail in [('agentctl',[ctl,cfg]),('agentctl-fault',[fault,cfg]),('probe',[probe])]:
            run(['cc',*flags,*core,*items,*tail,'-lm','-o',str(out/(mode+'-'+name))])
    diagnostic=obj(ROOT/'tests/agent_json.c','json_diag',['-DCXF_JSON_TEST'])
    probe_diag=obj(ROOT/'tests/bench_json_default.c','probe_diag',['-DCXF_JSON_TEST'])
    unit=obj(ROOT/'tests/test_json_default.c','unit',['-DCXF_JSON_TEST'])
    run(['cc',*flags,diagnostic,yy,probe_diag,'-lm','-o',str(out/'current-diagnostic')])
    run(['cc',*flags,diagnostic,yy,unit,'-lm','-o',str(out/'test-json-default')])
    protocol=obj(ROOT/'tests/test_llm.c','protocol')
    run(['cc',*flags,*core,llm,projection,yy,protocol,'-lm','-o',str(out/'test-llm')])
    for p in [ROOT/'tests/agent_json.h',ROOT/'tests/agent_llm.h',*(ROOT/'third_party/yyjson').iterdir()]:
        if p.is_file():sources[str(p.relative_to(ROOT))]=sha(p)
    (out/'build.json').write_text(json.dumps({'sanitized':san,'commands':commands,'sources':sources,'binaries':{p.name:sha(p) for p in out.iterdir() if p.is_file() and p.suffix==''}},indent=2)+'\n')
    print('Built pure-C baseline/default, diagnostic and test binaries')
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--sanitize',action='store_true');a=ap.parse_args();build(a.out,a.sanitize)
if __name__=='__main__':main()
