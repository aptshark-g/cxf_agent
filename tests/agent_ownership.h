/* Host-only receipt channel inherited from the launcher. No prompts or file contents. */
#ifndef CXF_AGENT_OWNERSHIP_H
#define CXF_AGENT_OWNERSHIP_H
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static inline int ownership_fd(void) {
    const char *value = getenv("CXF_OWNER_FD");
    uintmax_t dev, ino;
    int fd;
    char tail;
    struct stat st;
    if (!value || sscanf(value, "%d:%ju:%ju%c", &fd, &dev, &ino, &tail) != 3 || fd < 3 ||
        fstat(fd, &st) || !S_ISREG(st.st_mode) || (uintmax_t)st.st_dev != dev ||
        (uintmax_t)st.st_ino != ino || !(fcntl(fd, F_GETFL) & O_APPEND)) return -1;
    return fd;
}

static inline int ownership_emit(int fd, const char *line, size_t n) {
    ssize_t count;
    do { count = write(fd, line, n); } while (count < 0 && errno == EINTR);
    if (count == (ssize_t)n && !fsync(fd)) return 1;
    fputs("[ownership] incomplete receipt; inspect before reclamation\n", stderr);
    return 0;
}

static inline void ownership_end(void) {
    int fd = ownership_fd();
    if (fd >= 0) ownership_emit(fd, "end\n", 4);
}

static inline void ownership_init(void) {
    int fd = ownership_fd();
    if (fd < 0) return;
    if (fcntl(fd, F_SETFD, FD_CLOEXEC) < 0) { perror("ownership descriptor"); exit(1); }
    const char *final = getenv("CXF_OWNER_FINAL");
    if (final && !strcmp(final, "1")) atexit(ownership_end);
}

static inline int ownership_record(const char *kind, const char *path, const struct stat *st) {
    int fd = ownership_fd();
    if (fd < 0) return 1;
    long long born = 0;
#ifdef __APPLE__
    born = (long long)st->st_birthtimespec.tv_sec * 1000000 + (st->st_birthtimespec.tv_nsec + 500) / 1000;
#endif
    char line[2 * PATH_MAX + 128];
    int head = snprintf(line, sizeof line, "%s %ju %ju %lld - ", kind,
                        (uintmax_t)st->st_dev, (uintmax_t)st->st_ino, born);
    size_t n = strlen(path);
    if (head <= 0 || n >= PATH_MAX || path[0] != '/') return 0;
    const char digits[] = "0123456789abcdef";
    char *dst = line + head;
    for (size_t i = 0; i < n; ++i) {
        unsigned char byte = (unsigned char)path[i];
        *dst++ = digits[byte >> 4]; *dst++ = digits[byte & 15];
    }
    *dst++ = '\n';
    return ownership_emit(fd, line, (size_t)(dst - line));
}
#endif
