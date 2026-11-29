#include "agent_segment.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct Stub { unsigned calls,fail,unknown,revoke,last_len;bool denied,large; } Stub;
static bool allow(void *p,const char *tool,const char *args,uint32_t n){(void)args;(void)n;Stub *s=p;return !s->denied&&!strcmp(tool,"fs.read");}
static SegmentState dispatch(void *p,const char *tool,const char *args,uint32_t n,char *out,uint32_t cap,uint32_t *written,cxf_result *rc){
    (void)tool;(void)args;(void)n;(void)cap;Stub *s=p;s->calls++;*rc=CXF_OK;memcpy(out,"OK",2);*written=2;
    s->last_len=n;if(s->large){memset(out,'x',cap);*written=cap;}
    if(s->revoke==s->calls)s->denied=true;
    return s->calls==s->unknown?SEG_UNKNOWN:s->calls==s->fail?SEG_FAILED:SEG_COMMITTED;
}
static const char *three="{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"A\"},{\"tool\":\"fs.read\",\"args\":\"B\"},{\"tool\":\"fs.read\",\"args\":\"C\"}]}";
static char out[SEGMENT_OUTPUT];static uint32_t written;static unsigned checks;
#define CHECK(x) do{assert(x);checks++;}while(0)
static void run(AgentSegment *s,const char *args){CHECK(agent_segment_exec(s,args,(uint32_t)strlen(args),out,sizeof out,&written)==CXF_OK);CHECK(written<sizeof out);out[written]=0;}
int main(void){
    AgentSegment s;Stub stub={.fail=2};agent_segment_reset(&s,1,allow,dispatch,&stub);
    run(&s,three);CHECK(stub.calls==2&&s.committed==1&&s.count==3);CHECK(s.events[0].state==SEG_COMMITTED&&s.events[1].state==SEG_FAILED&&s.events[2].state==SEG_NOTRUN);CHECK(strstr(out,"status=failed"));
    run(&s,three);CHECK(stub.calls==2&&strstr(out,"status=conflict"));
    run(&s,"{\"revision\":2,\"from\":1,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"fixed B\"},{\"tool\":\"fs.read\",\"args\":\"C\"}]}");
    CHECK(stub.calls==4&&s.committed==3&&s.count==5);CHECK(s.events[0].revision==1&&s.events[0].operation==0);CHECK(s.events[3].revision==2&&s.events[3].operation==1);
    /* Lost delivery: discard the first successful output; repeated revision
     * cannot execute effects, and a query recovers authoritative metadata. */
    stub=(Stub){0};agent_segment_reset(&s,2,allow,dispatch,&stub);run(&s,three);run(&s,three);CHECK(stub.calls==3&&s.committed==3);
    run(&s,"{\"revision\":1,\"from\":3,\"steps\":[]}");CHECK(strstr(out,"status=snapshot")&&strstr(out,"bodies=not_retained"));CHECK(stub.calls==3);
    stub=(Stub){.unknown=2};agent_segment_reset(&s,3,allow,dispatch,&stub);run(&s,three);CHECK(stub.calls==2&&s.unknown&&s.committed==1&&s.events[2].state==SEG_NOTRUN);
    run(&s,"{\"revision\":2,\"from\":1,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"B\"}]}");CHECK(stub.calls==2&&strstr(out,"status=unknown"));
    stub=(Stub){.denied=true};agent_segment_reset(&s,4,allow,dispatch,&stub);run(&s,three);CHECK(stub.calls==0&&s.revision==0&&strstr(out,"status=denied"));
    stub=(Stub){.revoke=1};agent_segment_reset(&s,5,allow,dispatch,&stub);run(&s,three);CHECK(stub.calls==1&&s.committed==1&&s.events[1].state==SEG_NOTRUN&&s.events[2].state==SEG_NOTRUN);
    const char *invalid[]={"{}","{\"revision\":01,\"from\":0,\"steps\":[]}","{\"revision\":1,\"revision\":1,\"from\":0,\"steps\":[]}","{\"revision\":1,\"from\":0,\"steps\":[],\"x\":1}","{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs.read\"}]}","{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"\\u0000\"}]}","{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"\\ud800\"}]}","{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"\300\257\"}]}","{\"revision\":1,\"from\":0,\"steps\":[]}x"};
    for(unsigned i=0;i<sizeof invalid/sizeof *invalid;i++){stub=(Stub){0};agent_segment_reset(&s,6,allow,dispatch,&stub);run(&s,invalid[i]);CHECK(strstr(out,"status=invalid")&&stub.calls==0);}
    stub=(Stub){0};agent_segment_reset(&s,7,allow,dispatch,&stub);CHECK(agent_segment_exec(&s,three,(uint32_t)strlen(three),out,1,&written)==CXF_ERR_FULL&&stub.calls==0);
    run(&s,"{\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"task.segment\",\"args\":\"\"}]}");CHECK(stub.calls==0&&strstr(out,"status=denied"));
    for(unsigned j=0;j<4;j++){
        char plan[900];int n=snprintf(plan,sizeof plan,"{\"revision\":%u,\"from\":%u,\"steps\":[",j+1,j*8);
        for(int i=0;i<8;i++)n+=snprintf(plan+n,sizeof plan-(unsigned)n,"%s{\"tool\":\"fs.read\",\"args\":\"x\"}",i?",":"");strcpy(plan+n,"]}");run(&s,plan);
    }CHECK(s.committed==32&&stub.calls==32);
    run(&s,"{\"revision\":5,\"from\":32,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"x\"}]}");CHECK(strstr(out,"status=capacity")&&stub.calls==32);
    agent_segment_reset(&s,8,allow,dispatch,&stub);CHECK(s.epoch==8&&s.count==0&&s.committed==0&&s.revision==0);
    stub=(Stub){0};agent_segment_reset(&s,9,allow,dispatch,&stub);
    run(&s,"{\"steps\":[{\"args\":\"\\u4e2d\\u6587\\ud83d\\ude00\",\"tool\":\"fs.read\"}],\"from\":0,\"revision\":1}");CHECK(s.committed==1&&stub.last_len==10);
    stub=(Stub){.large=true};agent_segment_reset(&s,10,allow,dispatch,&stub);run(&s,three);CHECK(s.committed==3&&strstr(out,"truncated=1")&&s.events[0].bytes==SEGMENT_TOOL_OUTPUT);
    stub=(Stub){0};agent_segment_reset(&s,11,allow,dispatch,&stub);
    for(unsigned j=0;j<16;j++){
        char plan[180];stub.fail=stub.calls+1;snprintf(plan,sizeof plan,"{\"revision\":%u,\"from\":0,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"x\"}]}",j+1);run(&s,plan);
    }
    run(&s,"{\"revision\":17,\"from\":0,\"steps\":[{\"tool\":\"fs.read\",\"args\":\"x\"}]}");CHECK(stub.calls==16&&strstr(out,"status=capacity"));
    stub=(Stub){0};agent_segment_reset(&s,12,allow,dispatch,&stub);
    for(unsigned j=0;j<9;j++){
        char plan[900];int n=snprintf(plan,sizeof plan,"{\"revision\":%u,\"from\":0,\"steps\":[",j+1);stub.fail=stub.calls+1;
        for(int i=0;i<8;i++)n+=snprintf(plan+n,sizeof plan-(unsigned)n,"%s{\"tool\":\"fs.read\",\"args\":\"x\"}",i?",":"");strcpy(plan+n,"]}");run(&s,plan);
    }CHECK(s.count==64&&stub.calls==8&&strstr(out,"status=capacity"));
    printf("segment: %u assertions passed; ledger=%zu bytes, no retained result bodies\n",checks,sizeof s);
    return 0;
}
