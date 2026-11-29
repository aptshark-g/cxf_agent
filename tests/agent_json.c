#include "agent_json.h"
#include "agent_action.h"
#include "../third_party/yyjson/yyjson.h"
#include <stdlib.h>
#include <string.h>
#include <stddef.h>

#define JSON_MAX_INPUT 65536u
#define JSON_MAX_DEPTH 64u

#ifdef CXF_JSON_TEST
typedef union Allocation { max_align_t align; size_t size; } Allocation;
static AgentJsonStats stats;
static int allocation_limit = -1;
void agent_json_test_reset(int fail_after) {
    /* Caller must finish the previous synchronous invocation before resetting. */
    memset(&stats, 0, sizeof stats);
    allocation_limit = fail_after;
}
AgentJsonStats agent_json_test_stats(void) { return stats; }
static void *allocate(void *ctx, size_t n) {
    (void)ctx;
    if (allocation_limit == 0 || n > SIZE_MAX - sizeof(Allocation)) return NULL;
    if (allocation_limit > 0) allocation_limit--;
    Allocation *a = malloc(sizeof *a + n);
    if (!a) return NULL;
    a->size = n;
    stats.allocations++; stats.allocated_bytes += n; stats.live_bytes += n;
    if (stats.live_bytes > stats.peak_bytes) stats.peak_bytes = stats.live_bytes;
    return a + 1;
}
static void release(void *ctx, void *p) {
    (void)ctx;
    if (p) {
        Allocation *a = (Allocation *)p - 1;
        stats.live_bytes -= a->size; stats.frees++; free(a);
    }
}
static void *resize(void *ctx, void *p, size_t old, size_t n) {
    (void)old;
    if (!p) return allocate(ctx, n);
    if (allocation_limit == 0 || n > SIZE_MAX - sizeof(Allocation)) return NULL;
    if (allocation_limit > 0) allocation_limit--;
    Allocation *a = (Allocation *)p - 1;
    size_t before = a->size;
    Allocation *q = realloc(a, sizeof *q + n);
    if (!q) return NULL;
    q->size = n;
    stats.allocations++; stats.allocated_bytes += n;
    stats.live_bytes = stats.live_bytes - before + n;
    if (stats.live_bytes > stats.peak_bytes) stats.peak_bytes = stats.live_bytes;
    return q + 1;
}
static const yyjson_alc test_allocator = { allocate, resize, release, NULL };
#endif

static cxf_result document(const char *json, size_t n, yyjson_doc **out) {
    yyjson_read_err err;
    *out = yyjson_read_opts((char *)json, n, YYJSON_READ_NUMBER_AS_RAW,
#ifdef CXF_JSON_TEST
                           &test_allocator,
#else
                           NULL,
#endif
                           &err);
    if (*out) return CXF_OK;
    return err.code == YYJSON_READ_ERROR_MEMORY_ALLOCATION ? CXF_ERR_NOMEM : CXF_ERR_FORMAT;
}

/* yyjson checks full grammar/UTF-8, including unselected fields. Value depth is
 * a separate application budget (the reader counts containers starting at one). */
static bool depth_valid(yyjson_val *v, unsigned depth) {
    if (depth > JSON_MAX_DEPTH) return false;
    if (yyjson_is_obj(v)) {
        yyjson_obj_iter it = yyjson_obj_iter_with(v);
        yyjson_val *key;
        while ((key = yyjson_obj_iter_next(&it)))
            if (!depth_valid(yyjson_obj_iter_get_val(key), depth + 1)) return false;
    } else if (yyjson_is_arr(v)) {
        size_t i, max; yyjson_val *child;
        yyjson_arr_foreach(v, i, max, child)
            if (!depth_valid(child, depth + 1)) return false;
    }
    return true;
}

static bool unique(yyjson_val *object, const char *name, yyjson_val **value) {
    if (!yyjson_is_obj(object)) return false;
    *value = NULL;
    size_t len = strlen(name);
    yyjson_obj_iter it = yyjson_obj_iter_with(object);
    yyjson_val *key;
    while ((key = yyjson_obj_iter_next(&it))) {
        if (yyjson_get_len(key) == len && !memcmp(yyjson_get_str(key), name, len)) {
            if (*value) return false;
            *value = yyjson_obj_iter_get_val(key);
        }
    }
    return true;
}

static bool string_is(yyjson_val *v, const char *s) {
    return yyjson_is_str(v) && yyjson_get_len(v) == strlen(s) &&
           !memcmp(yyjson_get_str(v), s, strlen(s));
}
static bool text_valid(yyjson_val *v) {
    return yyjson_is_str(v) && !memchr(yyjson_get_str(v), 0, yyjson_get_len(v));
}

typedef struct Response {
    yyjson_doc *doc;
    yyjson_val *choice, *message, *content, *calls, *finish, *role, *legacy_call;
} Response;

static cxf_result response(const char *json, uint32_t len, Response *r) {
    if (len > JSON_MAX_INPUT) return CXF_ERR_RANGE;
    cxf_result rc = document(json, len, &r->doc);
    if (rc != CXF_OK) return rc;
    yyjson_val *root = yyjson_doc_get_root(r->doc), *choices;
    if (!depth_valid(root, 0)) return CXF_ERR_RANGE;
    if (!unique(root, "choices", &choices) || !yyjson_is_arr(choices) ||
        !yyjson_arr_size(choices)) return CXF_ERR_FORMAT;
    r->choice = yyjson_arr_get_first(choices);
    if (!unique(r->choice, "message", &r->message) || !yyjson_is_obj(r->message) ||
        !unique(r->choice, "finish_reason", &r->finish) ||
        !unique(r->message, "content", &r->content) ||
        !unique(r->message, "role", &r->role) ||
        !unique(r->message, "tool_calls", &r->calls) ||
        !unique(r->message, "function_call", &r->legacy_call)) return CXF_ERR_FORMAT;
    if (r->role && !string_is(r->role, "assistant")) return CXF_ERR_FORMAT;
    if (r->content && !yyjson_is_null(r->content) && !text_valid(r->content)) return CXF_ERR_FORMAT;
    return CXF_OK;
}

typedef struct Call {
    yyjson_doc *doc;
    const char *name, *args;
    uint32_t name_len, args_len;
} Call;

static cxf_result call_read(yyjson_val *v, Call *call) {
    yyjson_val *function, *name, *arguments, *type, *id, *args;
    if (!unique(v, "function", &function) || !yyjson_is_obj(function) ||
        !unique(v, "type", &type) || (type && !string_is(type, "function")) ||
        !unique(v, "id", &id) || (id && !text_valid(id)) ||
        !unique(function, "name", &name) || !text_valid(name) ||
        !unique(function, "arguments", &arguments) || !yyjson_is_str(arguments)) return CXF_ERR_FORMAT;
    size_t nl = yyjson_get_len(name), al = yyjson_get_len(arguments);
    if (!nl) return CXF_ERR_FORMAT;
    if (nl >= AGENT_LLM_TOOL_NAME_CAP || al > AGENT_LLM_TOOL_ARGS_CAP) return CXF_ERR_FULL;
    call->name = yyjson_get_str(name); call->name_len = (uint32_t)nl;
    for (size_t i = 0; i < nl; i++) {
        unsigned char ch = (unsigned char)call->name[i];
        if (ch <= 32 || ch >= 127 || ch == '|') return CXF_ERR_FORMAT;
    }
    cxf_result rc = document(yyjson_get_str(arguments), al, &call->doc);
    if (rc != CXF_OK) return rc;
    yyjson_val *root = yyjson_doc_get_root(call->doc);
    if (!yyjson_is_obj(root) || yyjson_obj_size(root) != 1 ||
        !unique(root, "args", &args) || !text_valid(args)) return CXF_ERR_FORMAT;
    size_t n = yyjson_get_len(args);
    if (n >= AGENT_LLM_TOOL_ARGS_CAP) return CXF_ERR_FULL;
    call->args = yyjson_get_str(args); call->args_len = (uint32_t)n;
    return CXF_OK;
}

static void close_calls(Call *calls) {
    for (unsigned i = 0; i < AGENT_LLM_MAX_CALLS; i++) yyjson_doc_free(calls[i].doc);
}
static cxf_result calls_read(Response *r, Call *calls, uint32_t *count) {
    if (r->legacy_call) return CXF_ERR_FORMAT;
    if (!r->calls) return CXF_OK;
    if (!yyjson_is_arr(r->calls) || !yyjson_arr_size(r->calls)) return CXF_ERR_FORMAT;
    size_t n = yyjson_arr_size(r->calls);
    if (n > AGENT_LLM_MAX_CALLS) return CXF_ERR_RANGE;
    for (size_t i = 0; i < n; i++) {
        cxf_result rc = call_read(yyjson_arr_get(r->calls, i), &calls[i]);
        if (rc != CXF_OK) return rc;
    }
    *count = (uint32_t)n; return CXF_OK;
}

cxf_result agent_llm_parse_response(const char *json, uint32_t len, char *out,
                                    uint32_t cap, uint32_t *written) {
    if (written) *written = 0;
    if (!json || !out || !written) return CXF_ERR_RANGE;
    Response r = {0}; cxf_result rc = response(json, len, &r);
    if (rc == CXF_OK) {
        if (!text_valid(r.content)) rc = CXF_ERR_FORMAT;
        else if (yyjson_get_len(r.content) > cap) rc = CXF_ERR_FULL;
        else {
            uint32_t n = (uint32_t)yyjson_get_len(r.content);
            memcpy(out, yyjson_get_str(r.content), n); *written = n;
        }
    }
    yyjson_doc_free(r.doc); return rc;
}

cxf_result agent_llm_parse_text_only(const char *json, uint32_t len, char *out,
                                     uint32_t cap, uint32_t *written) {
    if (written) *written = 0;
    if (!json || !out || !written) return CXF_ERR_RANGE;
    Response r = {0}; cxf_result rc = response(json, len, &r);
    if (rc == CXF_OK) {
        if (!string_is(r.role, "assistant") || r.calls || r.legacy_call ||
            (r.finish && !string_is(r.finish, "stop")) || !text_valid(r.content) ||
            !yyjson_get_len(r.content)) rc = CXF_ERR_FORMAT;
        else if (yyjson_get_len(r.content) > cap) rc = CXF_ERR_FULL;
        else {
            uint32_t n = (uint32_t)yyjson_get_len(r.content);
            memcpy(out, yyjson_get_str(r.content), n); *written = n;
        }
    }
    yyjson_doc_free(r.doc); return rc;
}

cxf_result agent_llm_parse_tool_call(const char *json, uint32_t len,
                                     AgentToolCall *out, bool *present) {
    if (present) *present = false;
    if (out) memset(out, 0, sizeof *out);
    if (!json || !out || !present) return CXF_ERR_RANGE;
    Response r = {0}; Call calls[AGENT_LLM_MAX_CALLS] = {{0}}; uint32_t n = 0;
    cxf_result rc = response(json, len, &r);
    if (rc == CXF_OK) rc = calls_read(&r, calls, &n);
    if (rc == CXF_OK && n) {
        memcpy(out->name, calls[0].name, calls[0].name_len);
        memcpy(out->args, calls[0].args, calls[0].args_len);
        out->args_len = calls[0].args_len; *present = true;
    }
    close_calls(calls); yyjson_doc_free(r.doc); return rc;
}

static cxf_result actions(const char *json, uint32_t len, char *out, uint32_t cap,
                          uint32_t *written, uint32_t *count, bool single, bool legacy_text) {
    if (written) *written = 0;
    if (count) *count = 0;
    if (!json || !out || !written || !count) return CXF_ERR_RANGE;
    Response r = {0}; Call calls[AGENT_LLM_MAX_CALLS] = {{0}}; uint32_t n = 0;
    cxf_result rc = response(json, len, &r);
    if (rc == CXF_OK) rc = calls_read(&r, calls, &n);
    if (rc == CXF_OK && single && n > 1) rc = CXF_ERR_RANGE;
    uint32_t total = 0;
    if (rc == CXF_OK && n) {
        for (uint32_t i = 0; i < n; i++) {
            uint32_t need = agent_act_encode(AGENT_ACT_CALL, calls[i].name, calls[i].name_len,
                                             calls[i].args, calls[i].args_len, NULL, 0);
            if (need > cap - total) { rc = CXF_ERR_FULL; break; }
            total += need;
        }
        if (rc == CXF_OK) {
            uint32_t w = 0;
            for (uint32_t i = 0; i < n; i++)
                w += agent_act_encode(AGENT_ACT_CALL, calls[i].name, calls[i].name_len,
                                       calls[i].args, calls[i].args_len, out + w, cap - w);
            *written = w; *count = n;
        }
    } else if (rc == CXF_OK) {
        if (!text_valid(r.content)) rc = CXF_ERR_FORMAT;
        else {
            const char *text = yyjson_get_str(r.content);
            uint32_t size = (uint32_t)yyjson_get_len(r.content);
            bool control = legacy_text && ((size >= 5 && !memcmp(text, "CALL|", 5)) ||
                           (size >= 4 && !memcmp(text, "DONE", 4)));
            uint32_t body = size;
            if (body && text[body - 1] == '\n') body--;
            if (body && text[body - 1] == '\r') body--;
            uint32_t need = control ? agent_act_from_text(text, size, NULL, 0) :
                agent_act_encode(AGENT_ACT_DONE, NULL, 0, text, body, NULL, 0);
            if (!size) { /* Preserve empty-output behavior; downstream rejects it. */ }
            else if (!need) rc = CXF_ERR_FORMAT;
            else if (need > cap) rc = CXF_ERR_FULL;
            else {
                if (control) agent_act_from_text(text, size, out, cap);
                else agent_act_encode(AGENT_ACT_DONE, NULL, 0, text, body, out, cap);
                *written = need; *count = 1;
            }
        }
    }
    close_calls(calls); yyjson_doc_free(r.doc); return rc;
}

cxf_result agent_llm_actions_from_response(const char *json, uint32_t len, char *out,
                                           uint32_t cap, uint32_t *written, uint32_t *count) {
    return actions(json, len, out, cap, written, count, false, true);
}
cxf_result agent_llm_review_actions(const char *json, uint32_t len, char *out, uint32_t cap,
                                    uint32_t *written, uint32_t *count) {
    return actions(json, len, out, cap, written, count, false, false);
}
cxf_result agent_llm_action_from_response(const char *json, uint32_t len, char *out,
                                          uint32_t cap, uint32_t *written) {
    uint32_t count;
    return actions(json, len, out, cap, written, &count, true, true);
}

/* The local bridge emits canonical, single-line SSE. Content is provisional;
 * only one sealed tool batch can arrive. Upstream fragment assembly belongs to
 * the authenticated gateway. Publish a normal response only at the DONE barrier. */
static bool review_line(FILE *stream, char *line, size_t cap, size_t *remaining) {
    size_t n = 0;
    while (*remaining && n + 1 < cap) {
        int c = fgetc(stream);
        if (c == EOF || c == 0) return false;
        (*remaining)--;
        if (c == '\n') { line[n] = 0; return true; }
        line[n++] = (char)c;
    }
    return false;
}

cxf_result agent_llm_read_review(FILE *stream, char *out, uint32_t cap, uint32_t *written) {
    char *line = malloc(32768), *payload = NULL;
    yyjson_doc *doc = NULL;
    size_t left = 128 * 1024, used = 0;
    char separator[2];
    const char *finish = NULL;
    cxf_result rc = CXF_ERR_FORMAT;
    *written = 0;
    if (!line) return CXF_ERR_NOMEM;
    while (review_line(stream, line, 32768, &left) &&
           review_line(stream, separator, sizeof separator, &left) && !separator[0]) {
        if (!strcmp(line,"data: [DONE]")) {
            if (!finish || !payload) break;
            int n = snprintf(out, cap, "{\"choices\":[{\"message\":{%s:%s},\"finish_reason\":\"%s\"}]}",
                             !strcmp(finish,"stop") ? "\"content\"" : "\"tool_calls\"", payload, finish);
            if (n > 0 && (uint32_t)n < cap) { *written = (uint32_t)n; rc = CXF_OK; }
            break;
        }
        if (finish || strncmp(line,"data: ",6)) break;
        if (document(line+6, strlen(line+6), &doc) != CXF_OK) break;
        yyjson_val *root = yyjson_doc_get_root(doc), *choices, *index, *delta, *reason, *text, *calls;
        if (!depth_valid(root,0) || !unique(root,"choices",&choices) || yyjson_arr_size(choices) != 1) break;
        yyjson_val *item = yyjson_arr_get_first(choices);
        if (!unique(item,"index",&index) || !yyjson_is_raw(index) || yyjson_get_len(index) != 1 ||
            *yyjson_get_raw(index) != '0' || !unique(item,"delta",&delta) || !unique(item,"finish_reason",&reason) ||
            !unique(delta,"content",&text) || !unique(delta,"tool_calls",&calls) ||
            yyjson_obj_size(delta) != (size_t)(!!text + !!calls)) break;
        if (calls) {
            if (used || text || !yyjson_arr_size(calls) || !string_is(reason,"tool_calls")) break;
            finish = "tool_calls";
            payload = yyjson_val_write(calls,0,NULL);
        } else {
            if (text) {
                if (!text_valid(text) || yyjson_get_len(text) >= cap-used) break;
                memcpy(out+used, yyjson_get_str(text), yyjson_get_len(text));
                used += yyjson_get_len(text);
            }
            if (string_is(reason,"stop") && used) {
                yyjson_mut_doc *str = yyjson_mut_doc_new(NULL);
                if (!str) break;
                yyjson_mut_doc_set_root(str,yyjson_mut_strn(str,out,used));
                payload = yyjson_mut_write(str,0,NULL);
                yyjson_mut_doc_free(str);
                finish = "stop";
            } else if (!yyjson_is_null(reason)) break;
        }
        yyjson_doc_free(doc);
        doc = NULL;
    }
    yyjson_doc_free(doc);
    free(payload);
    free(line);
    return rc;
}
