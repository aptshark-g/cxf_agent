#!/usr/bin/env python3
"""E69 disjoint stage summaries; nested spans are never added twice."""
import argparse,json,statistics
from pathlib import Path
def stats(v):return dict(n=len(v),median=statistics.median(v),min=min(v),max=max(v))
def parts(r):
 p={k:r[k] for k in ['full_cli_ms','popen_call_ms','provider_ms','tool_ms','test_ms']}
 p['other_ms']=r['full_cli_ms']-r['provider_ms']-r['tool_ms']
 for k in ['before_main_ms','startup_ms','task_scope_ms','exit_capture_ms']:
  if k in r:p[k]=r[k]
 h=r['profiles']['http']
 if h:
  p['http_ms']=sum(x['wall'][5]-x['wall'][0] for x in h)/1e6
  p['http_cpu_ms']=sum(x['cpu'][5]-x['cpu'][0] for x in h)/1e6
  if all('net' in x for x in h):
   p['resolver_ms']=sum(x['net'][1]-x['net'][0] for x in h)/1e6
   p['socket_connect_ms']=sum(x['net'][3]-x['net'][2] for x in h)/1e6
  p['provider_outside_http_ms']=p['provider_ms']-p['http_ms']
  for i,k in enumerate(['header','connect','send','receive','response_check']):
   p[k+'_ms']=sum(x['wall'][i+1]-x['wall'][i] for x in h)/1e6;p[k+'_cpu_ms']=sum(x['cpu'][i+1]-x['cpu'][i] for x in h)/1e6
  p['to_first_byte_ms']=sum(x['first_ns']-x['wall'][3] for x in h)/1e6
  p['last_byte_to_eof_ms']=sum(x['eof_ns']-x['last_ns'] for x in h)/1e6
  p['fixture_body_to_sent_ms']=sum(x['sent_ns']-x['body_ready_ns'] for x in r['server_rows'])/1e6
  p['fixture_cpu_ms']=sum(x['cpu_ns'] for x in r['server_rows'])/1e6
  p['send_to_server_body_ms']=sum(s['body_ready_ns']-x['wall'][3] for x,s in zip(h,r['server_rows']))/1e6
  p['server_sent_to_last_byte_ms']=sum(x['last_ns']-s['sent_ns'] for x,s in zip(h,r['server_rows']))/1e6
  p['server_sent_to_eof_ms']=sum(x['eof_ns']-s['sent_ns'] for x,s in zip(h,r['server_rows']))/1e6
 for x in r['profiles']['tool']:
  p.update(prepare_ms=x['prepare_ns']/1e6,cleanup_ms=x['cleanup_ns']/1e6,tool_parent_cpu_ms=x['parent_cpu_ns']/1e6,tool_child_cpu_ms=x['child_cpu_ns']/1e6,spawn_ms=(x['spawn_end_raw_ns']-x['spawn_begin_raw_ns'])/1e6,eof_wait_ms=(x['reaped_raw_ns']-x['eof_raw_ns'])/1e6,launch_to_main_ms=(x['child_enter_raw_ns']-x['spawn_begin_raw_ns'])/1e6,body_ms=(x['child_end_raw_ns']-x['child_enter_raw_ns'])/1e6,body_cpu_ms=x['child_body_cpu_ns']/1e6)
 return p
def pairs(rows,a,b,fixture=None):
 result=[]
 for r in rows:
  if r['arm']!=a or r['warmup'] or (fixture and r['fixture']!=fixture):continue
  s=next(s for s in rows if (s.get('stage'),s['run'],s['case'],s['block'],s['fixture'],s['arm'])==(r.get('stage'),r['run'],r['case'],r['block'],r['fixture'],b))
  x,y=parts(r),parts(s);result.append(dict(stage=r.get('stage','fresh'),run=r['run'],case=r['case'],block=r['block'],fixture=r['fixture'],comparison=b+'-'+a,**{k+'_delta':y[k]-x[k] for k in x.keys()&y.keys()}))
 return result
def grouped(rows,keys):
 result=[]
 for key in sorted(set(tuple(r[k] for k in keys) for r in rows)):
  group=[r for r in rows if tuple(r[k] for k in keys)==key];fields=set.intersection(*(set(r) for r in group));numeric=[k for k in fields if k not in keys and isinstance(group[0][k],(int,float)) and not isinstance(group[0][k],bool) and k not in ['run','block','order']]
  result.append(dict(zip(keys,key),n=len(group),**{k:stats([r[k] for r in group]) for k in numeric}))
 return result
def summarize(e):
 stages=[dict(**{k:r[k] for k in ['stage','case','arm','fixture','run','block','warmup','order']},**parts(r)) for r in e['diagnostic_rows']]
 dp=pairs(e['diagnostic_rows'],'poll','event');fp=pairs(e['rows'],'poll','event_A');aa=pairs(e['rows'],'event_A','event_B')
 candidate=pairs(e['rows'],'event_A','event_new')
 observer=pairs(e.get('observer_rows',[]),'event_plain','event_observed')
 return dict(stages=stages,diagnostic_summary=grouped([r for r in stages if not r['warmup']],['stage','case','fixture','arm']),diagnostic_pairs=dp,diagnostic_pair_summary=grouped(dp,['stage','case','fixture']),fresh_pairs=fp,fresh_summary=grouped(fp,['run','case']),aa_pairs=aa,aa_summary=grouped(aa,['run','case']),candidate_pairs=candidate,candidate_summary=grouped(candidate,['run','case']),observer_pairs=observer,observer_summary=grouped(observer,['case']),regressions=sum(r['full_cli_ms_delta']>0 for r in fp),aa_regressions=sum(r['full_cli_ms_delta']>0 for r in aa),candidate_regressions=sum(r['full_cli_ms_delta']>0 for r in candidate))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('evidence',type=Path);a=ap.parse_args();print(json.dumps(summarize(json.loads(a.evidence.read_text())),indent=2))
