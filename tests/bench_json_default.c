#define _POSIX_C_SOURCE 200809L
#define _DARWIN_C_SOURCE 1
#include "agent_json.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#ifdef __APPLE__
#include <malloc/malloc.h>
#endif
static uint64_t now(clockid_t c){struct timespec t;clock_gettime(c,&t);return (uint64_t)t.tv_sec*1000000000u+t.tv_nsec;}
static size_t heap(void){
#ifdef __APPLE__
    malloc_statistics_t s;malloc_zone_statistics(NULL,&s);return s.size_in_use;
#else
    return 0;
#endif
}
static char *read_file(const char *path,uint32_t *n){
    FILE *f=fopen(path,"rb");if(!f)return NULL;fseek(f,0,SEEK_END);long size=ftell(f);rewind(f);
    if(size<0||size>65536){fclose(f);return NULL;}*n=(uint32_t)size;
    char *p=malloc(size? (size_t)size:1);if(!p){fclose(f);return NULL;}
    if(fread(p,1,*n,f)!=*n){free(p);fclose(f);return NULL;}fclose(f);return p;
}
int main(int argc,char **argv){
    if(argc<9)return 2;
    uint32_t n,en,w=0,count=0;char *input=read_file(argv[1],&n),*expected=read_file(argv[2],&en);
    if(!input||!expected)return 3;int backend=atoi(argv[3]),iterations=atoi(argv[6]),blocks=atoi(argv[7]);const char *mode=argv[8];
    char out[65536],original[65536];memcpy(original,input,n);memset(out,0x5a,sizeof out);
    cxf_result rc=agent_llm_actions_from_response(input,n,out,16384,&w,&count);
    int correct=en?(rc==CXF_OK&&count&&w==en&&!memcmp(out,expected,en)):!(rc==CXF_OK&&w&&count);
    if(!strcmp(mode,"verify")){
        int immutable=!memcmp(input,original,n),unchanged=1,recovered=1;
        if(rc!=CXF_OK){for(size_t i=0;i<sizeof out;i++)if((unsigned char)out[i]!=0x5a)unchanged=0;}
        if(argc>=11){uint32_t rn,re;char *r=read_file(argv[9],&rn),*e=read_file(argv[10],&re);if(!r||!e)return 3;
            uint32_t rw,cn;cxf_result rrc=agent_llm_actions_from_response(r,rn,out,16384,&rw,&cn);recovered=rrc==CXF_OK&&cn&&rw==re&&!memcmp(out,e,re);free(r);free(e);}
        printf("{\"backend\":%d,\"rc\":%d,\"correct\":%s,\"input_mutated\":%s,\"failure_output_unchanged\":%s,\"zero_published\":%s,\"recovered\":%s}\n",backend,rc,correct?"true":"false",immutable?"false":"true",unchanged?"true":"false",rc==CXF_OK||(!w&&!count)?"true":"false",recovered?"true":"false");
    }else if(!strcmp(mode,"cuts")){
        unsigned accepted=0;for(uint32_t i=0;i<n;i++){rc=agent_llm_actions_from_response(input,i,out,16384,&w,&count);if(rc==CXF_OK&&w&&count)accepted++;}
        printf("{\"backend\":%d,\"cuts\":%u,\"accepted_truncated\":%u}\n",backend,n,accepted);
    }else if(!strcmp(mode,"capacity")){
        memset(out,0x5a,sizeof out);w=count=99;rc=agent_llm_actions_from_response(input,n,out,50,&w,&count);int untouched=1;for(size_t i=0;i<sizeof out;i++)if((unsigned char)out[i]!=0x5a)untouched=0;
        printf("{\"backend\":%d,\"zero_published\":%s,\"failure_output_unchanged\":%s}\n",backend,rc!=CXF_OK&&!w&&!count?"true":"false",untouched?"true":"false");
    }else if(!strcmp(mode,"memory")){
        size_t before=heap(),peak=before;
        for(int i=0;i<100;i++){rc=agent_llm_actions_from_response(input,n,out,16384,&w,&count);size_t sample=heap();if(sample>peak)peak=sample;}
        size_t after=heap();struct rusage r;getrusage(RUSAGE_SELF,&r);uint64_t rss=(uint64_t)r.ru_maxrss;
#ifndef __APPLE__
        rss*=1024;
#endif
        printf("{\"backend\":%d,\"correct\":%s,\"heap_before\":%zu,\"heap_after_parse\":%zu,\"heap_sampled_peak\":%zu,\"process_max_rss_bytes\":%llu}\n",backend,correct?"true":"false",before,after,peak,(unsigned long long)rss);
    }else if(!strcmp(mode,"diagnostic")){
#ifdef CXF_JSON_TEST
        agent_json_test_reset(-1);rc=agent_llm_actions_from_response(input,n,out,16384,&w,&count);AgentJsonStats s=agent_json_test_stats();
        printf("{\"backend\":%d,\"correct\":%s,\"allocations\":%llu,\"allocated_bytes\":%llu,\"live_bytes\":%llu,\"peak_bytes\":%llu}\n",backend,correct?"true":"false",(unsigned long long)s.allocations,(unsigned long long)s.allocated_bytes,(unsigned long long)s.live_bytes,(unsigned long long)s.peak_bytes);
#else
        printf("{\"backend\":%d,\"correct\":%s,\"allocations\":0,\"allocated_bytes\":0,\"live_bytes\":0,\"peak_bytes\":0}\n",backend,correct?"true":"false");
#endif
    }else if(!strcmp(mode,"timing")){
        if(!correct)return 5;
        for(int b=0;b<blocks;b++){
            uint64_t a=now(CLOCK_MONOTONIC),cpu=now(CLOCK_THREAD_CPUTIME_ID);unsigned checksum=0;
            for(int i=0;i<iterations;i++){rc=agent_llm_actions_from_response(input,n,out,16384,&w,&count);if(rc!=CXF_OK||w!=en)return 6;checksum+=w+count;}
            uint64_t c=now(CLOCK_THREAD_CPUTIME_ID)-cpu,t=now(CLOCK_MONOTONIC)-a;if(memcmp(out,expected,en))return 6;
            printf("{\"backend\":%d,\"iterations\":%d,\"wall_ns\":%llu,\"thread_cpu_ns\":%llu,\"checksum\":%u}\n",backend,iterations,(unsigned long long)t,(unsigned long long)c,checksum);
        }
    }else return 2;
    free(input);free(expected);return 0;
}
