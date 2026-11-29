/* Private to agentctl. Each launcher window owns one process and one ordered history. */
typedef struct WindowWrite {
    const char *tool;
    uint32_t len;
    char args[AGENT_LLM_TOOL_ARGS_CAP];
} WindowWrite;

static struct {
    AgentConvoView views[128];
    char bytes[AGENT_LLM_REQ_CAP];
    uint32_t count, used, calls;
    WindowWrite writes[64];
    uint32_t write_count;
    bool enabled, full, uncertain;
} window_history;

static char *window_copy(const char *data, uint32_t len) {
    if (len > sizeof window_history.bytes - window_history.used) {
        window_history.full = true;
        return NULL;
    }
    char *dst = window_history.bytes + window_history.used;
    if (len) memcpy(dst, data, len);
    window_history.used += len;
    return dst;
}

static void window_add(AgentConvoView view) {
    if (window_history.full || window_history.count == sizeof window_history.views / sizeof *window_history.views) {
        window_history.full = true;
        return;
    }
    view.text = window_copy(view.text, view.text_len);
    view.args = window_copy(view.args, view.args_len);
    if (!window_history.full) window_history.views[window_history.count++] = view;
}

static void window_receipt(const char *tool, const char *args, uint32_t n,
                           const char *body, uint32_t len, bool done) {
    /* cap names have static registry lifetime. Result bytes come from the host, never from editable text. */
    uint32_t id = ++window_history.calls;
    window_add((AgentConvoView){.kind=AGENT_CONVO_CALL, .call_id=id, .name=tool,
                               .name_len=(uint32_t)strlen(tool), .args=args, .args_len=n});
    if (!done && len && body[len-1]=='\n') len--;
    window_add((AgentConvoView){.kind=AGENT_CONVO_TOOL, .call_id=id, .text=body, .text_len=len});
}

static bool window_write(const char *name) {
    return !strcmp(name,"fs.write_new") || !strcmp(name,"fs.write_apply") ||
           !strcmp(name,"fs.edit") || !strcmp(name,"fs.replace_line") || !strcmp(name,"fs.append");
}

static bool window_receipt_starts(const AgentConvoView *v, const char *prefix) {
    size_t n = strlen(prefix);
    return v->text_len >= n && !memcmp(v->text,prefix,n);
}

static bool window_committed(const AgentConvoView *v) {
    return window_receipt_starts(v,"new ") || window_receipt_starts(v,"wrote ") ||
           window_receipt_starts(v,"same ") || window_receipt_starts(v,"#edit status=applied ") ||
           window_receipt_starts(v,"#edit status=same ");
}

/* Retain successful primitive calls for the entire window, even after later edits. */
static WindowWrite *window_write_slot(const char *tool, const char *args, uint32_t len) {
    for (uint32_t i=0; i<window_history.write_count; i++) {
        WindowWrite *w=&window_history.writes[i];
        if (w->len==len && !strcmp(w->tool,tool) && !memcmp(w->args,args,len)) return w;
    }
    if (window_history.write_count == sizeof window_history.writes / sizeof *window_history.writes)
        return NULL;
    return &window_history.writes[window_history.write_count];
}

static void window_reset(void) {
    memset(&window_history,0,sizeof window_history);
    window_history.enabled=true;
    g_llm.history=NULL;
    g_llm.history_count=0;
}
