#ifndef CXF_PROCESS_H
#define CXF_PROCESS_H

#include <stdbool.h>
#include <sys/types.h>

#include "cxf/base.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CXF_PROCESS_LOG_CAP 256u

typedef struct CxfChildProcess {
    pid_t pid;
    bool owned;
    char log_path[CXF_PROCESS_LOG_CAP];
} CxfChildProcess;

/* argv is executed directly, never through a shell. */
cxf_result cxf_process_start(CxfChildProcess *process, char *const argv[],
                             const char *log_path);
cxf_result cxf_process_poll(CxfChildProcess *process, int *status);
cxf_result cxf_process_stop(CxfChildProcess *process, unsigned timeout_ms);

#ifdef __cplusplus
}
#endif
#endif
