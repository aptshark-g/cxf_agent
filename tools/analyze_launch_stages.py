#!/usr/bin/env python3
"""E70 stage accounting; no invented signing or scheduler-only duration."""
import argparse,json,statistics
from pathlib import Path
from analyze_cli_latency import grouped
def parts(r):
 x=r['profiles'];p=x['parent'];b=x.get('payload',{});v=dict(tool_ms=p['wall_ns']/1e6,prepare_ms=p['prepare_ns']/1e6,cleanup_ms=p['cleanup_ns']/1e6,spawn_ms=(p['spawn_end_ns']-p['spawn_begin_ns'])/1e6,eof_wait_ms=(p['reaped_ns']-p['eof_ns'])/1e6,child_cpu_ms=p['child_cpu_ns']/1e6,full_process_ms=r['full_process_ms'])
 if b:
  v.update(launch_to_main_ms=(b['main']['wall_ns']-p['spawn_begin_ns'])/1e6,ctor_to_main_ms=(b['main']['wall_ns']-b['ctor_ns'])/1e6,body_ms=(b['end']['wall_ns']-b['main']['wall_ns'])/1e6,body_cpu_ms=(b['end']['cpu_ns']-b['main']['cpu_ns'])/1e6,main_cpu_ms=b['main']['cpu_ns']/1e6,main_runnable_ms=b['main']['runnable_ns']/1e6,images=b['images'])
 if 'sandbox' in x:
  s=x['sandbox'];v.update(launcher_to_main_ms=(s['main']['wall_ns']-p['spawn_begin_ns'])/1e6,apply_ms=(s['after']['wall_ns']-s['before']['wall_ns'])/1e6,apply_cpu_ms=(s['after']['cpu_ns']-s['before']['cpu_ns'])/1e6,apply_runnable_ms=(s['after']['runnable_ns']-s['before']['runnable_ns'])/1e6,after_apply_to_payload_ms=(b['main']['wall_ns']-s['after']['wall_ns'])/1e6)
 if 'driver' in x:
  s=x['driver'];v.update(prefix_to_driver_ms=(s['main']['wall_ns']-p['spawn_begin_ns'])/1e6,inner_launch_ms=(b['main']['wall_ns']-s['begin']['wall_ns'])/1e6,inner_spawn_ms=(s['spawned']['wall_ns']-s['begin']['wall_ns'])/1e6,inner_child_cpu_ms=s['child_cpu_ns']/1e6)
 return v
def paired(rows,a,b,stage=False):
 result=[]
 for r in rows:
  if r['mode']!=a or r.get('warmup'):continue
  s=next(s for s in rows if (s.get('stage'),s.get('run'),s.get('case'),s['block'],s['mode'])==(r.get('stage'),r.get('run'),r.get('case'),r['block'],b))
  x,y=(parts(r),parts(s)) if stage else (r,s);keys=[k for k in x if k.endswith('_ms') and k in y]
  result.append(dict(run=r.get('run',0),case=r.get('case','scan'),block=r['block'],stage=r.get('stage','fresh'),comparison=b+'-'+a,**{k+'_delta':y[k]-x[k] for k in keys}))
 return result
def summarize(e):
 stages=[dict(stage=r['stage'],mode=r['mode'],block=r['block'],warmup=r['warmup'],**parts(r)) for r in e['diagnostic_rows']]
 cold=[dict(mode=r['mode'],block=r['block'],repeat=r['repeat'],**parts(r)) for r in e['cold_rows']]
 p=paired(e['rows'],'plain_A','grouped');aa=paired(e['rows'],'plain_A','plain_B')
 return dict(stages=stages,diagnostic_summary=grouped([r for r in stages if not r['warmup']],['stage','mode']),cold_summary=grouped(cold,['mode','repeat']),pairs=p,pair_summary=grouped(p,['run','case']),aa_pairs=aa,aa_summary=grouped(aa,['run','case']),regressions=sum(r['full_cli_ms_delta']>0 for r in p))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('evidence',type=Path);a=ap.parse_args();print(json.dumps(summarize(json.loads(a.evidence.read_text())),indent=2))
