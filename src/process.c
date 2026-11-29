#define _POSIX_C_SOURCE 200809L
#include "cxf/process.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void process_sleep_ms(unsigned ms) {
    struct timespec ts = { (time_t)(ms / 1000u), (long)(ms % 1000u) * 1000000L };
    while (nanosleep(&ts, &ts) != 0 && errno == EINTR) {}
}

cxf_result cxf_process_start(CxfChildProcess *process, char *const argv[],
                             const char *log_path) {
    if (!process || !argv || !argv[0] || !argv[0][0] || !log_path || !*log_path)
        return CXF_ERR_RANGE;
    memset(process, 0, sizeof(*process));
    int fd = open(log_path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) return CXF_ERR_IO;
    pid_t pid = fork();
    if (pid < 0) { close(fd); unlink(log_path); return CXF_ERR_IO; }
    if (pid == 0) {
        if (dup2(fd, STDOUT_FILENO) < 0 || dup2(fd, STDERR_FILENO) < 0) _exit(126);
        if (fd > STDERR_FILENO) close(fd);
        execv(argv[0], argv);
        _exit(127);
    }
    close(fd);
    process->pid = pid;
    process->owned = true;
    if (strlen(log_path) >= sizeof(process->log_path)) {
        (void)cxf_process_stop(process, 100u);
        return CXF_ERR_FORMAT;
    }
    memcpy(process->log_path, log_path, strlen(log_path) + 1u);
    return CXF_OK;
}

cxf_result cxf_process_poll(CxfChildProcess *process, int *status) {
    if (!process || !process->owned || process->pid <= 0) return CXF_ERR_RANGE;
    int local = 0;
    pid_t rc = waitpid(process->pid, status ? status : &local, WNOHANG);
    if (rc < 0) return CXF_ERR_IO;
    if (rc == 0) return CXF_ERR_EMPTY;
    process->pid = 0;
    process->owned = false;
    return CXF_OK;
}

cxf_result cxf_process_stop(CxfChildProcess *process, unsigned timeout_ms) {
    if (!process || !process->owned || process->pid <= 0) return CXF_ERR_RANGE;
    pid_t pid = process->pid;
    if (kill(pid, SIGTERM) != 0 && errno != ESRCH) return CXF_ERR_IO;
    unsigned elapsed = 0;
    while (elapsed < timeout_ms) {
        int status;
        if (cxf_process_poll(process, &status) == CXF_OK) return CXF_OK;
        process_sleep_ms(10u);
        elapsed += 10u;
    }
    if (kill(pid, SIGKILL) != 0 && errno != ESRCH) return CXF_ERR_IO;
    while (waitpid(pid, &(int){0}, 0) < 0) if (errno != EINTR) return CXF_ERR_IO;
    process->pid = 0;
    process->owned = false;
    return CXF_OK;
}
