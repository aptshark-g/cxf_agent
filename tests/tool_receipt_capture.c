/* Drive the real sandboxed test.run and expose bounded output to the timing harness. */
#include "agent_basic.h"
#include <stdio.h>
#include <string.h>

/* Each record has an ASCII byte length followed by that many bytes. */
static void emit(char type, const char *bytes, uint32_t size) {
    printf("%c %u\n", type, size);
    fwrite(bytes, 1, size, stdout);
    fflush(stdout);
}

static void output(void *context, const char *prefix, uint32_t size, bool final) {
    uint32_t *sent = context;
    if (size > *sent) {
        emit('D', prefix + *sent, size - *sent);
        *sent = size;
    }
    (void)final;
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    const char *command;
    if (!strcmp(argv[2],"checkout_boundary")) command = "/bin/sh ./checkout_boundary.sh";
    else if (!strcmp(argv[2],"inventory_boundary")) command = "/bin/sh ./inventory_boundary.sh";
    else return 2;
    TestRunCfg cfg = {.root=argv[1], .command=command, .timeout_ms=10000, .env_mode=1};
    char receipt[BASIC_OUT_HINT];
    uint32_t n=0, sent=0;
    cxf_result rc=test_run_exec_output(&cfg,"",0,receipt,sizeof receipt,&n,NULL,output,&sent);
    if (rc != CXF_OK || n <= sent) return 1;
    emit('R',receipt,n);
    return 0;
}
