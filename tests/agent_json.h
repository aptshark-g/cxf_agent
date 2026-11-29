#ifndef CXF_AGENT_JSON_H
#define CXF_AGENT_JSON_H
#include "agent_llm.h"

/* Internal strict data-only entry; all public response parsers live in agent_json.c. */
cxf_result agent_llm_parse_text_only(const char *, uint32_t, char *, uint32_t, uint32_t *);

#ifdef CXF_JSON_TEST
/* Test builds only. Normal builds have no global parser, allocator or counters. */
typedef struct AgentJsonStats {
    uint64_t allocations, frees, allocated_bytes, live_bytes, peak_bytes;
} AgentJsonStats;
void agent_json_test_reset(int fail_after);
AgentJsonStats agent_json_test_stats(void);
#endif
#endif
