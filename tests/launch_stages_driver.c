#define _DARWIN_C_SOURCE 1
#include <stdlib.h>
#include <string.h>
#include <spawn.h>
#include <sys/wait.h>
#include <crt_externs.h>
#include "launch_stages.h"
int main(int argc,char **argv){
 if(argc!=3)return 2;LaunchSnap main=ls_snap();
 char *direct[]={"./payload",argv[2],NULL};char command[64];snprintf(command,sizeof command,"./payload %s",argv[2]);char *shell[]={"/bin/sh","-c",command,NULL};char **args=!strcmp(argv[1],"direct")?direct:shell;
 LaunchSnap begin=ls_snap();pid_t pid;int rc=posix_spawn(&pid,args[0],NULL,NULL,args,*_NSGetEnviron());LaunchSnap spawned=ls_snap();if(rc)return 126;
 int status;struct rusage usage={0};pid_t got;do{got=wait4(pid,&status,0,&usage);}while(got<0&&errno==EINTR);LaunchSnap end=ls_snap();if(got!=pid)return 126;
 FILE *f=ls_file("launch-driver.json");if(!f)return 3;fprintf(f,"{\"child_pid\":%d,\"child_cpu_ns\":%llu,\"nvcsw\":%ld,\"nivcsw\":%ld,",pid,(unsigned long long)((usage.ru_utime.tv_sec+usage.ru_stime.tv_sec)*1000000000ull+(usage.ru_utime.tv_usec+usage.ru_stime.tv_usec)*1000ull),usage.ru_nvcsw,usage.ru_nivcsw);ls_print(f,"main",main);fputc(',',f);ls_print(f,"begin",begin);fputc(',',f);ls_print(f,"spawned",spawned);fputc(',',f);ls_print(f,"end",end);fputs("}\n",f);if(fclose(f))return 3;
 return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
}
