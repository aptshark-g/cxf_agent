#include "cxf/runtime.h"

#include <string.h>

#define CXF_RUNTIME_CAP_MASK (CXF_RUNTIME_CAP_STREAM | CXF_RUNTIME_CAP_TOOLS | \
    CXF_RUNTIME_CAP_DIRECT_KV | CXF_RUNTIME_CAP_SESSION_FORK | \
    CXF_RUNTIME_CAP_INC_PREFILL | CXF_RUNTIME_CAP_CANCEL | \
    CXF_RUNTIME_CAP_FALLBACK_HTTP)

static bool runtime_text(const char *s, size_t cap, bool allow_empty) {
    if (!s) return false;
    size_t n = 0;
    while (n < cap && s[n]) {
        unsigned char c = (unsigned char)s[n++];
        if (c < 0x20u || c == 0x7fu) return false;
    }
    return n < cap && (allow_empty || n != 0u);
}

static bool runtime_name(const char *s) {
    if (!runtime_text(s, CXF_RUNTIME_NAME_CAP, false)) return false;
    for (size_t i = 0; s[i]; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.'))
            return false;
    }
    return true;
}

static bool runtime_kind(CxfRuntimeKind kind) {
    return kind >= CXF_RUNTIME_KIND_HTTP && kind <= CXF_RUNTIME_KIND_COMPOSITE;
}

static bool runtime_state(CxfRuntimeState state) {
    return state >= CXF_RUNTIME_STOPPED && state <= CXF_RUNTIME_FAILED;
}

void cxf_runtime_registry_init(CxfRuntimeRegistry *registry) {
    if (!registry) return;
    memset(registry, 0, sizeof(*registry));
    registry->active = UINT32_MAX;
}

const CxfRuntimeDescriptor *cxf_runtime_find(const CxfRuntimeRegistry *registry,
                                             const char *name) {
    if (!registry || !runtime_name(name) || registry->count > CXF_RUNTIME_REGISTRY_CAP)
        return NULL;
    for (uint32_t i = 0; i < registry->count; ++i)
        if (!strcmp(registry->entries[i].name, name)) return &registry->entries[i];
    return NULL;
}

CxfRuntimeDescriptor *cxf_runtime_find_mut(CxfRuntimeRegistry *registry,
                                           const char *name) {
    return (CxfRuntimeDescriptor *)cxf_runtime_find(registry, name);
}

cxf_result cxf_runtime_register(CxfRuntimeRegistry *registry,
                                const CxfRuntimeDescriptor *descriptor) {
    if (!registry || !descriptor) return CXF_ERR_RANGE;
    if (registry->count > CXF_RUNTIME_REGISTRY_CAP ||
        !runtime_name(descriptor->name) ||
        !runtime_text(descriptor->model, sizeof(descriptor->model), true) ||
        !runtime_text(descriptor->target, CXF_RUNTIME_TARGET_CAP, false) ||
        !runtime_kind(descriptor->kind) || !runtime_state(descriptor->state) ||
        (descriptor->ownership != CXF_RUNTIME_ATTACHED &&
         descriptor->ownership != CXF_RUNTIME_OWNED) ||
        (descriptor->capabilities & ~(uint32_t)CXF_RUNTIME_CAP_MASK))
        return CXF_ERR_FORMAT;
    if (cxf_runtime_find(registry, descriptor->name)) return CXF_ERR_DEP;
    if (registry->count == CXF_RUNTIME_REGISTRY_CAP) return CXF_ERR_FULL;
    registry->entries[registry->count++] = *descriptor;
    return CXF_OK;
}

cxf_result cxf_runtime_select(CxfRuntimeRegistry *registry, const char *name) {
    if (!registry || !runtime_name(name)) return CXF_ERR_RANGE;
    const CxfRuntimeDescriptor *next = cxf_runtime_find(registry, name);
    if (!next) return CXF_ERR_BAD_HANDLE;
    uint32_t index = (uint32_t)(next - registry->entries);
    if (index == registry->active) return CXF_OK;
    if (next->state != CXF_RUNTIME_READY) return CXF_ERR_RANGE;
    for (uint32_t i = 0; i < registry->count; ++i)
        if (registry->entries[i].state == CXF_RUNTIME_BUSY) return CXF_ERR_DEP;
    registry->active = index;
    return CXF_OK;
}

const CxfRuntimeDescriptor *cxf_runtime_active(const CxfRuntimeRegistry *registry) {
    if (!registry || registry->active >= registry->count ||
        registry->count > CXF_RUNTIME_REGISTRY_CAP) return NULL;
    return &registry->entries[registry->active];
}

cxf_result cxf_runtime_set_state(CxfRuntimeRegistry *registry, const char *name,
                                 CxfRuntimeState state) {
    CxfRuntimeDescriptor *entry;
    if (!runtime_state(state)) return CXF_ERR_FORMAT;
    entry = cxf_runtime_find_mut(registry, name);
    if (!entry) return registry && runtime_name(name) ? CXF_ERR_BAD_HANDLE : CXF_ERR_RANGE;
    entry->state = state;
    return CXF_OK;
}

const char *cxf_runtime_kind_str(CxfRuntimeKind kind) {
    switch (kind) {
        case CXF_RUNTIME_KIND_HTTP: return "http";
        case CXF_RUNTIME_KIND_NATIVE: return "native";
        case CXF_RUNTIME_KIND_SERVICE: return "service";
        case CXF_RUNTIME_KIND_COMPOSITE: return "composite";
        default: return "unknown";
    }
}

const char *cxf_runtime_state_str(CxfRuntimeState state) {
    switch (state) {
        case CXF_RUNTIME_STOPPED: return "stopped";
        case CXF_RUNTIME_READY: return "ready";
        case CXF_RUNTIME_BUSY: return "busy";
        case CXF_RUNTIME_FAILED: return "failed";
        default: return "unknown";
    }
}

const char *cxf_runtime_ownership_str(CxfRuntimeOwnership ownership) {
    switch (ownership) {
        case CXF_RUNTIME_ATTACHED: return "attach";
        case CXF_RUNTIME_OWNED: return "own";
        default: return "unknown";
    }
}
