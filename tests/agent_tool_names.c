#include "agent_llm.h"
#include "agent_action.h"
#include <string.h>

/* Tool identity is local; the wire spelling is not an authority grant. */
bool agent_llm_tool_name_encode(const char *s, uint32_t n, char *out) {
    if (!s || !out || !n || n >= AGENT_LLM_TOOL_NAME_CAP) return false;
    bool dot = true;
    for (uint32_t i = 0; i < n; i++) {
        unsigned char ch = (unsigned char)s[i];
        if (ch == '.') {
            if (dot || i + 1 == n) return false;
            out[i] = '_'; dot = true;
        } else {
            if (!((ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') ||
                  (ch >= '0' && ch <= '9') || ch == '_' || ch == '-')) return false;
            out[i] = (char)ch; dot = false;
        }
    }
    out[n] = 0;
    return true;
}

cxf_result agent_llm_tool_names_init(AgentToolNames *out, const AgentToolSpec *specs, uint32_t n) {
    if (!out || (n && !specs)) return CXF_ERR_RANGE;
    if (n > AGENT_LLM_TOOL_CATALOG_CAP) return CXF_ERR_FULL;
    AgentToolNames next = {0};
    for (uint32_t i = 0; i < n; i++) {
        const char *name = specs[i].name;
        if (!name || !agent_llm_tool_name_encode(name, (uint32_t)strlen(name), next.entries[i].wire))
            return CXF_ERR_FORMAT;
        next.entries[i].internal = name;
        for (uint32_t j = 0; j < i; j++)
            if (!strcmp(next.entries[j].wire, next.entries[i].wire)) return CXF_ERR_FORMAT;
    }
    next.count = n;
    *out = next;
    return CXF_OK;
}

static const AgentToolName *tool_name_find(const AgentToolNames *names, const char *s, uint32_t n) {
    if (!names || !s || names->count > AGENT_LLM_TOOL_CATALOG_CAP) return NULL;
    for (uint32_t i = 0; i < names->count; i++) {
        const AgentToolName *e = &names->entries[i];
        if (strlen(e->internal) == n && (!memcmp(e->internal, s, n) || !memcmp(e->wire, s, n))) return e;
    }
    return NULL;
}
const char *agent_llm_tool_internal(const AgentToolNames *names, const char *s, uint32_t n) {
    const AgentToolName *e = tool_name_find(names, s, n);
    return e ? e->internal : NULL;
}
const char *agent_llm_tool_wire(const AgentToolNames *names, const char *s, uint32_t n) {
    const AgentToolName *e = tool_name_find(names, s, n);
    return e ? e->wire : NULL;
}
cxf_result agent_llm_map_actions(const AgentToolNames *names, char *out, uint32_t n) {
    if (!names || !out || names->count > AGENT_LLM_TOOL_CATALOG_CAP) return CXF_ERR_RANGE;
    for (uint32_t off = 0; off < n;) {
        AgentAct a;
        if (!agent_act_decode(out + off, n - off, &a) || agent_act_bytes(&a) > n - off)
            return CXF_ERR_FORMAT;
        off += agent_act_bytes(&a);
    }
    for (uint32_t off = 0; off < n;) {
        AgentAct a;
        (void)agent_act_decode(out + off, n - off, &a);
        if (a.kind == AGENT_ACT_CALL) {
            const char *internal = agent_llm_tool_internal(names, a.cap, a.cap_len);
            if (internal) memcpy((char *)a.cap, internal, a.cap_len);
        }
        off += agent_act_bytes(&a);
    }
    return CXF_OK;
}

uint32_t agent_llm_render_tools_named(const AgentToolSpec *specs, uint32_t n,
                                     const AgentToolNames *names, char *out, uint32_t cap) {
    if (!names || n > AGENT_LLM_TOOL_CATALOG_CAP || names->count != n || (n && !specs)) return 0;
    AgentToolSpec mapped[AGENT_LLM_TOOL_CATALOG_CAP];
    for (uint32_t i = 0; i < n; i++) {
        if (!specs[i].name || strcmp(specs[i].name, names->entries[i].internal)) return 0;
        mapped[i] = specs[i];
        mapped[i].name = names->entries[i].wire;
    }
    return agent_llm_render_tools(mapped, n, out, cap);
}
