#!/usr/bin/env python3
"""E69: HTTP/lifecycle/tool clocks, identical default JSON objects, no allocator observer."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(out,base,numeric=False):
 out.mkdir(parents=True,exist_ok=False);out=out.resolve();base=base.resolve();info=json.loads((base/'build.json').read_text());assert not info['sanitized']
 assert all(sha(ROOT/p)==h for p,h in info['sources'].items())
 flags=info['commands'][0][1:info['commands'][0].index('-c')];commands=[]
 def replace(s,a,b):assert s.count(a)==1,a;return s.replace(a,b)
 def obj(p,name):
  dest=out/(name+'.o');cmd=['cc',*flags,'-c',str(p),'-o',str(dest)];subprocess.run(cmd,check=True);commands.append(cmd);return str(dest)
 http_source=ROOT/('tests/fixtures/agent_http_numeric_20261113.c' if numeric else 'tests/agent_http.c')
 if numeric:assert sha(http_source)=='fbd2413d5cea6090f0b1f13ffb85167fae0cd51f8b9e954ccebd681ef092cdec'
 s=http_source.read_text();s=replace(s,'#include "agent_http.h"','#include "agent_http.h"\n#include "cli_latency_profile.h"')
 s=replace(s,'    if (getaddrinfo(host, portstr, &hints, &res) != 0) return -1;','    cp_net(0);\n    if (getaddrinfo(host, portstr, &hints, &res) != 0) return -1;\n    cp_net(1);')
 s=replace(s,'        if (connect(fd, it->ai_addr, it->ai_addrlen) == 0) break;','        cp_net(2);\n        int cp_rc=connect(fd, it->ai_addr, it->ai_addrlen);cp_net(3);\n        if (cp_rc == 0) break;')
 if 'struct sockaddr_in literal;' in s:
  s=replace(s,'    if (inet_pton(AF_INET, host, &literal.sin_addr) == 1) {','    cp_net(0);int cp_literal=inet_pton(AF_INET, host, &literal.sin_addr);cp_net(1);\n    if (cp_literal == 1) {')
  s=replace(s,'        if (connect(fd, (const struct sockaddr *)&literal, sizeof literal) == 0) return fd;','        cp_net(2);int cp_rc=connect(fd,(const struct sockaddr *)&literal,sizeof literal);cp_net(3);\n        if(cp_rc==0)return fd;')
 s=replace(s,'        if (r == 0) break;','        if(r>=0)cp_received((unsigned)r);\n        if (r == 0) break;')
 s=replace(s,'    fd = http_connect(req->host, req->port, req->timeout_ms);','    cp_mark(1);\n    fd = http_connect(req->host, req->port, req->timeout_ms);\n    cp_mark(2);')
 s=replace(s,'    http_init_once();','    cp_mark(0);\n    http_init_once();')
 s=replace(s,'    raw = read_until_eof(fd, buf, cap);','    cp_mark(3);\n    raw = read_until_eof(fd, buf, cap);\n    cp_mark(4);')
 s=replace(s,'    return CXF_OK;','    cp_mark(5);cp_emit();\n    return CXF_OK;');(out/'http.c').write_text(s)
 s=(ROOT/'tests/agent_basic.c').read_text();s=replace(s,'#include "agent_basic.h"','#include "agent_basic.h"\n#include "json_latency_profile.h"')
 s=replace(s,'if(!trace&&progress)trace=&local_trace;','if(!trace)trace=&local_trace;\n    jp_tool_begin();');s=s.replace('waitpid(','jp_waitpid(')
 s=replace(s,'    uint64_t cleanup=trace_ns();','    jp_witness(job.tmp);\n    uint64_t cleanup=trace_ns();');s=replace(s,'    if (trace) trace->finished_ns = trace_ns();','    if (trace) trace->finished_ns = trace_ns();\n    jp_tool_end(trace);')
 s=replace(s,'return test_run_exec_observed(ctx,args,len,out,cap,out_len,NULL,TEST_RUN_AUTO,NULL,NULL);','return test_run_exec_full(ctx,args,len,out,cap,out_len,NULL,TEST_RUN_AUTO,NULL,NULL,NULL,NULL,false,jp_event());');(out/'basic.c').write_text(s)
 s=(ROOT/'tests/agentctl.c').read_text();s=replace(s,'#include "agent_llm.h"','#include "agent_llm.h"\n#include "cli_latency_profile.h"');s=replace(s,'int main(int argc, char **argv) {','int main(int argc, char **argv) {\n    jp_main();')
 s=replace(s,'    if (trace != NULL && !ctl_trace_set(trace)) die("开不了 trace 文件");','    if (trace != NULL && !ctl_trace_set(trace)) die("开不了 trace 文件");\n    jp_trace(g_trace);cp_trace(g_trace);')
 s=replace(s,'static CtlRun ctl_run(const char *text, uint32_t len) {','static CtlRun ctl_run(const char *text, uint32_t len) {\n    jp_task(1);');s=replace(s,'    return r;','    jp_task(0);\n    return r;');(out/'ctl.c').write_text(s)
 objs={n:obj(out/(n+'.c'),n) for n in ['http','basic','ctl']};extra=[obj(ROOT/'tests/json_latency_profile.c','profile'),obj(ROOT/'tests/cli_latency_profile.c','http_profile')]
 # Use only objects from the actual ordinary link, not subsequent fault/diagnostic compiles.
 links=next(c[:] for c in info['commands'] if c[-1]==str(base/'current-agentctl'))
 for source,name in [('tests/agent_http.c','http'),('tests/agent_basic.c','basic'),('tests/agentctl.c','ctl')]:
  candidates=[c[-1] for c in info['commands'] if '-c' in c and c[c.index('-c')+1]==str(ROOT/source) and c[-1] in links];assert len(candidates)==1;links=[objs[name] if x==candidates[0] else x for x in links]
 links[-1]=str(out/'agentctl-profile');links[-2:-2]=extra;subprocess.run(links,check=True);commands.append(links)
 if numeric:
  plain=obj(http_source,'http_numeric');link=next(c[:] for c in info['commands'] if c[-1]==str(base/'current-agentctl'))
  old=next(c[-1] for c in info['commands'] if '-c' in c and c[c.index('-c')+1]==str(ROOT/'tests/agent_http.c') and c[-1] in link)
  link=[plain if x==old else x for x in link];link[-1]=str(out/'agentctl-numeric');subprocess.run(link,check=True);commands.append(link)
 cmd=['cc',*flags,str(ROOT/'tests/json_latency_payload.c'),'-o',str(out/'payload')];subprocess.run(cmd,check=True);commands.append(cmd)
 sources={**info['sources'],**{str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),ROOT/'tests/cli_latency_profile.c',ROOT/'tests/cli_latency_profile.h',ROOT/'tests/json_latency_profile.c',ROOT/'tests/json_latency_profile.h',ROOT/'tests/json_latency_payload.c']}}
 sources[str(http_source.relative_to(ROOT))]=sha(http_source)
 (out/'build.json').write_text(json.dumps(dict(commands=commands,sources=sources,base_build_sha256=sha(base/'build.json'),generated={p.name:sha(p) for p in out.glob('*.c')},binaries={p.name:sha(p) for p in out.iterdir() if p.is_file() and p.suffix==''}),indent=2)+'\n');print('Built E69 clocks, default JSON objects unchanged')
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--base',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--numeric',action='store_true',help='explicit rejected E69 candidate, including uninstrumented agentctl-numeric');a=ap.parse_args();build(a.out,a.base,a.numeric)
