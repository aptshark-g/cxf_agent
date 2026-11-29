/* Host-only executor for the Linux worker. Exit 1 is a confirmed refusal.
 * Infrastructure failures use exit 2 and leave the operation pending. */
#include <stdio.h>
#include <string.h>

#include "agent_basic.h"

int main(int argc, char **argv) {
    char args[1025], output[BASIC_OUT_HINT];
    uint32_t written;
    AgentPolicy policy = {0};
    int list = argc == 3 && !strcmp(argv[2], "--list");
    if (argc != 2 && !list) return 2;
    size_t size = fread(args, 1, sizeof(args), stdin);
    if (ferror(stdin)) return 2;
    if (!size || size == sizeof(args) || memchr(args, 0, size) ||
        !agent_policy_text(&policy, args, (uint32_t)size)) return 1;
    BasicFsCfg config = {argv[1], &policy};
    if ((list ? basic_list_exec : basic_read_exec)(&config, args, (uint32_t)size, output, sizeof(output), &written) != CXF_OK ||
        !agent_policy_text(&policy, output, written)) return 1;
    return fwrite(output, 1, written, stdout) == written && fflush(stdout) == 0 ? 0 : 2;
}
