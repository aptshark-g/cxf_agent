#define _DARWIN_C_SOURCE 1
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
static uint64_t stamp(clockid_t c){struct timespec t;clock_gettime(c,&t);return (uint64_t)t.tv_sec*1000000000u+t.tv_nsec;}
int main(int argc,char **argv){
#ifdef __APPLE__
    clockid_t raw=CLOCK_MONOTONIC_RAW;
#else
    clockid_t raw=CLOCK_MONOTONIC;
#endif
    uint64_t entered=stamp(raw),cpu=stamp(CLOCK_PROCESS_CPUTIME_ID),result=0;
    const char *mode=argc>1?argv[1]:"tiny";
    if(strcmp(mode,"tiny")){
        FILE *f=fopen("input.txt","rb");if(!f)return 2;
        unsigned char input[32768];size_t n=fread(input,1,sizeof input,f);if(ferror(f)){fclose(f);return 2;}fclose(f);
        if(!strcmp(mode,"hash")){result=1469598103934665603ull;for(size_t i=0;i<n;i++){result^=input[i];result*=1099511628211ull;}}
        else if(!strcmp(mode,"scan")){for(unsigned pass=0;pass<128;pass++)for(size_t i=0;i<n;i++)if(input[i]=='\n')result++;}
        else return 2;
    }
    uint64_t end=stamp(raw),body=stamp(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    const char *tmp=getenv("TMPDIR");if(tmp&&*tmp){char path[2048];int k=snprintf(path,sizeof path,"%s/latency.numeric",tmp);if(k<0||(size_t)k>=sizeof path)return 3;FILE *f=fopen(path,"w");if(!f)return 3;fprintf(f,"%llu %llu %llu %llu\n",(unsigned long long)entered,(unsigned long long)end,(unsigned long long)body,(unsigned long long)result);if(fclose(f))return 3;}
    if(!strcmp(mode,"tiny"))puts("READY");else printf("RESULT=%llu\n",(unsigned long long)result);
    return 0;
}
