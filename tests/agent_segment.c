#include "agent_segment.h"
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include <limits.h>

typedef struct Cursor { const char *p,*end; } Cursor;
typedef struct Step { char tool[32],args[SEGMENT_ARGS]; uint32_t len; } Step;
typedef struct Plan { uint32_t revision,from,count; Step steps[SEGMENT_STEPS]; } Plan;
static void ws(Cursor *c){while(c->p<c->end&&(*c->p==' '||*c->p=='\n'||*c->p=='\r'||*c->p=='\t'))c->p++;}
static bool take(Cursor *c,char ch){ws(c);if(c->p==c->end||*c->p!=ch)return false;c->p++;return true;}
static bool number(Cursor *c,uint32_t *n){
    ws(c);const char *p=c->p;uint32_t v=0;
    if(p==c->end||*p<'0'||*p>'9')return false;
    if(*p=='0'&&p+1<c->end&&p[1]>='0'&&p[1]<='9')return false;
    while(p<c->end&&*p>='0'&&*p<='9'){unsigned d=(unsigned)(*p++-'0');if(v>(UINT_MAX-d)/10)return false;v=v*10+d;}
    c->p=p;*n=v;return true;
}
static int digit(char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;return -1;}
static bool hex(Cursor *c,uint32_t *v){*v=0;if(c->end-c->p<4)return false;for(int i=0;i<4;i++){int d=digit(*c->p++);if(d<0)return false;*v=(*v<<4)|(unsigned)d;}return true;}
static bool string(Cursor *c,char *out,uint32_t cap,uint32_t *len){
    if(!take(c,'"'))return false;uint32_t n=0;
    while(c->p<c->end){
        unsigned char ch=(unsigned char)*c->p++;if(ch=='"'){out[n]=0;if(len)*len=n;return true;}
        if(ch<32)return false;
        if(ch=='\\'){
            if(c->p==c->end)return false;ch=(unsigned char)*c->p++;
            if(ch=='u'){
                uint32_t v;if(!hex(c,&v)||v==0)return false;
                if(v>=0xd800&&v<=0xdbff){uint32_t lo;if(c->end-c->p<6||*c->p++!='\\'||*c->p++!='u'||!hex(c,&lo)||lo<0xdc00||lo>0xdfff)return false;v=0x10000+((v-0xd800)<<10)+lo-0xdc00;}
                else if(v>=0xdc00&&v<=0xdfff)return false;
                unsigned char b[4];uint32_t k;
                if(v<128){b[0]=(unsigned char)v;k=1;}else if(v<2048){b[0]=0xc0|(v>>6);b[1]=0x80|(v&63);k=2;}
                else if(v<65536){b[0]=0xe0|(v>>12);b[1]=0x80|((v>>6)&63);b[2]=0x80|(v&63);k=3;}
                else {b[0]=0xf0|(v>>18);b[1]=0x80|((v>>12)&63);b[2]=0x80|((v>>6)&63);b[3]=0x80|(v&63);k=4;}
                if(n+k>=cap)return false;memcpy(out+n,b,k);n+=k;continue;
            }
            if(ch=='n')ch='\n';else if(ch=='r')ch='\r';else if(ch=='t')ch='\t';else if(ch=='b')ch='\b';else if(ch=='f')ch='\f';
            else if(ch!='"'&&ch!='\\'&&ch!='/')return false;
        }else if(ch>=128){
            unsigned k=ch>=0xc2&&ch<=0xdf?1:ch>=0xe0&&ch<=0xef?2:ch>=0xf0&&ch<=0xf4?3:0;
            if(!k||c->end-c->p<(int)k||n+k+1>=cap)return false;
            unsigned char next=(unsigned char)c->p[0];
            if((ch==0xe0&&next<0xa0)||(ch==0xed&&next>=0xa0)||(ch==0xf0&&next<0x90)||(ch==0xf4&&next>=0x90))return false;
            out[n++]=(char)ch;for(unsigned j=0;j<k;j++){ch=(unsigned char)*c->p++;if((ch&0xc0)!=0x80)return false;out[n++]=(char)ch;}continue;
        }
        if(!ch||n+1>=cap)return false;out[n++]=(char)ch;
    }return false;
}
static bool step(Cursor *c,Step *s){
    if(!take(c,'{'))return false;unsigned seen=0;
    for(;;){char key[16];if(!string(c,key,sizeof key,NULL)||!take(c,':'))return false;
        if(!strcmp(key,"tool")){if(seen&1||!string(c,s->tool,sizeof s->tool,NULL)||!s->tool[0])return false;seen|=1;}
        else if(!strcmp(key,"args")){if(seen&2||!string(c,s->args,sizeof s->args,&s->len))return false;seen|=2;}
        else return false;
        if(take(c,'}'))break;if(!take(c,','))return false;
    }
    for(const char *p=s->tool;*p;p++)if(!((*p>='a'&&*p<='z')||(*p>='0'&&*p<='9')||*p=='.'||*p=='_'))return false;
    return seen==3;
}
static bool parse(const char *args,uint32_t len,Plan *p){
    if(!args||!len||len>=SEGMENT_ARGS)return false;Cursor c={args,args+len};unsigned seen=0;memset(p,0,sizeof *p);
    if(!take(&c,'{'))return false;
    for(;;){char key[16];if(!string(&c,key,sizeof key,NULL)||!take(&c,':'))return false;
        if(!strcmp(key,"revision")){if(seen&1||!number(&c,&p->revision))return false;seen|=1;}
        else if(!strcmp(key,"from")){if(seen&2||!number(&c,&p->from))return false;seen|=2;}
        else if(!strcmp(key,"steps")){
            if(seen&4||!take(&c,'['))return false;seen|=4;
            if(!take(&c,']'))for(;;){if(p->count==SEGMENT_STEPS||!step(&c,&p->steps[p->count++]))return false;if(take(&c,']'))break;if(!take(&c,','))return false;}
        }else return false;
        if(take(&c,'}'))break;if(!take(&c,','))return false;
    }ws(&c);return seen==7&&c.p==c.end;
}
static const char *state_name(SegmentState s){return s==SEG_COMMITTED?"committed":s==SEG_FAILED?"failed":s==SEG_UNKNOWN?"unknown":"notrun";}
static void emit(char *out,uint32_t *n,const char *fmt,...){
    va_list ap;va_start(ap,fmt);int k=vsnprintf(out+*n,SEGMENT_OUTPUT-*n,fmt,ap);va_end(ap);
    if(k>0)*n+=(uint32_t)k; /* All callers are bounded below SEGMENT_OUTPUT. */
}
static void header(AgentSegment *s,char *out,uint32_t *n,const char *status){
    emit(out,n,"#segment epoch=%llu revision=%u committed=%u status=%s events=%u\n",(unsigned long long)s->epoch,s->revision,s->committed,status,s->count);
}
void agent_segment_reset(AgentSegment *s,uint64_t epoch,SegmentAllow allow,SegmentDispatch dispatch,void *ctx){memset(s,0,sizeof *s);s->epoch=epoch;s->allow=allow;s->dispatch=dispatch;s->ctx=ctx;}
cxf_result agent_segment_exec(const void *ctx,const char *args,uint32_t len,char *out,uint32_t cap,uint32_t *written){
    AgentSegment *s=(AgentSegment *)ctx;Plan plan;*written=0;
    if(!s||!out)return CXF_ERR_RANGE;
    if(cap<SEGMENT_OUTPUT)return CXF_ERR_FULL; /* Absolutely no effects before output reservation. */
    if(s->busy)return CXF_ERR_DEP;
    if(!parse(args,len,&plan)){header(s,out,written,"invalid");return CXF_OK;}
    if(!plan.count){
        header(s,out,written,plan.revision==s->revision&&plan.from==s->committed?(s->unknown?"unknown":"snapshot"):"conflict");
        uint32_t first=s->count>SEGMENT_STEPS?s->count-SEGMENT_STEPS:0;
        emit(out,written,"#history shown=%u total=%u bodies=not_retained\n",s->count-first,s->count);
        for(uint32_t i=first;i<s->count;i++){SegmentEvent *e=&s->events[i];emit(out,written,"#step op=%u revision=%u tool=%s state=%s rc=%d bytes=%u\n",e->operation,e->revision,e->tool,state_name(e->state),e->rc,e->bytes);}
        return CXF_OK;
    }
    if(plan.revision!=s->revision+1||plan.from!=s->committed){header(s,out,written,"conflict");return CXF_OK;}
    if(s->unknown){header(s,out,written,"unknown");return CXF_OK;}
    if(plan.revision>SEGMENT_REVISIONS||plan.from+plan.count>SEGMENT_COMMITS||s->count+plan.count>SEGMENT_EVENTS){header(s,out,written,"capacity");return CXF_OK;}
    if(!s->allow||!s->dispatch)return CXF_ERR_DEP;
    for(uint32_t i=0;i<plan.count;i++)if(!s->allow(s->ctx,plan.steps[i].tool,plan.steps[i].args,plan.steps[i].len)){header(s,out,written,"denied");return CXF_OK;}
    s->revision=plan.revision;s->busy=true;uint32_t first=s->count;bool stopped=false;
    /* Body records fit: 8 * (512 body + <200 metadata) + header. */
    char body[SEGMENT_TOOL_OUTPUT];uint32_t n=0;
    for(uint32_t i=0;i<plan.count;i++){
        Step *step=&plan.steps[i];SegmentEvent *e=&s->events[s->count++];memset(e,0,sizeof *e);
        e->operation=plan.from+i;e->revision=s->revision;strcpy(e->tool,step->tool);e->state=SEG_NOTRUN;n=0;
        if(!stopped){
            /* Recheck authority immediately before dispatch, including revisions. */
            if(!s->allow(s->ctx,step->tool,step->args,step->len)){e->rc=CXF_ERR_DEP;e->state=SEG_NOTRUN;}
            else {e->state=s->dispatch(s->ctx,step->tool,step->args,step->len,body,sizeof body,&n,&e->rc);if(n>sizeof body){n=0;e->state=SEG_UNKNOWN;e->rc=CXF_ERR_RANGE;}if(e->state!=SEG_COMMITTED&&e->state!=SEG_FAILED&&e->state!=SEG_UNKNOWN){e->state=SEG_UNKNOWN;e->rc=CXF_ERR_RANGE;}if(e->state==SEG_COMMITTED&&e->rc!=CXF_OK)e->state=SEG_UNKNOWN;}
            e->bytes=n;e->hash=UINT64_C(14695981039346656037);for(uint32_t j=0;j<n;j++)e->hash=(e->hash^(unsigned char)body[j])*UINT64_C(1099511628211);
            if(e->state==SEG_COMMITTED)s->committed++;else {stopped=true;if(e->state==SEG_UNKNOWN)s->unknown=true;}
        }
        uint32_t shown=n>512?512:n;while(shown<n&&shown&&((unsigned char)body[shown]&0xc0)==0x80)shown--;
        emit(out,written,"#step op=%u revision=%u tool=%s state=%s rc=%d bytes=%u shown=%u%s\n",e->operation,e->revision,e->tool,state_name(e->state),e->rc,n,shown,shown<n?" truncated=1":"");
        if(shown){memcpy(out+*written,body,shown);*written+=shown;out[(*written)++]='\n';}
    }
    (void)first;s->busy=false;header(s,out,written,s->unknown?"unknown":stopped?"failed":"complete");return CXF_OK;
}
const IfaceDef segment_iface={"task.receipt","runtime-owned bounded serial execution receipts",IFACE_INT};
const CapDef segment_capdef={"task.segment","Execute or revise a bounded serial suffix; preserves confirmed prefix and stops on failure",
    "UTF-8 JSON string: {\"revision\":1,\"from\":0,\"steps\":[{\"tool\":\"fs.append\",\"args\":\"audit.log\\nPREFIX\\n\"},{\"tool\":\"test.run\",\"args\":\"\"}]}. 1-8 steps; <1024 bytes total. New revision=current+1; from=current committed count. Send only unfinished suffix. Empty steps queries current revision/from. Only deployed fs.* and fixed test.run; original tool args contracts apply. Unknown blocks further work.",
    "#step op/revision/tool/state/rc/bytes/shown plus bounded body; final #segment committed/revision/status. committed prefix cannot be revised; failed stops dependent suffix as notrun.",
    {IFACENAME_TASK,NULL},"task.receipt"};
const CapImpl segment_impl={"task.segment","serial",CAP_TIER_SCRIPT,1,CAP_TRUST_IO,agent_segment_exec,NULL,SEGMENT_OUTPUT,NULL};
