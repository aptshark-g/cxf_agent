#!/usr/bin/env python3
"""Same-load JSON correctness/performance fixtures; independent Python oracle.

No real model, deployment configuration, credentials or application captures.
"""
import argparse,decimal,hashlib,json,os,statistics,struct,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BACKENDS=['legacy','simdjson','yyjson']
class Object(list):pass
def load(raw):
 def constant(_):raise ValueError('non-standard constant')
 return json.loads(raw.decode('utf-8'),object_pairs_hook=Object,parse_float=decimal.Decimal,parse_constant=constant)
def get(obj,key,default=None):
 if not isinstance(obj,Object):raise ValueError('object required')
 values=[v for k,v in obj if k==key]
 if len(values)>1:raise ValueError('duplicate protocol key')
 return values[0] if values else default
def verify_text(value):
 if isinstance(value,str):value.encode('utf-8')
 elif isinstance(value,Object):
  for k,v in value:k.encode('utf-8');verify_text(v)
 elif type(value)==list:
  for v in value:verify_text(v)
def depth(value,n=0):
 if n>64:raise ValueError('depth')
 if isinstance(value,Object):
  for _,v in value:depth(v,n+1)
 elif type(value)==list:
  for v in value:depth(v,n+1)
def action(name,args,kind=0):
 name=name.encode();args=args.encode();return bytes([kind])+struct.pack('<II',len(name),len(args))+name+args
def oracle(raw):
 try:
  if len(raw)>65536:return None
  root=load(raw);verify_text(root);depth(root)
  choices=get(root,'choices')
  if type(choices)!=list or not choices:return None
  msg=get(choices[0],'message');role=get(msg,'role','assistant')
  if role!='assistant':return None
  calls=get(msg,'tool_calls');content=get(msg,'content')
  if content is not None and not isinstance(content,str):return None
  if calls is not None:
   if type(calls)!=list or not 1<=len(calls)<=8:return None
   result=b''
   for call in calls:
    if get(call,'type','function')!='function':return None
    fn=get(call,'function');name=get(fn,'name');wrapper=get(fn,'arguments')
    if not isinstance(name,str) or not name or len(name.encode())>=64 or any(ord(c)<=32 or ord(c)>=127 or c=='|' for c in name):return None
    if not isinstance(wrapper,str) or len(wrapper.encode())>1024:return None
    args_obj=load(wrapper.encode())
    if not isinstance(args_obj,Object) or len(args_obj)!=1 or args_obj[0][0]!='args':return None
    args=get(args_obj,'args')
    if not isinstance(args,str) or '\0' in args or len(args.encode())>=1024:return None
    result+=action(name,args)
   return result if len(result)<=16384 else None
  if not isinstance(content,str) or not content or '\0' in content:return None
  text=content
  if not text.startswith(('CALL|','DONE')):text='DONE\n'+text
  head,sep,body=text.partition('\n');head=head.removesuffix('\r')
  if body.endswith('\r\n'):body=body[:-2]
  elif body.endswith('\n'):body=body[:-1]
  if head=='DONE':return action('',body,1)
  if head.startswith('CALL|') and head[5:]:return action(head[5:],body)
 except (ValueError,TypeError,UnicodeError,AttributeError,OverflowError):return None
 return None
def wire(message,**extra):return json.dumps(dict(extra,choices=[{'message':message}]),ensure_ascii=False,separators=(',',':')).encode()
def calls(items):return {'role':'assistant','content':'','tool_calls':[{'id':'c'+str(i),'type':'function','function':{'name':name,'arguments':json.dumps({'args':args},ensure_ascii=False,separators=(',',':'))}} for i,(name,args) in enumerate(items)]}
def fixtures(out):
 out.mkdir(parents=True,exist_ok=False);cases=[]
 perf={
  'text_ascii':wire({'role':'assistant','content':'A complete local observation.'}),
  'text_utf8':wire({'role':'assistant','content':'中文与emoji😀，保留原始字节。'*80}),
  'one_call':wire(calls([('fs.read','unit.c')])),
  'escaped_call':wire(calls([('fs.write_apply','unit.c\nint main(void) { puts("中文\\path"); }\n')])),
  'eight_calls':wire(calls([('fs.read',f'file-{i}.txt') for i in range(8)])),
  'segment_three':wire(calls([('task.segment',json.dumps({'revision':1,'from':0,'steps':[{'tool':'fs.append','args':'audit.log\nPREFIX\n'},{'tool':'test.run','args':''},{'tool':'fs.append','args':'audit.log\nSUFFIX\n'}]},separators=(',',':')))])),
  'metadata8k':wire(calls([('fs.read','unit.c')]),metadata='x'*8192),
  'metadata48k':wire(calls([('fs.read','unit.c')]),metadata='中'*16000)}
 valid=dict(perf)
 valid['escaped_protocol_key']=perf['one_call'].replace(b'"choices"',b'"\\u0063hoices"')
 valid['name63']=wire(calls([('n'*63,'x')]))
 valid['wrapper1024']=wire(calls([('fs.read','B'*1013)]))
 valid['reordered_function']=b'{"choices":[{"message":{"tool_calls":[{"function":{"arguments":"{\\"args\\":\\"unit.c\\"}","name":"fs.read"}}],"content":"","role":"assistant"}}]}'
 valid['content_after_calls']=wire(dict(reversed(list(calls([('fs.read','unit.c')]).items()))))
 valid['big_number_metadata']=b'{"number":1234567890123456789012345678901234567890,"choices":[{"message":{"content":"Hello"}}]}'
 valid['paired_surrogate_args']=wire({'role':'assistant','tool_calls':[{'function':{'name':'fs.write_apply','arguments':json.dumps({'args':'unicode.txt\n中文😀\n'},ensure_ascii=True,separators=(',',':'))}}]})
 valid['depth63_value']=b'{"metadata":'+b'['*63+b'0'+b']'*63+b','+perf['one_call'][1:]
 valid['depth64_empty']=b'{"metadata":'+b'['*64+b']'*64+b','+perf['one_call'][1:]
 invalid={
  'empty':b'', 'empty_object':b'{}','empty_choices':b'{"choices":[]}',
  'trailing_junk':perf['one_call']+b'x','trailing_object':perf['one_call']+b'{}',
  'malformed_late_metadata':perf['one_call'][:-1]+b',"late":"\\q"}',
  'truncated_root':perf['one_call'][:-1],
  'invalid_utf8_metadata':b'{"metadata":"\xc0\xaf",'+perf['one_call'][1:],
  'invalid_escape_metadata':b'{"metadata":"\\q",'+perf['one_call'][1:],
  'unpaired_surrogate_metadata':b'{"metadata":"\\ud800",'+perf['one_call'][1:],
  'raw_control_metadata':b'{"metadata":"a\x01b",'+perf['one_call'][1:],
  'leading_zero':b'{"number":01,'+perf['one_call'][1:],
  'invalid_exponent':b'{"number":1e,'+perf['one_call'][1:],
  'invalid_literal':b'{"bool":truX,'+perf['one_call'][1:],
  'nan':b'{"number":NaN,'+perf['one_call'][1:],
  'duplicate_choices':b'{"choices":[], '+perf['one_call'][1:],
  'duplicate_name':perf['one_call'].replace(b'"name":"fs.read"',b'"name":"fs.read","name":"fs.write_apply"'),
  'duplicate_arguments':perf['one_call'].replace(b'"name":"fs.read"',b'"name":"fs.read","arguments":"{}"'),
  'duplicate_content':b'{"choices":[{"message":{"content":"A","content":"B"}}]}',
  'bad_role':wire({'role':'user','content':'Hello'}),
  'bad_content_type':wire({'role':'assistant','content':[]}),
  'empty_calls':wire(calls([])),'nine_calls':wire(calls([('fs.read','unit.c')]*9)),
  'name64':wire(calls([('n'*64,'x')])),'name_space':wire(calls([('fs. read','x')])),
  'argument_nul':wire(calls([('fs.read','unit.c\0other')])),
  'wrapper_too_big':wire(calls([('fs.read','B'*1014)])),
  'inner_duplicate_args':wire({'tool_calls':[{'function':{'name':'fs.read','arguments':'{"args":"A","args":"B"}'}}]}),
  'inner_unknown_field':wire({'tool_calls':[{'function':{'name':'fs.read','arguments':'{"args":"A","extra":1}'}}]}),
  'inner_invalid_json':wire({'tool_calls':[{'function':{'name':'fs.read','arguments':'{"args":"A",}'}}]}),
  'depth80':b'{"metadata":'+b'['*80+b'0'+b']'*80+b','+perf['one_call'][1:],
  'depth64_value_over_budget':b'{"metadata":'+b'['*64+b'0'+b']'*64+b','+perf['one_call'][1:],
  'partial_batch':perf['eight_calls'][:-7]}
 for name,raw in list(valid.items())+list(invalid.items()):
  expected=oracle(raw);assert (expected is not None)==(name in valid),name
  path=out/(name+'.json');path.write_bytes(raw);(out/(name+'.act')).write_bytes(expected or b'')
  cases.append({'case':name,'valid':name in valid,'performance':name in perf,'input_bytes':len(raw),'output_bytes':len(expected or b''),'input_sha256':hashlib.sha256(raw).hexdigest()})
 (out/'manifest.json').write_text(json.dumps(cases,indent=2)+'\n');return cases
def invoke(binary,folder,case,backend,layout=0,cold=0,iterations=1,blocks=1,mode='verify'):
 cmd=[str(binary.resolve()),str(folder/(case+'.json')),str(folder/(case+'.act')),str(backend),str(layout),str(cold),str(iterations),str(blocks),mode]
 if mode=='verify':cmd += [str(folder/'one_call.json'),str(folder/'one_call.act')]
 p=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
 if p.returncode:raise RuntimeError(f'comparison process failed: {case}/{BACKENDS[backend]}/{mode}, exit={p.returncode}; '+p.stderr[:200])
 return [json.loads(s) for s in p.stdout.splitlines() if s]
def correctness(binary,folder,out):
 cases=json.loads((folder/'manifest.json').read_text());rows=[]
 for c in cases:
  for b in range(3):
   r=invoke(binary,folder,c['case'],b)[0];r.update(case=c['case'],expected_valid=c['valid'],backend_name=BACKENDS[b]);rows.append(r)
   print(json.dumps(r),flush=True)
 cuts=[]
 for name in ['one_call','escaped_call','segment_three','paired_surrogate_args']:
  for b in range(3):r=invoke(binary,folder,name,b,mode='cuts')[0];r.update(case=name,backend_name=BACKENDS[b]);cuts.append(r)
 capacities=[dict(invoke(binary,folder,'eight_calls',b,mode='capacity')[0],backend_name=BACKENDS[b]) for b in range(3)]
 data={'cases':rows,'cuts':cuts,'capacities':capacities,'implementation':invoke(binary,folder,'one_call',1,mode='implementation')[0],'source_binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()};out.write_text(json.dumps(data,indent=2)+'\n');return data
def measure(binary,diagnostic,folder,out):
 if out.exists():raise ValueError('fresh performance output directory required')
 out.mkdir(parents=True,mode=0o700);cases=[r for r in json.loads((folder/'manifest.json').read_text()) if r['performance']];rows=[];diags=[];memory=[]
 def record(name,row):
  with (out/(name+'.jsonl')).open('a') as f:f.write(json.dumps(row,separators=(',',':'))+'\n')
 for c in cases:
  name=c['case']
  for layout in range(2):
   for cold in range(2):
    for block in range(11):
     sequence=[(b+block)%3 for b in range(3)]
     for order,b in enumerate(sequence):
      row=invoke(binary,folder,name,b,layout,cold,200,1,'timing')[0]
      row.update(kind='json_parse',case=name,backend_name=BACKENDS[b],layout='padded' if layout else 'tight',lifecycle='cold' if cold else 'steady',block=block,warmup=block<2,order=order,input_bytes=c['input_bytes'],output_bytes=c['output_bytes']);rows.append(row);record('timing',row)
   for b in range(3):
    d=invoke(diagnostic,folder,name,b,layout,mode='diagnostic')[0];d.update(case=name,backend_name=BACKENDS[b],layout='padded' if layout else 'tight');diags.append(d);record('diagnostics',d)
    for rep in range(3):
     m=invoke(binary,folder,name,b,layout,mode='memory')[0];m.update(case=name,backend_name=BACKENDS[b],layout='padded' if layout else 'tight',rep=rep);memory.append(m);record('memory',m)
  (out/'progress.json').write_text(json.dumps({'completed_case':name,'timing_rows':len(rows),'diagnostic_rows':len(diags),'memory_rows':len(memory)},indent=2)+'\n');print('measured '+name,flush=True)
 (out/'summary.json').write_text(json.dumps({'rows':rows,'diagnostics':diags,'memory':memory,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'diagnostic_binary_sha256':hashlib.sha256(diagnostic.read_bytes()).hexdigest()},indent=2)+'\n')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixtures',type=Path);ap.add_argument('--binary',type=Path);ap.add_argument('--correctness',type=Path);ap.add_argument('--measure',type=Path);ap.add_argument('--diagnostic',type=Path);ap.add_argument('--out',type=Path);args=ap.parse_args()
 if args.fixtures:print('Created',len(fixtures(args.fixtures)),'independent-oracle cases')
 if args.correctness:
  if not args.binary or not args.out:ap.error('--binary and --out required')
  correctness(args.binary,args.correctness,args.out)
 if args.measure:
  if not args.binary or not args.diagnostic or not args.out:ap.error('--binary --diagnostic --out required')
  measure(args.binary,args.diagnostic,args.measure,args.out)
if __name__=='__main__':main()
