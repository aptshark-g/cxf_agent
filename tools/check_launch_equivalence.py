#!/usr/bin/env python3
"""Finite differential coverage for E70 bounded unions, plus real OS gates elsewhere."""
import argparse,json,re,subprocess,tempfile
from pathlib import Path
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--before',type=Path,required=True);ap.add_argument('--after',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
 with tempfile.TemporaryDirectory(prefix='cxf-launch-pattern-') as d:
  patterns=[]
  for p in [a.before,a.after]:patterns.append(subprocess.check_output([str(p.resolve()),d],text=True).splitlines())
  base=['.env','.env.local','.ENV.PROD','key','keys.yml','secret','secrets.toml','credentials.json','id_rsa','ID_ED25519.pub','server.pem','agentctl.json','agentctl.example.json','.workbuddy/config','.ssh/id_rsa','.git/config','ordinary.c','monkey.txt','keynote.c','public.txt','local.json','a.local.json','config.local.toml']
  paths=sorted(set(prefix+name+suffix for prefix in ['', 'a/','a/b/','/tmp/ws/'] for name in base for suffix in ['', '/child','.bak','x','/../ordinary']))
  before,after=[[re.compile(p) for p in group] for group in patterns];mismatch=[];denied=0
  for p in paths:
   x=any(r.search(p) for r in before);y=any(r.search(p) for r in after);denied+=x
   if x!=y:mismatch.append(p)
  result=dict(paths=len(paths),denied=denied,before_patterns=len(before),after_patterns=len(after),max_group_bytes=max(len(p.encode()) for p in patterns[1]),mismatches=len(mismatch),passed=not mismatch,note='Python regex differential is finite; actual Seatbelt file/network tests remain separate. No input paths or private profile text published.')
  assert not mismatch; a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
