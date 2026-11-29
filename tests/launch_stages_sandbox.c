/* Experiment-only sandbox launcher. Exact caller-generated profile, fail closed. */
#define _DARWIN_C_SOURCE 1
#include <stdlib.h>
#include <string.h>
#include <crt_externs.h>
#include "launch_stages.h"
extern int sandbox_init_with_parameters(const char *,uint64_t,const char *const *,char **) __attribute__((weak_import));
static uint64_t ctor;
__attribute__((constructor)) static void entered(void){ctor=ls_ns(CLOCK_MONOTONIC_RAW);}
int main(int argc,char **argv){
 LaunchSnap main=ls_snap();if(argc<4||strcmp(argv[1],"-p")||!sandbox_init_with_parameters)return 125;
 char *error=NULL;LaunchSnap before=ls_snap();int rc=sandbox_init_with_parameters(argv[2],0,NULL,&error);LaunchSnap after=ls_snap();
 if(rc){free(error);return 125;}free(error);
 FILE *f=ls_file("launch-sandbox.json");if(!f)return 125;
 fprintf(f,"{\"ctor_ns\":%llu,\"pid\":%d,\"applied\":true,",(unsigned long long)ctor,getpid());ls_print(f,"main",main);fputc(',',f);ls_print(f,"before",before);fputc(',',f);ls_print(f,"after",after);fputs("}\n",f);if(fclose(f))return 125;
 execve(argv[3],argv+3,*_NSGetEnviron());return 126;
}
