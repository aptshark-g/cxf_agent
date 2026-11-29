#ifndef AGENT_SEGMENT_H
#define AGENT_SEGMENT_H
#include "agent_caps.h"
#include <stdbool.h>
#define SEGMENT_STEPS 8u
#define SEGMENT_COMMITS 32u
#define SEGMENT_REVISIONS 16u
#define SEGMENT_EVENTS 64u
#define SEGMENT_ARGS 1024u
#define SEGMENT_OUTPUT 8192u
#define SEGMENT_TOOL_OUTPUT 16384u

typedef enum SegmentState { SEG_COMMITTED, SEG_FAILED, SEG_UNKNOWN, SEG_NOTRUN } SegmentState;
typedef struct SegmentEvent {
    uint32_t operation, revision, bytes;
    uint64_t hash; /* Diagnostic only; never authorizes replay or deduplication. */
    cxf_result rc;
    SegmentState state;
    char tool[32];
} SegmentEvent;
typedef bool (*SegmentAllow)(void *,const char *,const char *,uint32_t);
typedef SegmentState (*SegmentDispatch)(void *,const char *,const char *,uint32_t,
                                       char *,uint32_t,uint32_t *,cxf_result *);
typedef struct AgentSegment {
    uint64_t epoch;
    uint32_t revision,committed,count;
    bool unknown,busy;
    SegmentEvent events[SEGMENT_EVENTS];
    SegmentAllow allow;
    SegmentDispatch dispatch;
    void *ctx;
} AgentSegment;
/* Reset only at a drained task boundary. The owner supplies current policy
 * through callbacks; results are not retained as another transcript. */
void agent_segment_reset(AgentSegment *,uint64_t,SegmentAllow,SegmentDispatch,void *);
cxf_result agent_segment_exec(const void *,const char *,uint32_t,char *,uint32_t,uint32_t *);
extern const IfaceDef segment_iface;
extern const CapDef segment_capdef;
extern const CapImpl segment_impl;
#endif
