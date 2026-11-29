#include "cli_latency_profile.h"
#include <string.h>
static FILE *output;
static uint64_t wall[6],cpu[6],net[4],first,last,eof;
void cp_trace(FILE *f){output=f;}
void cp_mark(unsigned i){if(!i){memset(wall,0,sizeof wall);memset(cpu,0,sizeof cpu);memset(net,0,sizeof net);first=last=eof=0;}if(i<6){wall[i]=jp_now();cpu[i]=jp_cpu();}}
void cp_net(unsigned i){if(i<4)net[i]=jp_now();}
void cp_received(unsigned n){uint64_t t=jp_now();if(n){if(!first)first=t;last=t;}else eof=t;}
void cp_emit(void){
    if(!output)return;
    fprintf(output,"[cli-http] {\"wall\":[");
    for(unsigned i=0;i<6;i++)fprintf(output,"%s%llu",i?",":"",(unsigned long long)wall[i]);
    fprintf(output,"],\"cpu\":[");
    for(unsigned i=0;i<6;i++)fprintf(output,"%s%llu",i?",":"",(unsigned long long)cpu[i]);
    fprintf(output,"],\"net\":[");
    for(unsigned i=0;i<4;i++)fprintf(output,"%s%llu",i?",":"",(unsigned long long)net[i]);
    fprintf(output,"],\"first_ns\":%llu,\"last_ns\":%llu,\"eof_ns\":%llu}\n",(unsigned long long)first,(unsigned long long)last,(unsigned long long)eof);
}
