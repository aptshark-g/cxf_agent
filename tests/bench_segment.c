#define _POSIX_C_SOURCE 200809L
#define _DARWIN_C_SOURCE 1
#include "agent_segment.h"
#include "agent_basic.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
typedef struct Work { BasicFsCfg fs;bool memory; } Work;
static bool allow(void *ctx,const char *tool,const char *a,uint32_t n){(void)ctx;(void)a;(void)n;return !strcmp(tool,"fs.read");}
static SegmentState dispatch(void *ctx,const char *tool,const char *args,uint32_t n,char *out,uint32_t cap,uint32_t *written,cxf_result *rc){
    (void)tool;Work *w=ctx;if(w->memory){memcpy(out,"OK",2);*written=2;*rc=CXF_OK;}
    else *rc=basic_read_exec(&w->fs,args,n,out,cap,written);
    return *rc==CXF_OK?SEG_COMMITTED:SEG_FAILED;
}
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000u+(uint64_t)t.tv_nsec;}
static uint64_t block(Work *w,const char *plan,unsigned steps,bool enabled){
    char out[SEGMENT_TOOL_OUTPUT];uint32_t n=0;AgentSegment s;cxf_result rc;uint64_t begin=now();
    for(unsigned j=0;j<100;j++){
        if(enabled){agent_segment_reset(&s,j+1,allow,dispatch,w);assert(agent_segment_exec(&s,plan,(uint32_t)strlen(plan),out,sizeof out,&n)==CXF_OK);assert(s.committed==steps);}
        else for(unsigned i=0;i<steps;i++)assert(dispatch(w,"fs.read","input.txt",9,out,sizeof out,&n,&rc)==SEG_COMMITTED);
    }return now()-begin;
}
int main(void){
    char root[]="/tmp/cxf-segment-bench-XXXXXX";assert(mkdtemp(root));char path[256];snprintf(path,sizeof path,"%s/input.txt",root);
    for(unsigned shape=0;shape<3;shape++){
        FILE *f=fopen(path,"wb");assert(f);for(unsigned i=0;i<(shape==2?4096u:32u);i++)assert(fputc('x',f)!=EOF);assert(!fclose(f));
        Work work={.fs={root,NULL},.memory=shape==0};unsigned sizes[]={1,3,8};
        for(unsigned k=0;k<3;k++){
            unsigned steps=sizes[k];char plan[1000];unsigned n=(unsigned)snprintf(plan,sizeof plan,"{\"revision\":1,\"from\":0,\"steps\":[");
            for(unsigned i=0;i<steps;i++)n+=(unsigned)snprintf(plan+n,sizeof plan-n,"%s{\"tool\":\"fs.read\",\"args\":\"input.txt\"}",i?",":"");strcpy(plan+n,"]}");
            for(unsigned b=0;b<17;b++){
                uint64_t off,on;if(b&1){on=block(&work,plan,steps,true);off=block(&work,plan,steps,false);}else {off=block(&work,plan,steps,false);on=block(&work,plan,steps,true);}
                printf("{\"case\":\"%s\",\"steps\":%u,\"block\":%u,\"warmup\":%s,\"iterations\":100,\"off_ns\":%llu,\"on_ns\":%llu,\"delta_ns\":%lld,\"reset_included\":true}\n",shape==0?"memory":shape==1?"read32":"read4096",steps,b,b<2?"true":"false",(unsigned long long)off,(unsigned long long)on,(long long)on-(long long)off);
            }
        }
    }assert(!unlink(path));assert(!rmdir(root));return 0;
}
