#include "json_compare.h"
#include "agent_llm.h"
#include "agent_action.h"
#include <stdlib.h>
#include <string.h>
#include <stddef.h>

typedef union Allocation { max_align_t align;size_t size; } Allocation;
JcStats *jc_legacy_stats;
void *jc_legacy_memcpy(void *d,const void *s,size_t n){if(jc_legacy_stats)jc_legacy_stats->legacy_copy_bytes+=n;return memcpy(d,s,n);}
void *jc_legacy_memmove(void *d,const void *s,size_t n){if(jc_legacy_stats)jc_legacy_stats->legacy_move_bytes+=n;return memmove(d,s,n);}
void *jc_alloc(JcOwner *o,size_t n){
#ifndef JC_DIAG
    (void)o;return malloc(n);
#else
    if(n>SIZE_MAX-sizeof(Allocation))return NULL;Allocation *a=malloc(sizeof *a+n);if(!a)return NULL;a->size=n;
    o->stats.alloc_calls++;o->stats.allocated_total+=n;o->stats.live_bytes+=n;
    if(o->stats.live_bytes>o->stats.peak_bytes)o->stats.peak_bytes=o->stats.live_bytes;
    return a+1;
#endif
}
void jc_free(JcOwner *o,void *p){
#ifndef JC_DIAG
    (void)o;free(p);
#else
    if(!p)return;Allocation *a=(Allocation *)p-1;o->stats.live_bytes-=a->size;free(a);
#endif
}
void *jc_realloc(JcOwner *o,void *p,size_t n){
#ifndef JC_DIAG
    (void)o;return realloc(p,n);
#else
    if(!p)return jc_alloc(o,n);Allocation *a=(Allocation *)p-1;size_t old=a->size;
    if(n>SIZE_MAX-sizeof *a)return NULL;Allocation *q=realloc(a,sizeof *a+n);if(!q)return NULL;q->size=n;
    o->stats.alloc_calls++;o->stats.allocated_total+=n;o->stats.live_bytes=o->stats.live_bytes-old+n;if(o->stats.live_bytes>o->stats.peak_bytes)o->stats.peak_bytes=o->stats.live_bytes;return q+1;
#endif
}
JcOwner *jc_create(int backend){
    if(backend<0||backend>2)return NULL;JcOwner *o=calloc(1,sizeof *o);if(!o)return NULL;o->backend=backend;
#ifdef JC_DIAG
    o->stats.alloc_calls=1;o->stats.allocated_total=o->stats.live_bytes=o->stats.peak_bytes=sizeof *o;
#endif
    if(backend==JC_SIMDJSON){o->impl=jc_simd_create();o->stats.library_allocations_incomplete=1;if(!o->impl){free(o);return NULL;}}
    return o;
}
void jc_destroy(JcOwner *o){if(!o)return;if(o->backend==JC_SIMDJSON)jc_simd_destroy(o->impl);free(o);}
void jc_reset_stats(JcOwner *o){uint64_t live=o->stats.live_bytes;int incomplete=o->stats.library_allocations_incomplete;memset(&o->stats,0,sizeof o->stats);o->stats.live_bytes=o->stats.peak_bytes=live;o->stats.library_allocations_incomplete=incomplete;}
int jc_walk(JcOwner *o,const char *p,size_t n,size_t capacity,int nested,JcVisit visit,void *ctx){
    if(nested)JC_ADD(o,argument_parses,1);else JC_ADD(o,root_parses,1);
    return o->backend==JC_SIMDJSON?jc_simd_walk(o,p,n,capacity,nested,visit,ctx):jc_yy_walk(o,p,n,nested,visit,ctx);
}
int jc_number_valid(const char *p,size_t n){
    size_t i=0;if(i<n&&p[i]=='-')i++;if(i==n)return 0;
    if(p[i]=='0')i++;else {if(p[i]<'1'||p[i]>'9')return 0;while(i<n&&p[i]>='0'&&p[i]<='9')i++;}
    if(i<n&&p[i]=='.'){size_t b=++i;while(i<n&&p[i]>='0'&&p[i]<='9')i++;if(i==b)return 0;}
    if(i<n&&(p[i]=='e'||p[i]=='E')){i++;if(i<n&&(p[i]=='+'||p[i]=='-'))i++;size_t b=i;while(i<n&&p[i]>='0'&&p[i]<='9')i++;if(i==b)return 0;}
    return i==n;
}
enum Role { IGNORE,ROOT,CHOICES,CHOICE,MESSAGE,CALLS,CALL,FUNCTION };
typedef struct Frame { int role;unsigned seen; } Frame;
typedef struct Projection {
    JcOwner *owner;Frame frames[JC_MAX_DEPTH+1];cxf_result error;
    char name[AGENT_LLM_TOOL_NAME_CAP],args[AGENT_LLM_TOOL_ARGS_CAP];uint32_t name_len,args_len;
    char *out;uint32_t cap,w,count,text_len;int have_text,have_calls,choice_found;
} Projection;
static int equal(const JcEvent *e,const char *s){return e->key&&e->key_len==strlen(s)&&!memcmp(e->key,s,e->key_len);}
static int fail(Projection *p,cxf_result rc){p->error=rc;return 0;}
static int copy(Projection *p,char *out,size_t cap,const JcEvent *e,uint32_t *n){
    if(e->type!=JC_STRING)return fail(p,CXF_ERR_FORMAT);
    if(e->len>=cap)return fail(p,CXF_ERR_FULL);
    if(memchr(e->data,0,e->len))return fail(p,CXF_ERR_FORMAT);
    memcpy(out,e->data,e->len);out[e->len]=0;*n=(uint32_t)e->len;JC_ADD(p->owner,c_copy_bytes,e->len);return 1;
}
typedef struct Args { Projection *p;unsigned seen; } Args;
static int argument_visit(void *ctx,const JcEvent *e){
    Args *a=ctx;
    if(e->depth==0)return e->type==JC_OBJECT||e->type==JC_END;
    if(e->depth!=1||!equal(e,"args")||a->seen++)return fail(a->p,CXF_ERR_FORMAT);
    return copy(a->p,a->p->args,sizeof a->p->args,e,&a->p->args_len);
}
static int seen(Projection *p,Frame *f,unsigned bit){if(f->seen&bit)return fail(p,CXF_ERR_FORMAT);f->seen|=bit;return 1;}
static int project(void *ctx,const JcEvent *e){
    Projection *p=ctx;if(e->depth>JC_MAX_DEPTH)return fail(p,CXF_ERR_RANGE);
    if(e->type==JC_END){
        Frame *f=&p->frames[e->depth];
        if((f->role==ROOT&&!(f->seen&1))||(f->role==CHOICE&&!(f->seen&1))||(f->role==FUNCTION&&f->seen!=3))return fail(p,CXF_ERR_FORMAT);
        if(f->role==CALL){
            if(!(f->seen&1))return fail(p,CXF_ERR_FORMAT);
            uint32_t need=agent_act_encode(AGENT_ACT_CALL,p->name,p->name_len,p->args,p->args_len,NULL,0);
            if(!need||need>p->cap-p->w)return fail(p,CXF_ERR_FULL);
            agent_act_encode(AGENT_ACT_CALL,p->name,p->name_len,p->args,p->args_len,p->out+p->w,p->cap-p->w);
            JC_ADD(p->owner,c_copy_bytes,p->name_len+p->args_len);p->w+=need;p->count++;
        }return 1;
    }
    if(e->depth==0){if(e->type!=JC_OBJECT)return fail(p,CXF_ERR_FORMAT);p->frames[0]=(Frame){ROOT,0};return 1;}
    Frame *parent=&p->frames[e->depth-1];int role=IGNORE;
    if(parent->role==ROOT&&equal(e,"choices")){
        if(!seen(p,parent,1)||e->type!=JC_ARRAY)return fail(p,CXF_ERR_FORMAT);role=CHOICES;
    }else if(parent->role==CHOICES&&e->index==0){
        if(e->type!=JC_OBJECT)return fail(p,CXF_ERR_FORMAT);role=CHOICE;parent->seen=1;p->choice_found=1;
    }else if(parent->role==CHOICE&&equal(e,"message")){
        if(!seen(p,parent,1)||e->type!=JC_OBJECT)return fail(p,CXF_ERR_FORMAT);role=MESSAGE;
    }else if(parent->role==MESSAGE&&equal(e,"tool_calls")){
        if(!seen(p,parent,1)||e->type!=JC_ARRAY)return fail(p,CXF_ERR_FORMAT);role=CALLS;p->have_calls=1;p->w=0;
    }else if(parent->role==MESSAGE&&equal(e,"content")){
        if(!seen(p,parent,2))return 0;
        if(e->type!=JC_NULL&&e->type!=JC_STRING)return fail(p,CXF_ERR_FORMAT);
        if(e->type==JC_STRING){
            if(memchr(e->data,0,e->len))return fail(p,CXF_ERR_FORMAT);
            if(!p->have_calls){if(p->cap<=AGENT_ACT_HEADROOM||e->len>p->cap-AGENT_ACT_HEADROOM)return fail(p,CXF_ERR_FULL);memcpy(p->out+AGENT_ACT_HEADROOM,e->data,e->len);JC_ADD(p->owner,c_copy_bytes,e->len);p->text_len=(uint32_t)e->len;p->have_text=1;}
        }
    }else if(parent->role==MESSAGE&&equal(e,"role")){
        if(!seen(p,parent,4)||e->type!=JC_STRING||e->len!=9||memcmp(e->data,"assistant",9))return fail(p,CXF_ERR_FORMAT);
    }else if(parent->role==CALLS){
        if(e->index>=AGENT_LLM_MAX_CALLS)return fail(p,CXF_ERR_RANGE);
        if(e->type!=JC_OBJECT)return fail(p,CXF_ERR_FORMAT);role=CALL;p->name_len=p->args_len=0;
    }else if(parent->role==CALL&&equal(e,"function")){
        if(!seen(p,parent,1)||e->type!=JC_OBJECT)return fail(p,CXF_ERR_FORMAT);role=FUNCTION;
    }else if(parent->role==CALL&&equal(e,"type")){
        if(!seen(p,parent,2)||e->type!=JC_STRING||e->len!=8||memcmp(e->data,"function",8))return fail(p,CXF_ERR_FORMAT);
    }else if(parent->role==FUNCTION&&equal(e,"name")){
        if(!seen(p,parent,1)||!copy(p,p->name,sizeof p->name,e,&p->name_len))return 0;
        if(!p->name_len)return fail(p,CXF_ERR_FORMAT);
        for(uint32_t i=0;i<p->name_len;i++){unsigned char c=(unsigned char)p->name[i];if(c<=32||c>=127||c=='|')return fail(p,CXF_ERR_FORMAT);}
    }else if(parent->role==FUNCTION&&equal(e,"arguments")){
        if(!seen(p,parent,2)||e->type!=JC_STRING)return fail(p,CXF_ERR_FORMAT);
        if(e->len>AGENT_LLM_TOOL_ARGS_CAP)return fail(p,CXF_ERR_FULL);
        Args a={p,0};if(!jc_walk(p->owner,e->data,e->len,e->len,1,argument_visit,&a)||a.seen!=1)return fail(p,p->error==CXF_OK?CXF_ERR_FORMAT:p->error);
        JC_ADD(p->owner,call_decodes,1);
    }
    p->frames[e->depth]=(Frame){role,0};return 1;
}
extern cxf_result jc_legacy_actions(const char *,uint32_t,char *,uint32_t,uint32_t *,uint32_t *);
cxf_result jc_actions(JcOwner *o,const char *json,uint32_t len,size_t capacity,char *out,uint32_t cap,uint32_t *written,uint32_t *count){
    if(!o||!json||!out||!written||!count)return CXF_ERR_RANGE;*written=*count=0;
    if(len>JC_MAX_INPUT)return CXF_ERR_RANGE;
    if(o->backend==JC_LEGACY){JC_ADD(o,root_parses,1);jc_legacy_stats=&o->stats;cxf_result rc=jc_legacy_actions(json,len,out,cap,written,count);jc_legacy_stats=NULL;return rc;}
    Projection p;memset(&p,0,sizeof p);p.owner=o;p.out=out;p.cap=cap;
    if(!jc_walk(o,json,len,capacity,0,project,&p))return p.error?p.error:CXF_ERR_FORMAT;
    if(!p.choice_found)return CXF_ERR_FORMAT;
    if(p.have_calls){if(!p.count)return CXF_ERR_FORMAT;*count=p.count;*written=p.w;return CXF_OK;}
    if(!p.have_text)return CXF_ERR_FORMAT;
    char *text=out+AGENT_ACT_HEADROOM;uint32_t n=p.text_len;
    if(!n)return CXF_OK;
    if(!(n>=5&&!memcmp(text,"CALL|",5))&&!(n>=4&&!memcmp(text,"DONE",4))){
        if(n+5>cap-AGENT_ACT_HEADROOM)return CXF_ERR_FULL;memmove(text+5,text,n);memcpy(text,"DONE\n",5);JC_ADD(o,c_copy_bytes,n+5);n+=5;
    }
    uint32_t need=agent_act_from_text(text,n,out,cap);if(!need)return CXF_ERR_FORMAT;if(need>cap)return CXF_ERR_FULL;
    *written=need;*count=1;return CXF_OK;
}
