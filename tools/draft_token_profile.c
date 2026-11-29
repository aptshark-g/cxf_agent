#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include "draft_token_profile.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>

#if defined(__APPLE__) && defined(__aarch64__)
#include <dlfcn.h>
#include <mach/mach.h>
#include <mach/arm/thread_status.h>
#include <pthread.h>
#include <stdatomic.h>
#include <string.h>
#include <time.h>

typedef struct {
    uint64_t wall, owner, process;
    cxf_llama_decode_trace model;
} Snapshot;

typedef struct {
    Snapshot end;
    cxf_llama_greedy_times greedy;
    unsigned waiting, barrier, running, unknown;
} Token;

struct DraftTokenProfile {
    Snapshot begin;
    uint32_t limit, count;
    thread_t owner;
    pthread_t sampler;
    atomic_uint slot;
    Token tokens[];
};

static uint64_t clock_ns(clockid_t clock) {
    struct timespec time;
    clock_gettime(clock, &time);
    return (uint64_t)time.tv_sec * 1000000000 + (uint64_t)time.tv_nsec;
}

static void snapshot(Snapshot *out, cxf_llama *engine) {
    out->wall = clock_ns(CLOCK_MONOTONIC);
    out->owner = clock_ns(CLOCK_THREAD_CPUTIME_ID);
    out->process = clock_ns(CLOCK_PROCESS_CPUTIME_ID);
    cxf_llama_trace_get(engine, &out->model);
}

/* TH_STATE_RUNNING includes runnable threads. A barrier sample is a PC inside
 * an upstream named spin barrier. Other running samples can include inlined waits. */
static void *sample_owner(void *arg) {
    DraftTokenProfile *p = arg;
    const struct timespec interval = {0, 1000000};
    for (;;) {
        nanosleep(&interval, NULL);
        unsigned i = atomic_load(&p->slot);
        if (i >= p->limit) break;
        thread_basic_info_data_t basic;
        mach_msg_type_number_t n = THREAD_BASIC_INFO_COUNT;
        unsigned *category = &p->tokens[i].unknown;
        if (thread_info(p->owner, THREAD_BASIC_INFO, (thread_info_t)&basic, &n) == KERN_SUCCESS) {
            if (basic.run_state == TH_STATE_WAITING || basic.run_state == TH_STATE_UNINTERRUPTIBLE) {
                category = &p->tokens[i].waiting;
            } else if (basic.run_state == TH_STATE_RUNNING) {
                arm_thread_state64_t regs;
                n = ARM_THREAD_STATE64_COUNT;
                if (thread_get_state(p->owner, ARM_THREAD_STATE64, (thread_state_t)&regs, &n) == KERN_SUCCESS) {
                    Dl_info symbol;
                    const void *pc = (const void *)(uintptr_t)arm_thread_state64_get_pc(regs);
                    category = &p->tokens[i].running;
                    if (dladdr(pc, &symbol) && symbol.dli_sname &&
                        strcmp(symbol.dli_sname, "ggml_barrier") == 0)
                        category = &p->tokens[i].barrier;
                }
            }
        }
        if (i == atomic_load(&p->slot)) ++*category;
    }
    return NULL;
}

DraftTokenProfile *draft_profile_begin(cxf_llama *engine, uint32_t limit) {
    if (!limit || limit > 32) return NULL;
    DraftTokenProfile *p = calloc(1, sizeof(*p) + limit * sizeof(Token));
    if (!p) return NULL;
    p->limit = limit;
    p->owner = pthread_mach_thread_np(pthread_self());
    atomic_init(&p->slot, 0);
    if (pthread_create(&p->sampler, NULL, sample_owner, p)) {
        free(p);
        return NULL;
    }
    cxf_llama_trace_enable(engine, true);
    snapshot(&p->begin, engine);
    return p;
}

void draft_profile_emitted(DraftTokenProfile *p, cxf_llama *engine, const cxf_llama_greedy_times *greedy) {
    Token *t = &p->tokens[p->count];
    snapshot(&t->end, engine);
    t->greedy = *greedy;
    atomic_store(&p->slot, ++p->count);
}

void draft_profile_done(DraftTokenProfile *p) {
    uint64_t done = clock_ns(CLOCK_MONOTONIC);
    atomic_store(&p->slot, p->limit);
    pthread_join(p->sampler, NULL);
    p->limit = 0;
    const Snapshot *prev = &p->begin;
    printf("{\"event\":\"token_profile\",\"tokens\":[");
    for (uint32_t i = 0; i < p->count; ++i) {
        const Token *t = &p->tokens[i];
        const Snapshot *s = &t->end;
        printf("%s[%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64
               ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%u,%u,%u,%u]",
               i ? "," : "", s->wall-prev->wall, s->owner-prev->owner, s->process-prev->process,
               s->model.decode_ns-prev->model.decode_ns, s->model.decode_cpu_ns-prev->model.decode_cpu_ns,
               s->model.sync_ns-prev->model.sync_ns, s->model.sync_cpu_ns-prev->model.sync_cpu_ns,
               t->greedy.logits_ns, t->greedy.scan_ns, t->waiting, t->barrier, t->running, t->unknown);
        prev = s;
    }
    printf("],\"finish_ns\":%" PRIu64 "}\n", done-prev->wall);
}

void draft_profile_close(DraftTokenProfile *p) {
    if (!p) return;
    if (p->limit) {
        atomic_store(&p->slot, p->limit);
        pthread_join(p->sampler, NULL);
    }
    free(p);
}

#else
DraftTokenProfile *draft_profile_begin(cxf_llama *e, uint32_t limit) { (void)e; (void)limit; return NULL; }
void draft_profile_emitted(DraftTokenProfile *p, cxf_llama *e, const cxf_llama_greedy_times *g) { (void)p; (void)e; (void)g; }
void draft_profile_done(DraftTokenProfile *p) { (void)p; }
void draft_profile_close(DraftTokenProfile *p) { (void)p; }
#endif
