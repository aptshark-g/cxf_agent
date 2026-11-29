#define _POSIX_C_SOURCE 200809L
#include "cxf/process.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { \
    fprintf(stderr, "process check failed at %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(void) {
    CxfChildProcess p = {0};
    char log[] = "/tmp/cxf-process-test-XXXXXX";
    int fd = mkstemp(log);
    CHECK(fd >= 0);
    close(fd);
    CHECK(unlink(log) == 0);
    CHECK(cxf_process_start(NULL, NULL, NULL) == CXF_ERR_RANGE);
    CHECK(cxf_process_stop(&p, 10u) == CXF_ERR_RANGE);
    char *child[] = { "/bin/sleep", "30", NULL };
    CHECK(cxf_process_start(&p, child, log) == CXF_OK);
    CHECK(p.owned && p.pid > 0 && !strcmp(p.log_path, log));
    int status = 0;
    CHECK(cxf_process_poll(&p, &status) == CXF_ERR_EMPTY);
    CHECK(cxf_process_stop(&p, 1000u) == CXF_OK);
    CHECK(!p.owned && p.pid == 0);
    CHECK(cxf_process_stop(&p, 10u) == CXF_ERR_RANGE);
    CHECK(unlink(log) == 0);
    printf("test_process: %u checks passed\n", checks);
    return 0;
}
