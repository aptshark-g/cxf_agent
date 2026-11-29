#define _DARWIN_C_SOURCE 1
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include "launch_stages.h"
#include "agent_basic.h"
#ifndef LAUNCH_TEST_LAUNCHER
#define LAUNCH_TEST_LAUNCHER NULL
#endif
const char *ls_launcher=LAUNCH_TEST_LAUNCHER;
static struct rusage reaped;
static pid_t reaped_pid;
pid_t ls_waitpid(pid_t p,int *status,int options){struct rusage r;pid_t got=wait4(p,status,options,&r);if(got>0){reaped=r;reaped_pid=got;}return got;}
void ls_collect(const char *tmp){
 for(unsigned i=0;i<3;i++){
  const char *names[]={"payload","sandbox","driver"};char path[2048],data[8192];snprintf(path,sizeof path,"%s/launch-%s.json",tmp,names[i]);FILE *f=fopen(path,"r");if(!f)continue;size_t n=fread(data,1,sizeof data-1,f);int ok=!ferror(f);fclose(f);if(ok){data[n]=0;printf("[launch-%s] %s",names[i],data);}
 }
}
#ifndef LAUNCH_PROBE_NO_MAIN
int main(int argc,char **argv){
 if(argc!=4)return 2;ls_launcher=strcmp(argv[3],"-")?argv[3]:NULL;
 TestSandbox sb={0};AgentPolicy policy={0};sb.policy=&policy;
 if(agent_sandbox_host_protect()!=CXF_OK)return 124;
 TestRunCfg cfg={argv[1],argv[2],30000,1,&sb};char out[BASIC_OUT_HINT];uint32_t n=0;TestRunTrace t={0};uint64_t start=ls_ns(CLOCK_MONOTONIC_RAW);
 int rc=test_run_exec_traced(&cfg,"",0,out,sizeof out,&n,&t);uint64_t end=ls_ns(CLOCK_MONOTONIC_RAW);fwrite(out,1,n,stdout);
 printf("\n[launch-parent] {\"rc\":%d,\"child_pid\":%d,\"wall_ns\":%llu,\"entered_ns\":%llu,\"spawn_begin_ns\":%llu,\"spawn_end_ns\":%llu,\"eof_ns\":%llu,\"reaped_ns\":%llu,\"prepare_ns\":%llu,\"cleanup_ns\":%llu,\"child_cpu_ns\":%llu,\"minflt\":%ld,\"majflt\":%ld,\"nvcsw\":%ld,\"nivcsw\":%ld}\n",rc,reaped_pid,(unsigned long long)(end-start),(unsigned long long)t.entered_ns,(unsigned long long)t.spawn_begin_ns,(unsigned long long)t.spawn_end_ns,(unsigned long long)t.eof_ns,(unsigned long long)t.reaped_ns,(unsigned long long)t.sandbox_prepare_ns,(unsigned long long)t.sandbox_cleanup_ns,(unsigned long long)((reaped.ru_utime.tv_sec+reaped.ru_stime.tv_sec)*1000000000ull+(reaped.ru_utime.tv_usec+reaped.ru_stime.tv_usec)*1000ull),reaped.ru_minflt,reaped.ru_majflt,reaped.ru_nvcsw,reaped.ru_nivcsw);
 return rc?1:0;
}
#endif
