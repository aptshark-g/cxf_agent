#ifndef CXF_JSON_LATENCY_PROFILE_H
#define CXF_JSON_LATENCY_PROFILE_H
#include <stdio.h>
#include <stdint.h>
#include <stddef.h>
#include <sys/types.h>
#include "agent_basic.h"
#include "../third_party/yyjson/yyjson.h"
/* Experiment-only owner; never linked into the ordinary default executable. */
#define JP_POOL_BYTES (1u<<20)
typedef struct JpContext {
    struct JpContext *previous;
    yyjson_alc pool;
    int pool_mode, detail, incomplete;
    uint64_t start, cpu_start, read_ns, read_cpu_ns, release_ns, release_cpu_ns;
    uint64_t alloc_ns, alloc_cpu_ns, free_ns, free_cpu_ns, allocations, frees;
    uint64_t allocated_bytes, live_bytes, peak_bytes, documents;
    void *pointers[64]; size_t sizes[64];
} JpContext;
uint64_t jp_now(void);
uint64_t jp_cpu(void);
void jp_main(void);
void jp_trace(FILE *);
void jp_task(int);
void jp_begin(JpContext *,void *,size_t);
void jp_end(JpContext *,int);
const yyjson_alc *jp_allocator(void);
void jp_read(uint64_t,uint64_t);
void jp_doc_free(yyjson_doc *);
void *jp_malloc(size_t);
void *jp_realloc(void *,size_t);
void jp_free(void *);
void jp_tool_begin(void);
void jp_witness(const char *);
void jp_tool_end(const TestRunTrace *);
pid_t jp_waitpid(pid_t,int *,int);
int jp_event(void);
#endif
