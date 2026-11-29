#define _GNU_SOURCE 1
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int network(int inherited) {
    if (fcntl(inherited, F_GETFD) != -1 || errno != EBADF) return 1;
    const int domains[] = { AF_INET, AF_INET6, AF_UNIX };
    const int types[] = { SOCK_STREAM, SOCK_DGRAM };
    for (size_t d = 0; d < sizeof domains / sizeof *domains; d++) {
        for (size_t t = 0; t < sizeof types / sizeof *types; t++) {
            int fd = socket(domains[d], types[t], 0);
            if (fd >= 0) { close(fd); return 1; }
            if (errno != EPERM) return 1;
        }
    }
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, pair) == 0) return 1;
    if (errno != EPERM) return 1;
    puts("SOCKETS_DENIED");
    return 0;
}

static int detached(unsigned delay, int status) {
    int ready[2];
    if (pipe(ready) != 0) return 1;
    pid_t pid = fork();
    if (pid < 0) return 1;
    if (pid == 0) {
        close(ready[0]);
        if (setsid() < 0) _exit(1);
        close(0);
        close(1);
        close(2);
        if (write(ready[1], "x", 1) != 1) _exit(1);
        close(ready[1]);
        for (;;) pause();
    }
    close(ready[1]);
    char byte;
    if (read(ready[0], &byte, 1) != 1) return 1;
    close(ready[0]);
    puts("DETACHED_READY");
    usleep(delay);
    return status;
}

static int pids(void) {
    for (unsigned i = 0; i < 72; i++) {
        pid_t pid = fork();
        if (pid == 0) for (;;) pause();
        if (pid < 0) {
            if (errno != EAGAIN) return 1;
            puts("PIDS_CAP");
            usleep(650000);
            return 0;
        }
    }
    return 1;
}

static int memory(void) {
    const size_t bytes = 560UL * 1024 * 1024;
    volatile char *p = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return 1;
    const size_t page = (size_t)sysconf(_SC_PAGESIZE);
    puts("MEMORY_TOUCHING");
    for (size_t i = 0; i < bytes; i += page) p[i] = 1;
    puts("MEMORY_LIMIT_MISSING");
    return 1;
}

static double monotonic(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static int cpu(void) {
    pid_t child = fork();
    if (child < 0) return 1;
    double end = monotonic() + 1.3;
    while (monotonic() < end) {}
    if (child == 0) _exit(0);
    int status;
    if (waitpid(child, &status, 0) != child || status) return 1;
    puts("CPU_LOAD_DONE");
    return 0;
}

static int scratch(void) {
    FILE *out = fopen("/tmp/capacity", "wb");
    if (!out || setvbuf(out, NULL, _IONBF, 0)) return 1;
    static char data[65536];
    for (unsigned i = 0; i < 1040; i++) {
        if (fwrite(data, 1, sizeof data, out) != sizeof data) {
            if (errno != ENOSPC) return 1;
            fclose(out);
            puts("SCRATCH_CAP");
            return 0;
        }
    }
    fclose(out);
    return 1;
}

/* Test-only host prerequisite fault. No production bypass or injection flag. */
static int deny_unshare(char **argv) {
    struct sock_filter filter[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_unshare, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog prog = { .len = sizeof filter / sizeof *filter, .filter = filter };
    if (prctl(PR_SET_NO_NEW_PRIVS, 1L, 0L, 0L, 0L) ||
        prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog, 0L, 0L)) return 1;
    execv(argv[0], argv);
    return 1;
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    if (strcmp(argv[1], "network") == 0 && argc == 3) return network(atoi(argv[2]));
    if (strcmp(argv[1], "detached") == 0) return detached(900000, 0);
    if (strcmp(argv[1], "detached-failure") == 0) return detached(900000, 7);
    if (strcmp(argv[1], "detached-wait") == 0) return detached(4000000, 0);
    if (strcmp(argv[1], "pids") == 0) return pids();
    if (strcmp(argv[1], "memory") == 0) return memory();
    if (strcmp(argv[1], "cpu") == 0) return cpu();
    if (strcmp(argv[1], "scratch") == 0) return scratch();
    if (strcmp(argv[1], "deny-unshare") == 0 && argc > 2) return deny_unshare(argv + 2);
    return 2;
}
