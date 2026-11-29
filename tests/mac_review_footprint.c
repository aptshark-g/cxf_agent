/* Read the owned reviewer's kernel-recorded lifetime high-water mark on Darwin. */
#include <libproc.h>
#include <stdio.h>
#include <sys/resource.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    struct rusage_info_v4 usage = {0};
    if (proc_pid_rusage(atoi(argv[1]), RUSAGE_INFO_V4, (rusage_info_t *)&usage)) return 1;
    printf("%llu\n", (unsigned long long)usage.ri_lifetime_max_phys_footprint);
    return 0;
}
