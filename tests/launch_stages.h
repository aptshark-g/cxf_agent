#ifndef CXF_LAUNCH_STAGES_H
#define CXF_LAUNCH_STAGES_H
#define _DARWIN_C_SOURCE 1
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <sys/resource.h>
#include <libproc.h>
#include <mach/mach_time.h>
typedef struct LaunchSnap { uint64_t wall,cpu,user,system,runnable,birth_age,pageins; int proc_rc,proc_errno; } LaunchSnap;
static uint64_t ls_ns(clockid_t id){struct timespec t;clock_gettime(id,&t);return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;}
static LaunchSnap ls_snap(void){
 LaunchSnap s={0};s.wall=ls_ns(CLOCK_MONOTONIC_RAW);s.cpu=ls_ns(CLOCK_PROCESS_CPUTIME_ID);
 struct rusage_info_v4 r={0};errno=0;s.proc_rc=proc_pid_rusage(getpid(),RUSAGE_INFO_V4,(rusage_info_t*)&r);s.proc_errno=s.proc_rc?errno:0;
 if(!s.proc_rc){mach_timebase_info_data_t tb;mach_timebase_info(&tb);uint64_t now=mach_absolute_time();s.user=r.ri_user_time*tb.numer/tb.denom;s.system=r.ri_system_time*tb.numer/tb.denom;s.runnable=r.ri_runnable_time*tb.numer/tb.denom;s.birth_age=(now-r.ri_proc_start_abstime)*tb.numer/tb.denom;s.pageins=r.ri_pageins;}
 return s;
}
static void ls_print(FILE *f,const char *name,LaunchSnap s){fprintf(f,"\"%s\":{\"wall_ns\":%llu,\"cpu_ns\":%llu,\"user_ns\":%llu,\"system_ns\":%llu,\"runnable_ns\":%llu,\"birth_age_ns\":%llu,\"pageins\":%llu,\"proc_rc\":%d,\"proc_errno\":%d}",name,(unsigned long long)s.wall,(unsigned long long)s.cpu,(unsigned long long)s.user,(unsigned long long)s.system,(unsigned long long)s.runnable,(unsigned long long)s.birth_age,(unsigned long long)s.pageins,s.proc_rc,s.proc_errno);}
static FILE *ls_file(const char *name){const char *tmp=getenv("TMPDIR");if(!tmp)return NULL;char p[2048];int n=snprintf(p,sizeof p,"%s/%s",tmp,name);if(n<0||(size_t)n>=sizeof p)return NULL;return fopen(p,"w");}
#endif
