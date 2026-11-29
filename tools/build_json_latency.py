#!/usr/bin/env python3
"""Build E68 diagnostic-only translation units; default sources stay untouched."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build(out,base):
    out.mkdir(parents=True,exist_ok=False);out=out.resolve();base=base.resolve();info=json.loads((base/'build.json').read_text())
    assert not info['sanitized']
    assert all(sha(ROOT/p)==h for p,h in info['sources'].items())
    flags=info['commands'][0][1:info['commands'][0].index('-c')];commands=[]
    def compile(path,name):
        obj=out/(name+'.o');cmd=['cc',*flags,'-c',str(path),'-o',str(obj)];subprocess.run(cmd,check=True);commands.append(cmd);return str(obj)
    def replace(s,a,b):assert s.count(a)==1,a;return s.replace(a,b)
    s=(ROOT/'tests/agent_json.c').read_text()
    s=replace(s,'#include "../third_party/yyjson/yyjson.h"','#include "json_latency_profile.h"\n#define yyjson_doc_free jp_doc_free')
    s=replace(s,'    yyjson_read_err err;','    yyjson_read_err err; uint64_t jp_w=jp_now(),jp_c=jp_cpu();')
    a='#ifdef CXF_JSON_TEST\n                           &test_allocator,\n#else\n                           NULL,\n#endif'
    s=replace(s,a,'                           jp_allocator(),')
    s=replace(s,'                           &err);','                           &err);\n    jp_read(jp_w,jp_c);')
    s=replace(s,'cxf_result agent_llm_actions_from_response(','cxf_result jp_real_actions(')
    s+='\ncxf_result agent_llm_actions_from_response(const char *json,uint32_t n,char *out,uint32_t cap,uint32_t *written,uint32_t *count){\n _Alignas(max_align_t) unsigned char pool[JP_POOL_BYTES];JpContext owner;jp_begin(&owner,pool,sizeof pool);cxf_result rc=jp_real_actions(json,n,out,cap,written,count);jp_end(&owner,rc);return rc;\n}\n'
    (out/'json.c').write_text(s)
    vendor=(ROOT/'third_party/yyjson/yyjson.c').read_text()
    vendor=replace(vendor,'#include "yyjson.h"','#include "json_latency_profile.h"')
    for old,new in [('return malloc(size);','return jp_malloc(size);'),('return realloc(ptr, size);','return jp_realloc(ptr, size);'),('    free(ptr);','    jp_free(ptr);')]:vendor=replace(vendor,old,new)
    (out/'yyjson.c').write_text('#define YYJSON_READER_DEPTH_LIMIT 65\n#define YYJSON_DISABLE_NON_STANDARD 1\n'+vendor)
    s=(ROOT/'tests/agent_basic.c').read_text();s=replace(s,'#include "agent_basic.h"','#include "agent_basic.h"\n#include "json_latency_profile.h"')
    s=replace(s,'if(!trace&&progress)trace=&local_trace;','if(!trace)trace=&local_trace;\n    jp_tool_begin();')
    s=s.replace('waitpid(','jp_waitpid(')
    s=replace(s,'    uint64_t cleanup=trace_ns();','    jp_witness(job.tmp);\n    uint64_t cleanup=trace_ns();')
    s=replace(s,'    if (trace) trace->finished_ns = trace_ns();','    if (trace) trace->finished_ns = trace_ns();\n    jp_tool_end(trace);')
    s=replace(s,'return test_run_exec_observed(ctx,args,len,out,cap,out_len,NULL,TEST_RUN_AUTO,NULL,NULL);','return test_run_exec_full(ctx,args,len,out,cap,out_len,NULL,TEST_RUN_AUTO,NULL,NULL,NULL,NULL,false,jp_event());')
    (out/'basic.c').write_text(s)
    s=(ROOT/'tests/agentctl.c').read_text();s=replace(s,'#include "agent_llm.h"','#include "agent_llm.h"\n#include "json_latency_profile.h"')
    s=replace(s,'int main(int argc, char **argv) {','int main(int argc, char **argv) {\n    jp_main();')
    s=replace(s,'    if (trace != NULL && !ctl_trace_set(trace)) die("开不了 trace 文件");','    if (trace != NULL && !ctl_trace_set(trace)) die("开不了 trace 文件");\n    jp_trace(g_trace);')
    s=replace(s,'static CtlRun ctl_run(const char *text, uint32_t len) {','static CtlRun ctl_run(const char *text, uint32_t len) {\n    jp_task(1);')
    s=replace(s,'    return r;','    jp_task(0);\n    return r;');(out/'ctl.c').write_text(s)
    objects={name:compile(out/(name+'.c'),name) for name in ['json','yyjson','basic','ctl']}
    profile=compile(ROOT/'tests/json_latency_profile.c','profile');payload=compile(ROOT/'tests/json_latency_payload.c','payload')
    cmd=['cc',*flags,payload,'-o',str(out/'payload')];subprocess.run(cmd,check=True);commands.append(cmd)
    source_object={Path(cmd[cmd.index('-c')+1]).relative_to(ROOT).as_posix():cmd[-1] for cmd in info['commands'] if '-c' in cmd}
    # The source is compiled more than once for diagnostic/fault binaries;
    # replace the exact objects used by the ordinary link, not the last compile.
    substitutions={str(base/'json.o'):objects['json'],str(base/'yyjson.o'):objects['yyjson'],source_object['tests/agent_basic.c']:objects['basic'],str(base/'ctl.o'):objects['ctl']}
    for target,old in [('agentctl-profile','current-agentctl'),('probe-profile','current-probe')]:
        cmd=next(c[:] for c in info['commands'] if c[-1]==str(base/old));cmd=[substitutions.get(v,v) for v in cmd];cmd[-1]=str(out/target);cmd.insert(-2,profile);subprocess.run(cmd,check=True);commands.append(cmd)
    # A separate constructor only enables one-shot micro diagnostic output when
    # explicitly requested; timing probes leave file observation disabled.
    (out/'probe_init.c').write_text('#include <stdlib.h>\n#include "json_latency_profile.h"\n__attribute__((constructor)) static void start(void){const char *p=getenv("CXF_JP_TRACE");if(p){jp_main();jp_trace(fopen(p,"w"));}}\n')
    init=compile(out/'probe_init.c','probe_init');cmd=next(c[:] for c in commands if c[-1]==str(out/'probe-profile'));cmd.insert(-2,init);subprocess.run(cmd,check=True);commands.append(cmd)
    paths=[ROOT/'tests/agent_json.c',ROOT/'tests/agent_json.h',ROOT/'tests/agent_basic.c',ROOT/'tests/agent_basic.h',ROOT/'tests/agentctl.c',ROOT/'tests/json_latency_profile.c',ROOT/'tests/json_latency_profile.h',ROOT/'tests/json_latency_payload.c',Path(__file__)]
    (out/'build.json').write_text(json.dumps(dict(commands=commands,baseline_build_sha256=sha(base/'build.json'),source_sha256={str(p.relative_to(ROOT)):sha(p) for p in paths},generated_sha256={p.name:sha(p) for p in out.glob('*.c')},binaries={p.name:sha(p) for p in out.iterdir() if p.is_file() and p.suffix==''}),indent=2)+'\n')
    print('Built E68 diagnostic heap/pool and poll/event controls; default source unchanged')
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--base',type=Path,default=ROOT/'build/yyjson-default-normal-final-20261113');a=ap.parse_args();build(a.out,a.base)
if __name__=='__main__':main()
