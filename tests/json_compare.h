#ifndef CXF_JSON_COMPARE_H
#define CXF_JSON_COMPARE_H
#include "cxf/base.h"
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { JC_LEGACY=0,JC_SIMDJSON=1,JC_YYJSON=2,JC_MAX_INPUT=65536,JC_MAX_DEPTH=64 };
enum { JC_OBJECT=1,JC_ARRAY,JC_STRING,JC_NUMBER,JC_BOOL,JC_NULL,JC_END };
typedef struct JcEvent {
    int type;unsigned depth,index;const char *key,*data;size_t key_len,len;
} JcEvent;
typedef int (*JcVisit)(void *,const JcEvent *);
typedef struct JcStats {
    uint64_t root_parses,argument_parses,detach_parses,call_decodes,string_decodes,key_lookups;
    uint64_t c_copy_bytes,padding_copy_bytes,legacy_copy_bytes,legacy_move_bytes;
    uint64_t legacy_decoded_bytes,decoded_view_bytes;
    uint64_t alloc_calls,allocated_total,live_bytes,peak_bytes;
    int library_allocations_incomplete;
} JcStats;
typedef struct JcOwner { int backend;void *impl;JcStats stats; } JcOwner;
#ifdef JC_DIAG
#define JC_ADD(o,f,n) ((o)->stats.f+=(n))
#else
#define JC_ADD(o,f,n) ((void)0)
#endif
JcOwner *jc_create(int);
void jc_destroy(JcOwner *);
void jc_reset_stats(JcOwner *);
void *jc_alloc(JcOwner *,size_t);
void jc_free(JcOwner *,void *);
void *jc_realloc(JcOwner *,void *,size_t);
int jc_walk(JcOwner *,const char *,size_t,size_t,int,JcVisit,void *);
cxf_result jc_actions(JcOwner *,const char *,uint32_t,size_t,char *,uint32_t,uint32_t *,uint32_t *);
int jc_number_valid(const char *,size_t);
int jc_yy_walk(JcOwner *,const char *,size_t,int,JcVisit,void *);
void *jc_simd_create(void);
void jc_simd_destroy(void *);
int jc_simd_walk(JcOwner *,const char *,size_t,size_t,int,JcVisit,void *);
const char *jc_simd_implementation(void);
/* Diagnostic build only; legacy measurements count source-level operations,
 * never physical CPU loads or unobservable third-party internal copies. */
extern JcStats *jc_legacy_stats;
void *jc_legacy_memcpy(void *,const void *,size_t);
void *jc_legacy_memmove(void *,const void *,size_t);
#ifdef __cplusplus
}
#endif
#endif
