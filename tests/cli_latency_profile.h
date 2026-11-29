#ifndef CXF_CLI_LATENCY_PROFILE_H
#define CXF_CLI_LATENCY_PROFILE_H
#include "json_latency_profile.h"
/* E69 experiment only: no default linkage, no request/credential logging. */
void cp_trace(FILE *);
void cp_mark(unsigned);
void cp_received(unsigned);
void cp_net(unsigned);
void cp_emit(void);
#endif
