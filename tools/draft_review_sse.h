#ifndef CXF_DRAFT_REVIEW_SSE_H
#define CXF_DRAFT_REVIEW_SSE_H

#include <stdio.h>
#include "cxf/base.h"

typedef cxf_result (*cxf_review_sink)(void *, const char *, uint32_t, bool);
typedef enum { CXF_REVIEW_WAIT_ALL, CXF_REVIEW_FIXED, CXF_REVIEW_ADAPTIVE } cxf_review_policy;
cxf_result cxf_review_sse(FILE *input, cxf_review_policy, uint32_t limit, cxf_review_sink sink, void *context, uint64_t *terminal_ns, bool *aborted);

#endif
