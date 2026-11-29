#include "cxf/runtime.h"

#include <stdio.h>
#include <string.h>

static unsigned checks;

#define CHECK(c) do { ++checks; if (!(c)) { \
    fprintf(stderr, "runtime check failed at %s:%d: %s\n", __FILE__, __LINE__, #c); \
    return 1; } } while (0)

static CxfRuntimeDescriptor descriptor(const char *name) {
    CxfRuntimeDescriptor d;
    memset(&d, 0, sizeof(d));
    snprintf(d.name, sizeof(d.name), "%s", name);
    snprintf(d.model, sizeof(d.model), "test-model");
    snprintf(d.target, sizeof(d.target), "local-target");
    d.kind = CXF_RUNTIME_KIND_NATIVE;
    d.state = CXF_RUNTIME_READY;
    d.ownership = CXF_RUNTIME_ATTACHED;
    d.capabilities = CXF_RUNTIME_CAP_TOOLS | CXF_RUNTIME_CAP_DIRECT_KV;
    d.config_revision = 1;
    return d;
}

int main(void) {
    CxfRuntimeRegistry r;
    CxfRuntimeDescriptor d = descriptor("unused");
    memset(&r, 0xa5, sizeof(r));
    cxf_runtime_registry_init(NULL);
    cxf_runtime_registry_init(&r);
    CHECK(r.count == 0 && r.active == UINT32_MAX);
    CHECK(cxf_runtime_active(&r) == NULL);
    CHECK(cxf_runtime_find(NULL, "native") == NULL);
    CHECK(cxf_runtime_find(&r, NULL) == NULL);
    CHECK(cxf_runtime_find(&r, "missing") == NULL);

    CHECK(cxf_runtime_register(NULL, &d) == CXF_ERR_RANGE);
    CHECK(cxf_runtime_register(&r, NULL) == CXF_ERR_RANGE);
    d = descriptor("bad name");
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    d = descriptor("");
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    d = descriptor("native");
    memset(d.name, 'x', sizeof(d.name));
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    d = descriptor("native");
    d.kind = (CxfRuntimeKind)99;
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    d.state = (CxfRuntimeState)99;
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    d.state = CXF_RUNTIME_READY;
    d.ownership = (CxfRuntimeOwnership)99;
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    d.ownership = CXF_RUNTIME_ATTACHED;
    d.capabilities = 1u << 31;
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    memset(d.target, 0, sizeof(d.target));
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FORMAT);
    CHECK(r.count == 0 && r.active == UINT32_MAX);

    d = descriptor("native");
    CHECK(cxf_runtime_register(&r, &d) == CXF_OK);
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_DEP);
    CHECK(r.count == 1);
    CHECK(cxf_runtime_find(&r, "native") == &r.entries[0]);
    CHECK(cxf_runtime_find_mut(&r, "native") == &r.entries[0]);
    CHECK(cxf_runtime_select(&r, NULL) == CXF_ERR_RANGE);
    CHECK(cxf_runtime_select(&r, "missing") == CXF_ERR_BAD_HANDLE);
    CHECK(cxf_runtime_select(&r, "native") == CXF_OK);
    CHECK(cxf_runtime_active(&r) == &r.entries[0]);

    d = descriptor("http");
    d.kind = CXF_RUNTIME_KIND_HTTP;
    d.capabilities = CXF_RUNTIME_CAP_TOOLS | CXF_RUNTIME_CAP_FALLBACK_HTTP;
    CHECK(cxf_runtime_register(&r, &d) == CXF_OK);
    CHECK(cxf_runtime_set_state(&r, "http", CXF_RUNTIME_STOPPED) == CXF_OK);
    CHECK(cxf_runtime_select(&r, "http") == CXF_ERR_RANGE);
    CHECK(cxf_runtime_active(&r) == &r.entries[0]);
    CHECK(cxf_runtime_set_state(&r, "http", CXF_RUNTIME_READY) == CXF_OK);
    CHECK(cxf_runtime_set_state(&r, "native", CXF_RUNTIME_BUSY) == CXF_OK);
    CHECK(cxf_runtime_select(&r, "http") == CXF_ERR_DEP);
    CHECK(cxf_runtime_select(&r, "native") == CXF_OK);
    CHECK(cxf_runtime_active(&r) == &r.entries[0]);
    CHECK(cxf_runtime_set_state(&r, "native", CXF_RUNTIME_READY) == CXF_OK);
    CHECK(cxf_runtime_select(&r, "http") == CXF_OK);
    CHECK(cxf_runtime_active(&r) == &r.entries[1]);
    CHECK(cxf_runtime_set_state(&r, "http", CXF_RUNTIME_FAILED) == CXF_OK);
    CHECK(cxf_runtime_active(&r) == &r.entries[1]);
    CHECK(cxf_runtime_select(&r, "http") == CXF_OK);
    CHECK(cxf_runtime_set_state(&r, "missing", CXF_RUNTIME_READY) == CXF_ERR_BAD_HANDLE);
    CHECK(cxf_runtime_set_state(&r, "http", (CxfRuntimeState)12) == CXF_ERR_FORMAT);

    for (uint32_t i = 2; i < CXF_RUNTIME_REGISTRY_CAP; ++i) {
        char name[CXF_RUNTIME_NAME_CAP];
        snprintf(name, sizeof(name), "runtime-%u", i);
        d = descriptor(name);
        CHECK(cxf_runtime_register(&r, &d) == CXF_OK);
    }
    d = descriptor("overflow");
    CHECK(cxf_runtime_register(&r, &d) == CXF_ERR_FULL);
    CHECK(r.count == CXF_RUNTIME_REGISTRY_CAP);

    CHECK(!strcmp(cxf_runtime_kind_str(CXF_RUNTIME_KIND_HTTP), "http"));
    CHECK(!strcmp(cxf_runtime_kind_str(CXF_RUNTIME_KIND_NATIVE), "native"));
    CHECK(!strcmp(cxf_runtime_kind_str(CXF_RUNTIME_KIND_SERVICE), "service"));
    CHECK(!strcmp(cxf_runtime_kind_str(CXF_RUNTIME_KIND_COMPOSITE), "composite"));
    CHECK(!strcmp(cxf_runtime_kind_str((CxfRuntimeKind)0), "unknown"));
    CHECK(!strcmp(cxf_runtime_state_str(CXF_RUNTIME_STOPPED), "stopped"));
    CHECK(!strcmp(cxf_runtime_state_str(CXF_RUNTIME_READY), "ready"));
    CHECK(!strcmp(cxf_runtime_state_str(CXF_RUNTIME_BUSY), "busy"));
    CHECK(!strcmp(cxf_runtime_state_str(CXF_RUNTIME_FAILED), "failed"));
    CHECK(!strcmp(cxf_runtime_state_str((CxfRuntimeState)22), "unknown"));
    CHECK(!strcmp(cxf_runtime_ownership_str(CXF_RUNTIME_ATTACHED), "attach"));
    CHECK(!strcmp(cxf_runtime_ownership_str(CXF_RUNTIME_OWNED), "own"));
    CHECK(!strcmp(cxf_runtime_ownership_str((CxfRuntimeOwnership)9), "unknown"));
    printf("test_runtime: %u checks passed\n", checks);
    return 0;
}
