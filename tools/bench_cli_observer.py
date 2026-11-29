#!/usr/bin/env python3
"""E69 separate same-load observer overhead; both arms use secure EOF events."""
import argparse,json
from pathlib import Path
from bench_cli_latency import one,write
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--build',type=Path,required=True);ap.add_argument('--plain',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=False);rows=[]
 for case in ['read','scan']:
  for block in range(9):
   group=[]
   for order,index in enumerate([block%2,1-block%2]):
    arm=['event_plain','event_observed'][index];binary=[a.plain,a.build/'agentctl-profile'][index]
    r=one(a.build,a.out/f'{case}-{block}-{arm}',a.out/f'workspace-{case}',case,arm,binary,'process',bool(index));r.update(run=0,block=block,warmup=block<2,order=order);rows.append(r);group.append(r)
    with (a.out/'rows.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
   assert group[0]['request_body_sha256']==group[1]['request_body_sha256']
  print('observer control '+case,flush=True)
 write(a.out/'summary.json',dict(rows=rows))
if __name__=='__main__':main()
