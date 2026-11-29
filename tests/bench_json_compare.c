#define _POSIX_C_SOURCE 200809L
#define _DARWIN_C_SOURCE 1
#include "json_compare.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#ifdef __APPLE__
#include <malloc/malloc.h>
#endif
static uint64_t clock_ns(clockid_t clock){struct timespec t;if(clock_gettime(clock,&t))return 0;return (uint64_t)t.tv_sec*1000000000u+(uint64_t)t.tv_nsec;}
static size_t heap_used(void){
#ifdef __APPLE__
    malloc_statistics_t s;malloc_zone_statistics(NULL,&s);return s.size_in_use;
#else
    return 0;
#endif
}
static char *read_file(const char *path,size_t padding,uint32_t *n){
    FILE *f=fopen(path,"rb");if(!f)return NULL;if(fseek(f,0,SEEK_END)){fclose(f);return NULL;}long size=ftell(f);rewind(f);
    if(size<0||size>JC_MAX_INPUT){fclose(f);return NULL;}*n=(uint32_t)size;size_t allocation=(size_t)size+padding;char *p=calloc(1,allocation?allocation:1);if(!p){fclose(f);return NULL;}
    if(fread(p,1,*n,f)!=*n){free(p);fclose(f);return NULL;}fclose(f);return p;
}
int main(int argc,char **argv){
    if(argc<9)return 2;
    const char *path=argv[1],*expected_path=argv[2];int backend=atoi(argv[3]),padded=atoi(argv[4]),cold=atoi(argv[5]),iterations=atoi(argv[6]),blocks=atoi(argv[7]);const char *mode=argv[8];
    uint32_t n,en;char *input=read_file(path,padded?64:0,&n),*expected=read_file(expected_path,0,&en);if(!input||!expected)return 3;
    /* The tight arm's advertised capacity never authorizes speculative access. */
    size_t capacity=n+(padded?64:0);char output[16384];uint32_t written=0,count=0;JcOwner *owner=jc_create(backend);if(!owner)return 4;
    char *original=malloc(n?n:1);if(!original)return 4;memcpy(original,input,n);
    cxf_result rc=jc_actions(owner,input,n,capacity,output,sizeof output,&written,&count);int admitted=rc==CXF_OK&&written&&count;
    int correct=en?admitted&&written==en&&!memcmp(output,expected,en):!admitted;
    if(!strcmp(mode,"cuts")){
        unsigned accepted=0;
        for(uint32_t end=0;end<n;end++){written=count=0;rc=jc_actions(owner,input,end,end,output,sizeof output,&written,&count);if(rc==CXF_OK&&written&&count)accepted++;}
        printf("{\"backend\":%d,\"cuts\":%u,\"accepted_truncated\":%u}\n",backend,n,accepted);
    }else if(!strcmp(mode,"diagnostic")){
        jc_reset_stats(owner);rc=jc_actions(owner,input,n,capacity,output,sizeof output,&written,&count);JcStats *s=&owner->stats;
        printf("{\"backend\":%d,\"correct\":%s,\"rc\":%d,\"root_parses\":%llu,\"argument_parses\":%llu,\"detach_parses\":%llu,\"call_decodes\":%llu,\"string_decodes\":%llu,\"key_lookups\":%llu,\"c_copy_bytes\":%llu,\"padding_copy_bytes\":%llu,\"legacy_copy_bytes\":%llu,\"legacy_move_bytes\":%llu,\"alloc_calls\":%llu,\"allocated_total\":%llu,\"tracked_live_bytes\":%llu,\"tracked_peak_bytes\":%llu,\"legacy_decoded_bytes\":%llu,\"decoded_view_bytes\":%llu,\"library_allocations_incomplete\":%s}\n",backend,correct?"true":"false",rc,(unsigned long long)s->root_parses,(unsigned long long)s->argument_parses,(unsigned long long)s->detach_parses,(unsigned long long)s->call_decodes,(unsigned long long)s->string_decodes,(unsigned long long)s->key_lookups,(unsigned long long)s->c_copy_bytes,(unsigned long long)s->padding_copy_bytes,(unsigned long long)s->legacy_copy_bytes,(unsigned long long)s->legacy_move_bytes,(unsigned long long)s->alloc_calls,(unsigned long long)s->allocated_total,(unsigned long long)s->live_bytes,(unsigned long long)s->peak_bytes,(unsigned long long)s->legacy_decoded_bytes,(unsigned long long)s->decoded_view_bytes,s->library_allocations_incomplete?"true":"false");
    }else if(!strcmp(mode,"verify")){
        int mutation=memcmp(original,input,n);
        int recovered=1;
        if(argc>=11){
            uint32_t rn,re;char *r=read_file(argv[9],0,&rn),*x=read_file(argv[10],0,&re);if(!r||!x)return 3;
            uint32_t w2,c2;cxf_result r2=jc_actions(owner,r,rn,rn,output,sizeof output,&w2,&c2);recovered=r2==CXF_OK&&w2==re&&!memcmp(output,x,re);free(r);free(x);
        }
        printf("{\"backend\":%d,\"rc\":%d,\"admitted\":%s,\"correct\":%s,\"output_bytes\":%u,\"calls\":%u,\"input_mutated\":%s,\"recovered\":%s}\n",backend,rc,admitted?"true":"false",correct?"true":"false",written,count,mutation?"true":"false",recovered?"true":"false");
    }else if(!strcmp(mode,"capacity")){
        written=count=99;rc=jc_actions(owner,input,n,capacity,output,50,&written,&count);
        printf("{\"backend\":%d,\"rc\":%d,\"zero_published\":%s}\n",backend,rc,rc!=CXF_OK&&!written&&!count?"true":"false");
    }else if(!strcmp(mode,"implementation")){
        printf("{\"backend\":%d,\"implementation\":\"%s\"}\n",backend,backend==JC_SIMDJSON?jc_simd_implementation():"scalar-C");
    }else if(!strcmp(mode,"memory")){
        jc_destroy(owner);size_t before=heap_used();owner=jc_create(backend);size_t initialized=heap_used(),peak=initialized;
        for(int i=0;i<100;i++){rc=jc_actions(owner,input,n,capacity,output,sizeof output,&written,&count);size_t sample=heap_used();if(sample>peak)peak=sample;}
        size_t retained=heap_used();jc_destroy(owner);owner=NULL;size_t released=heap_used();struct rusage r;getrusage(RUSAGE_SELF,&r);
        uint64_t rss=(uint64_t)r.ru_maxrss;
#ifndef __APPLE__
        rss*=1024;
#endif
        printf("{\"backend\":%d,\"correct\":%s,\"heap_before\":%zu,\"heap_initialized\":%zu,\"heap_after_parse\":%zu,\"heap_sampled_peak\":%zu,\"heap_after_destroy\":%zu,\"process_max_rss_bytes\":%llu}\n",backend,correct?"true":"false",before,initialized,retained,peak,released,(unsigned long long)rss);
    }else if(!strcmp(mode,"timing")){
        if(!correct)return 5;
        for(int block=0;block<blocks;block++){
            uint64_t a=clock_ns(CLOCK_MONOTONIC),cpu=clock_ns(CLOCK_THREAD_CPUTIME_ID);unsigned check=0;
            for(int i=0;i<iterations;i++){
                /* Legacy has no parser state: do not charge experiment-owner allocation. */
                int fresh=cold&&backend!=JC_LEGACY;
                JcOwner *o=fresh?jc_create(backend):owner;if(!o)return 4;
                rc=jc_actions(o,input,n,capacity,output,sizeof output,&written,&count);check+=written+count;
                if(fresh)jc_destroy(o);if(rc!=CXF_OK||written!=en)return 6;
            }
            uint64_t c=clock_ns(CLOCK_THREAD_CPUTIME_ID)-cpu,b=clock_ns(CLOCK_MONOTONIC)-a;
            if(memcmp(output,expected,en))return 6;
            printf("{\"backend\":%d,\"block\":%d,\"warmup\":%s,\"iterations\":%d,\"wall_ns\":%llu,\"thread_cpu_ns\":%llu,\"checksum\":%u}\n",backend,block,block<2?"true":"false",iterations,(unsigned long long)b,(unsigned long long)c,check);
        }
    }else return 2;
    jc_destroy(owner);free(original);free(input);free(expected);return 0;
}
