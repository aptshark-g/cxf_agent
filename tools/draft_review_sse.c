/* One bounded Chat Completions text stream. The callback runs on the engine owner. */
#if defined(__APPLE__)
#define _DARWIN_C_SOURCE 1
#else
#define _POSIX_C_SOURCE 200809L
#endif
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "draft_review_sse.h"
#include "../third_party/yyjson/yyjson.h"

enum { LINE_LIMIT = 32768, CONTENT_LIMIT = 8192, STEP_BYTES = 256 };
enum { PACED_GAP_NS = 8000000, BURST_IDLE_NS = 12000000, PACED_GAPS = 2 };
typedef struct {
    FILE *input;
    pthread_mutex_t mutex;
    pthread_cond_t changed;
    char text[CONTENT_LIMIT];
    uint32_t size, limit;
    cxf_review_policy policy;
    uint64_t last_content_ns, *terminal_ns;
    unsigned paced_gaps;
    bool stopped, finished, allow_abort, aborted;
    cxf_result result;
} Stream;

static uint64_t clock_ns(void) {
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return (uint64_t)time.tv_sec * 1000000000 + (uint64_t)time.tv_nsec;
}

static struct timespec timespec_ns(uint64_t ns) {
    return (struct timespec){ (time_t)(ns / 1000000000), (long)(ns % 1000000000) };
}

static int init_changed(pthread_cond_t *changed) {
#if defined(__APPLE__)
    return pthread_cond_init(changed, NULL);
#else
    pthread_condattr_t attr;
    int rc = pthread_condattr_init(&attr);
    if (rc) return rc;
    rc = pthread_condattr_setclock(&attr, CLOCK_MONOTONIC);
    if (!rc) rc = pthread_cond_init(changed, &attr);
    pthread_condattr_destroy(&attr);
    return rc;
#endif
}

/* Called with the mutex held. The producer can publish stop or terminal while the
 * consumer waits. A fresh fast content frame postpones the quiet deadline. */
static void wait_snapshot(Stream *s, uint32_t consumed) {
    while (!s->finished) {
        if (s->policy == CXF_REVIEW_WAIT_ALL || s->size - consumed < STEP_BYTES ||
            (s->policy == CXF_REVIEW_ADAPTIVE && s->stopped)) {
            pthread_cond_wait(&s->changed, &s->mutex);
            continue;
        }
        if (s->policy == CXF_REVIEW_FIXED || s->paced_gaps >= PACED_GAPS) return;
        uint64_t deadline = s->last_content_ns + BURST_IDLE_NS, now = clock_ns();
        if (now >= deadline) return;
#if defined(__APPLE__)
        struct timespec remaining = timespec_ns(deadline - now);
        pthread_cond_timedwait_relative_np(&s->changed, &s->mutex, &remaining);
#else
        struct timespec until = timespec_ns(deadline);
        pthread_cond_timedwait(&s->changed, &s->mutex, &until);
#endif
    }
}

static bool present(yyjson_val *value) {
    return value && !yyjson_is_null(value);
}

static bool event_text(Stream *s, const char *payload, size_t size, bool *stopped) {
    yyjson_doc *doc = yyjson_read(payload, size, 0);
    if (!doc) return false;
    yyjson_val *root = yyjson_doc_get_root(doc), *choices = yyjson_obj_get(root, "choices");
    bool ok = yyjson_is_arr(choices) && yyjson_arr_size(choices) <= 1 &&
              !present(yyjson_obj_get(root, "error"));
    if (ok && yyjson_arr_size(choices)) {
        yyjson_val *item = yyjson_arr_get_first(choices);
        yyjson_val *index = yyjson_obj_get(item, "index"), *delta = yyjson_obj_get(item, "delta");
        yyjson_val *finish = yyjson_obj_get(item, "finish_reason");
        yyjson_val *text = yyjson_obj_get(delta, "content");
        ok = !*stopped && yyjson_is_uint(index) && yyjson_get_uint(index) == 0 &&
             yyjson_is_obj(delta) && !present(yyjson_obj_get(delta, "tool_calls")) &&
             !present(yyjson_obj_get(delta, "function_call")) &&
             (!present(text) || yyjson_is_str(text)) &&
             (!present(finish) || yyjson_equals_str(finish, "stop"));
        if (ok && (yyjson_get_len(text) || present(finish))) {
            size_t bytes = yyjson_get_len(text);
            pthread_mutex_lock(&s->mutex);
            ok = bytes <= s->limit - s->size;
            if (ok) {
                if (bytes) {
                    memcpy(s->text + s->size, yyjson_get_str(text), bytes);
                    s->size += (uint32_t)bytes;
                    if (s->policy == CXF_REVIEW_ADAPTIVE) {
                        uint64_t now = clock_ns();
                        if (!s->last_content_ns || now - s->last_content_ns < PACED_GAP_NS)
                            s->paced_gaps = 0;
                        else if (s->paced_gaps < PACED_GAPS)
                            s->paced_gaps++;
                        s->last_content_ns = now;
                    }
                }
                s->stopped = present(finish);
                pthread_cond_signal(&s->changed);
            }
            pthread_mutex_unlock(&s->mutex);
        }
        if (ok && present(finish)) *stopped = true;
    }
    yyjson_doc_free(doc);
    return ok;
}

static cxf_result read_events(Stream *s) {
    char line[LINE_LIMIT], event[LINE_LIMIT];
    size_t n = 0, used = 0;
    bool stopped = false, first_data = true, event_error = false;
    int ch;
    while ((ch = fgetc(s->input)) != EOF) {
        if (ch != '\n') {
            if (n == sizeof(line)) return CXF_ERR_RANGE;
            line[n++] = (char)ch;
            continue;
        }
        if (n && line[n - 1] == '\r') n--;
        if (!n) {
            if (event_error) return CXF_ERR_FORMAT;
            if (!first_data) {
                if (s->allow_abort && used == 11 && !memcmp(event, "[CXF_ABORT]", 11)) {
                    s->aborted = true;
                    return CXF_OK;
                }
                if (used == 6 && !memcmp(event, "[DONE]", 6))
                    return stopped && s->size ? CXF_OK : CXF_ERR_FORMAT;
                if (!event_text(s, event, used, &stopped)) return CXF_ERR_FORMAT;
            }
            used = 0;
            first_data = true;
            event_error = false;
        } else if (n >= 5 && !memcmp(line, "data:", 5)) {
            size_t start = 5;
            if (start < n && line[start] == ' ') start++;
            if (n - start + !first_data > sizeof(event) - used) return CXF_ERR_RANGE;
            if (!first_data) event[used++] = '\n';
            memcpy(event + used, line + start, n - start);
            used += n - start;
            first_data = false;
        } else if ((n == 11 && !memcmp(line, "event:error", 11)) ||
                   (n == 12 && !memcmp(line, "event: error", 12))) {
            event_error = true;
        }
        n = 0;
    }
    return CXF_ERR_IO;
}

static void *read_source(void *arg) {
    Stream *s = arg;
    cxf_result rc = read_events(s);
    pthread_mutex_lock(&s->mutex);
    if (s->terminal_ns) *s->terminal_ns = clock_ns();
    s->result = rc;
    s->finished = true;
    pthread_cond_signal(&s->changed);
    pthread_mutex_unlock(&s->mutex);
    return NULL;
}

cxf_result cxf_review_sse(FILE *input, cxf_review_policy policy, uint32_t limit, cxf_review_sink sink, void *context, uint64_t *terminal_ns, bool *aborted) {
    if (limit > CONTENT_LIMIT || !sink) return CXF_ERR_RANGE;
    Stream stream = {.input = input, .limit = limit, .policy = policy, .terminal_ns = terminal_ns, .allow_abort = aborted != NULL};
    if (pthread_mutex_init(&stream.mutex, NULL)) return CXF_ERR_IO;
    if (init_changed(&stream.changed)) {
        pthread_mutex_destroy(&stream.mutex);
        return CXF_ERR_IO;
    }
    pthread_t source;
    cxf_result rc = CXF_ERR_IO;
    if (!pthread_create(&source, NULL, read_source, &stream)) {
        char snapshot[CONTENT_LIMIT];
        uint32_t consumed = 0;
        bool done = false;
        do {
            pthread_mutex_lock(&stream.mutex);
            wait_snapshot(&stream, consumed);
            done = stream.finished;
            rc = done ? stream.result : CXF_OK;
            consumed = stream.size;
            if (rc == CXF_OK) memcpy(snapshot, stream.text, consumed);
            pthread_mutex_unlock(&stream.mutex);
            if (done && stream.aborted) break;
            if (rc == CXF_OK) rc = sink(context, snapshot, consumed, done);
        } while (rc == CXF_OK && !done);
        if (!done) pthread_cancel(source);
        pthread_join(source, NULL);
        if (aborted) *aborted = stream.aborted;
    }
    pthread_cond_destroy(&stream.changed);
    pthread_mutex_destroy(&stream.mutex);
    return rc;
}
