#ifndef CXF_RUNTIME_H
#define CXF_RUNTIME_H

/* Control-plane registry only. Native token/KV objects never pass through it. */

#include <stdbool.h>
#include <stdint.h>

#include "cxf/base.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CXF_RUNTIME_NAME_CAP 48u
#define CXF_RUNTIME_TARGET_CAP 256u
#define CXF_RUNTIME_REGISTRY_CAP 8u

typedef enum CxfRuntimeKind {
    CXF_RUNTIME_KIND_HTTP = 1,
    CXF_RUNTIME_KIND_NATIVE = 2,
    CXF_RUNTIME_KIND_SERVICE = 3,
    CXF_RUNTIME_KIND_COMPOSITE = 4
} CxfRuntimeKind;

typedef enum CxfRuntimeState {
    CXF_RUNTIME_STOPPED = 0,
    CXF_RUNTIME_READY,
    CXF_RUNTIME_BUSY,
    CXF_RUNTIME_FAILED
} CxfRuntimeState;

typedef enum CxfRuntimeOwnership {
    CXF_RUNTIME_ATTACHED = 0,
    CXF_RUNTIME_OWNED
} CxfRuntimeOwnership;

enum {
    CXF_RUNTIME_CAP_STREAM        = 1u << 0,
    CXF_RUNTIME_CAP_TOOLS         = 1u << 1,
    CXF_RUNTIME_CAP_DIRECT_KV     = 1u << 2,
    CXF_RUNTIME_CAP_SESSION_FORK  = 1u << 3,
    CXF_RUNTIME_CAP_INC_PREFILL   = 1u << 4,
    CXF_RUNTIME_CAP_CANCEL        = 1u << 5,
    CXF_RUNTIME_CAP_FALLBACK_HTTP = 1u << 6
};

typedef struct CxfRuntimeDescriptor {
    char name[CXF_RUNTIME_NAME_CAP];
    char model[64];
    char target[CXF_RUNTIME_TARGET_CAP];
    CxfRuntimeKind kind;
    CxfRuntimeState state;
    CxfRuntimeOwnership ownership;
    uint32_t capabilities;
    uint32_t config_revision;
} CxfRuntimeDescriptor;

typedef struct CxfRuntimeRegistry {
    CxfRuntimeDescriptor entries[CXF_RUNTIME_REGISTRY_CAP];
    uint32_t count;
    uint32_t active;
} CxfRuntimeRegistry;

void cxf_runtime_registry_init(CxfRuntimeRegistry *registry);
cxf_result cxf_runtime_register(CxfRuntimeRegistry *registry,
                                const CxfRuntimeDescriptor *descriptor);
const CxfRuntimeDescriptor *cxf_runtime_find(const CxfRuntimeRegistry *registry,
                                             const char *name);
CxfRuntimeDescriptor *cxf_runtime_find_mut(CxfRuntimeRegistry *registry,
                                           const char *name);
cxf_result cxf_runtime_select(CxfRuntimeRegistry *registry, const char *name);
const CxfRuntimeDescriptor *cxf_runtime_active(const CxfRuntimeRegistry *registry);
cxf_result cxf_runtime_set_state(CxfRuntimeRegistry *registry, const char *name,
                                 CxfRuntimeState state);
const char *cxf_runtime_kind_str(CxfRuntimeKind kind);
const char *cxf_runtime_state_str(CxfRuntimeState state);
const char *cxf_runtime_ownership_str(CxfRuntimeOwnership ownership);

#ifdef __cplusplus
}
#endif
#endif
