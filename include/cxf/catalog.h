#ifndef CXF_CATALOG_H
#define CXF_CATALOG_H

#include <stdbool.h>
#include <stdint.h>

#include "cxf/base.h"
#include "cxf/runtime.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CXF_MODEL_CATALOG_CAP 16u
#define CXF_MODEL_DIRS_CAP 4u
#define CXF_MODEL_PATH_CAP 1024u

typedef struct CxfModelEntry {
    char id[CXF_RUNTIME_NAME_CAP];
    char path[CXF_MODEL_PATH_CAP];
    uint64_t bytes;
    bool duplicate;
} CxfModelEntry;

typedef struct CxfModelCatalog {
    CxfModelEntry entries[CXF_MODEL_CATALOG_CAP];
    uint32_t count;
    uint32_t directories_scanned;
    uint32_t directories_failed;
    uint32_t duplicates;
} CxfModelCatalog;

/* Scans only direct regular .gguf children; no recursion or symlink following. */
cxf_result cxf_model_catalog_scan(CxfModelCatalog *catalog,
                                  const char dirs[CXF_MODEL_DIRS_CAP][CXF_MODEL_PATH_CAP],
                                  uint32_t dir_count);
const CxfModelEntry *cxf_model_catalog_find(const CxfModelCatalog *catalog,
                                            const char *id);

#ifdef __cplusplus
}
#endif
#endif
