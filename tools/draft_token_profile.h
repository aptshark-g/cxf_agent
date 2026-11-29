#ifndef CXF_DRAFT_TOKEN_PROFILE_H
#define CXF_DRAFT_TOKEN_PROFILE_H

#include "cxf/llama.h"
#include "llama_internal.h"

typedef struct DraftTokenProfile DraftTokenProfile;

/* Diagnostic for the bounded SSE reviewer. The caller retains ownership on errors. */
DraftTokenProfile *draft_profile_begin(cxf_llama *engine, uint32_t limit);
void draft_profile_emitted(DraftTokenProfile *, cxf_llama *, const cxf_llama_greedy_times *);
void draft_profile_done(DraftTokenProfile *);
void draft_profile_close(DraftTokenProfile *);

#endif
