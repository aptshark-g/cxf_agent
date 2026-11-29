#define _DARWIN_C_SOURCE 1
#define _POSIX_C_SOURCE 200809L
#include "json_latency_profile.h"
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
#include <sys/wait.h>
static _Thread_local JpContext *current;
static FILE *trace;
static uint64_t main_ns,tool_cpu,child_cpu,child_enter,child_end,child_body_cpu,child_result;
static int witness;
uint64_t jp_now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000u+t.tv_nsec;}
uint64_t jp_cpu(void){struct timespec t;clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);return (uint64_t)t.tv_sec*1000000000u+t.tv_nsec;}
static uint64_t rusage_ns(struct rusage *r){return (uint64_t)(r->ru_utime.tv_sec+r->ru_stime.tv_sec)*1000000000u+(uint64_t)(r->ru_utime.tv_usec+r->ru_stime.tv_usec)*1000;}
void jp_main(void){main_ns=jp_now();}
void jp_trace(FILE *f){trace=f;if(f)fprintf(f,"[latency-life] {\"main_ns\":%llu,\"ready_ns\":%llu}\n",(unsigned long long)main_ns,(unsigned long long)jp_now());}
void jp_task(int begin){if(trace)fprintf(trace,"[latency-task] {\"begin\":%s,\"at_ns\":%llu}\n",begin?"true":"false",(unsigned long long)jp_now());}
void jp_begin(JpContext *c,void *scratch,size_t n){
    memset(c,0,sizeof *c);c->previous=current;c->pool_mode=getenv("CXF_JP_POOL")!=NULL;c->detail=getenv("CXF_JP_QUIET")==NULL;
    if(c->pool_mode&&!yyjson_alc_pool_init(&c->pool,scratch,n))abort();
    c->start=jp_now();c->cpu_start=jp_cpu();current=c;
}
const yyjson_alc *jp_allocator(void){return current&&current->pool_mode?&current->pool:NULL;}
void jp_read(uint64_t start,uint64_t cpu){if(current){current->documents++;current->read_cpu_ns+=jp_cpu()-cpu;current->read_ns+=jp_now()-start;}}
void jp_doc_free(yyjson_doc *doc){
    if(!doc)return;
    uint64_t w=jp_now(),c=jp_cpu();yyjson_doc_free(doc);
    if(current){current->release_cpu_ns+=jp_cpu()-c;current->release_ns+=jp_now()-w;}
}
static void track(JpContext *c,void *p,size_t n){
    if(!p)return;
    for(unsigned i=0;i<64;i++)if(!c->pointers[i]){c->pointers[i]=p;c->sizes[i]=n;c->live_bytes+=n;if(c->live_bytes>c->peak_bytes)c->peak_bytes=c->live_bytes;return;}
    c->incomplete=1;
}
static void untrack(JpContext *c,void *p){if(!p)return;for(unsigned i=0;i<64;i++)if(c->pointers[i]==p){c->live_bytes-=c->sizes[i];c->pointers[i]=NULL;return;}c->incomplete=1;}
void *jp_malloc(size_t n){
    JpContext *c=current;if(!c||!c->detail)return malloc(n);
    uint64_t w=jp_now(),cpu=jp_cpu();void *p=malloc(n);c->alloc_cpu_ns+=jp_cpu()-cpu;c->alloc_ns+=jp_now()-w;c->allocations++;c->allocated_bytes+=n;track(c,p,n);return p;
}
void *jp_realloc(void *old,size_t n){
    JpContext *c=current;if(!c||!c->detail)return realloc(old,n);
    unsigned index=64;for(unsigned i=0;i<64;i++)if(c->pointers[i]==old&&old){index=i;break;}
    uint64_t w=jp_now(),cpu=jp_cpu();void *p=realloc(old,n);c->alloc_cpu_ns+=jp_cpu()-cpu;c->alloc_ns+=jp_now()-w;c->allocations++;c->allocated_bytes+=n;
    if(p){if(index<64){c->live_bytes-=c->sizes[index];c->pointers[index]=NULL;}track(c,p,n);}return p;
}
void jp_free(void *p){
    JpContext *c=current;if(!c||!c->detail){free(p);return;}
    untrack(c,p);uint64_t w=jp_now(),cpu=jp_cpu();free(p);c->free_cpu_ns+=jp_cpu()-cpu;c->free_ns+=jp_now()-w;c->frees++;
}
void jp_end(JpContext *c,int rc){
    uint64_t cpu=jp_cpu()-c->cpu_start,wall=jp_now()-c->start;current=c->previous;
    if(trace)fprintf(trace,"[latency-json] {\"pool\":%s,\"detail\":%s,\"rc\":%d,\"wall_ns\":%llu,\"cpu_ns\":%llu,\"read_ns\":%llu,\"read_cpu_ns\":%llu,\"release_ns\":%llu,\"release_cpu_ns\":%llu,\"alloc_ns\":%llu,\"alloc_cpu_ns\":%llu,\"free_ns\":%llu,\"free_cpu_ns\":%llu,\"allocations\":%llu,\"frees\":%llu,\"allocated_bytes\":%llu,\"live_bytes\":%llu,\"peak_bytes\":%llu,\"documents\":%llu,\"incomplete\":%s}\n",c->pool_mode?"true":"false",c->detail?"true":"false",rc,(unsigned long long)wall,(unsigned long long)cpu,(unsigned long long)c->read_ns,(unsigned long long)c->read_cpu_ns,(unsigned long long)c->release_ns,(unsigned long long)c->release_cpu_ns,(unsigned long long)c->alloc_ns,(unsigned long long)c->alloc_cpu_ns,(unsigned long long)c->free_ns,(unsigned long long)c->free_cpu_ns,(unsigned long long)c->allocations,(unsigned long long)c->frees,(unsigned long long)c->allocated_bytes,(unsigned long long)c->live_bytes,(unsigned long long)c->peak_bytes,(unsigned long long)c->documents,c->incomplete?"true":"false");
}
void jp_tool_begin(void){tool_cpu=jp_cpu();child_cpu=child_enter=child_end=child_body_cpu=child_result=0;witness=0;}
pid_t jp_waitpid(pid_t pid,int *status,int options){struct rusage r;pid_t got=wait4(pid,status,options,&r);if(got>0)child_cpu+=rusage_ns(&r);return got;}
int jp_event(void){return getenv("CXF_JP_EVENT")?2:0;}
void jp_witness(const char *tmp){
    if(!tmp||!*tmp)return;char path[2048];int n=snprintf(path,sizeof path,"%s/latency.numeric",tmp);if(n<0||(size_t)n>=sizeof path)return;
    FILE *f=fopen(path,"r");if(!f)return;unsigned long long a,b,c,r;if(fscanf(f,"%llu %llu %llu %llu",&a,&b,&c,&r)==4){witness=1;child_enter=a;child_end=b;child_body_cpu=c;child_result=r;}fclose(f);
}
void jp_tool_end(const TestRunTrace *t){
    if(!trace)return;
    fprintf(trace,"[latency-tool] {\"entered_raw_ns\":%llu,\"spawn_begin_raw_ns\":%llu,\"spawn_end_raw_ns\":%llu,\"first_output_raw_ns\":%llu,\"eof_raw_ns\":%llu,\"reaped_raw_ns\":%llu,\"finished_raw_ns\":%llu,\"prepare_ns\":%llu,\"cleanup_ns\":%llu,\"eof_poll_ns\":%llu,\"eof_polls\":%llu,\"parent_cpu_ns\":%llu,\"child_cpu_ns\":%llu,\"witness\":%s,\"child_enter_raw_ns\":%llu,\"child_end_raw_ns\":%llu,\"child_body_cpu_ns\":%llu,\"child_result\":%llu}\n",(unsigned long long)t->entered_ns,(unsigned long long)t->spawn_begin_ns,(unsigned long long)t->spawn_end_ns,(unsigned long long)t->first_output_ns,(unsigned long long)t->eof_ns,(unsigned long long)t->reaped_ns,(unsigned long long)t->finished_ns,(unsigned long long)t->sandbox_prepare_ns,(unsigned long long)t->sandbox_cleanup_ns,(unsigned long long)t->eof_poll_ns,(unsigned long long)t->eof_polls,(unsigned long long)(jp_cpu()-tool_cpu),(unsigned long long)child_cpu,witness?"true":"false",(unsigned long long)child_enter,(unsigned long long)child_end,(unsigned long long)child_body_cpu,(unsigned long long)child_result);
}
