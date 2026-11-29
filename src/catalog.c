#include "cxf/catalog.h"

#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static int model_compare(const void *a, const void *b) {
    const CxfModelEntry *ma = a, *mb = b;
    int by_id = strcmp(ma->id, mb->id);
    return by_id ? by_id : strcmp(ma->path, mb->path);
}

static bool model_id(const char *filename, char out[CXF_RUNTIME_NAME_CAP]) {
    size_t n = strlen(filename);
    if (n < 5u || strcmp(filename + n - 5u, ".gguf")) return false;
    n -= 5u;
    if (!n || n >= CXF_RUNTIME_NAME_CAP) return false;
    for (size_t i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)filename[i];
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.') out[i] = (char)c;
        else out[i] = '-';
    }
    out[n] = '\0';
    return true;
}

cxf_result cxf_model_catalog_scan(CxfModelCatalog *catalog,
                                  const char dirs[CXF_MODEL_DIRS_CAP][CXF_MODEL_PATH_CAP],
                                  uint32_t dir_count) {
    if (!catalog || (dir_count && !dirs) || dir_count > CXF_MODEL_DIRS_CAP)
        return CXF_ERR_RANGE;
    memset(catalog, 0, sizeof(*catalog));
    for (uint32_t i = 0; i < dir_count; ++i) {
        if (!dirs[i][0] || strlen(dirs[i]) >= CXF_MODEL_PATH_CAP) return CXF_ERR_FORMAT;
        DIR *dir = opendir(dirs[i]);
        if (!dir) { catalog->directories_failed++; continue; }
        catalog->directories_scanned++;
        struct dirent *entry;
        while ((entry = readdir(dir))) {
            CxfModelEntry item;
            memset(&item, 0, sizeof(item));
            if (!model_id(entry->d_name, item.id)) continue;
            if (snprintf(item.path, sizeof(item.path), "%s%s%s", dirs[i],
                         dirs[i][strlen(dirs[i]) - 1u] == '/' ? "" : "/",
                         entry->d_name) >= (int)sizeof(item.path)) {
                closedir(dir);
                return CXF_ERR_FORMAT;
            }
            struct stat st;
            if (lstat(item.path, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size <= 0)
                continue;
            item.bytes = (uint64_t)st.st_size;
            if (catalog->count == CXF_MODEL_CATALOG_CAP) {
                closedir(dir);
                return CXF_ERR_FULL;
            }
            catalog->entries[catalog->count++] = item;
        }
        closedir(dir);
    }
    if (catalog->count)
        qsort(catalog->entries, catalog->count, sizeof(catalog->entries[0]), model_compare);
    for (uint32_t i = 0; i < catalog->count; ++i) {
        if ((i && !strcmp(catalog->entries[i - 1u].id, catalog->entries[i].id)) ||
            (i + 1u < catalog->count &&
             !strcmp(catalog->entries[i + 1u].id, catalog->entries[i].id))) {
            catalog->entries[i].duplicate = true;
            catalog->duplicates++;
        }
    }
    return CXF_OK;
}

const CxfModelEntry *cxf_model_catalog_find(const CxfModelCatalog *catalog,
                                            const char *id) {
    if (!catalog || !id || catalog->count > CXF_MODEL_CATALOG_CAP) return NULL;
    for (uint32_t i = 0; i < catalog->count; ++i)
        if (!catalog->entries[i].duplicate && !strcmp(catalog->entries[i].id, id))
            return &catalog->entries[i];
    return NULL;
}
