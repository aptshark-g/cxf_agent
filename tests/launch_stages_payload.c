/* Trusted finite workload only. Same result and body in every launcher mode. */
#define _DARWIN_C_SOURCE 1
#include <stdlib.h>
#include <string.h>
#include <mach-o/dyld.h>
#include "launch_stages.h"
static uint64_t ctor_wall,ctor_cpu;
__attribute__((constructor)) static void entered(void){ctor_wall=ls_ns(CLOCK_MONOTONIC_RAW);ctor_cpu=ls_ns(CLOCK_PROCESS_CPUTIME_ID);}
int main(int argc,char **argv){
 LaunchSnap main=ls_snap();uint64_t result=0;const char *mode=argc>1?argv[1]:"scan";
 if(!strcmp(mode,"guard")){
  FILE *s=fopen(".env","r");if(s){fclose(s);return 60;}
  if(argc>2&&!strcmp(argv[2],"write")){s=fopen("input.txt","w");if(s){fclose(s);return 61;}}
 }else{
  unsigned char data[32768];FILE *f=fopen("input.txt","rb");if(!f)return 2;size_t n=fread(data,1,sizeof data,f);if(ferror(f)){fclose(f);return 2;}fclose(f);
  if(!strcmp(mode,"hash")){result=1469598103934665603ull;for(size_t i=0;i<n;i++)result=(result^data[i])*1099511628211ull;}
  else if(!strcmp(mode,"scan")){for(unsigned pass=0;pass<128;pass++)for(size_t i=0;i<n;i++)result+=data[i]=='\n';}
  else return 2;
 }
 LaunchSnap end=ls_snap();FILE *f=ls_file("launch-payload.json");if(!f)return 3;
 fprintf(f,"{\"ctor_ns\":%llu,\"ctor_cpu_ns\":%llu,\"pid\":%d,\"ppid\":%d,\"images\":%u,\"dyld_requested\":%s,\"result\":%llu,",(unsigned long long)ctor_wall,(unsigned long long)ctor_cpu,getpid(),getppid(),_dyld_image_count(),getenv("DYLD_PRINT_STATISTICS")?"true":"false",(unsigned long long)result);ls_print(f,"main",main);fputc(',',f);ls_print(f,"end",end);fputs("}\n",f);if(fclose(f))return 3;
 printf("RESULT=%llu\n",(unsigned long long)result);return 0;
}
