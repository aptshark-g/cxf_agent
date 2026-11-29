#include "cxf/catalog.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>

static unsigned checks;
#define CHECK(c) do { ++checks; if (!(c)) { \
    fprintf(stderr, "catalog check failed at %d: %s\n", __LINE__, #c); return 1; } } while (0)

static void put_file(const char *dir, const char *name) {
    char path[CXF_MODEL_PATH_CAP];
    snprintf(path, sizeof(path), "%s/%s", dir, name);
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0 || write(fd, "GGUF", 4u) != 4u) _exit(2);
    close(fd);
}

int main(void) {
    char root[] = "/tmp/cxf-catalog-XXXXXX";
    char dirs[CXF_MODEL_DIRS_CAP][CXF_MODEL_PATH_CAP] = {{0}};
    CxfModelCatalog catalog;
    CHECK(mkdtemp(root) != NULL);
    snprintf(dirs[0], sizeof(dirs[0]), "%s/a", root);
    snprintf(dirs[1], sizeof(dirs[1]), "%s/b", root);
    snprintf(dirs[2], sizeof(dirs[2]), "%s/missing", root);
    CHECK(mkdir(dirs[0], 0700) == 0 && mkdir(dirs[1], 0700) == 0);
    put_file(dirs[0], "zeta.gguf");
    put_file(dirs[0], "alpha one.gguf");
    put_file(dirs[0], "ignore.txt");
    put_file(dirs[1], "zeta.gguf");
    char link[CXF_MODEL_PATH_CAP], target[CXF_MODEL_PATH_CAP];
    snprintf(link, sizeof(link), "%s/link.gguf", dirs[0]);
    snprintf(target, sizeof(target), "%s/zeta.gguf", dirs[0]);
    CHECK(symlink(target, link) == 0);
    CHECK(cxf_model_catalog_scan(NULL, dirs, 1u) == CXF_ERR_RANGE);
    CHECK(cxf_model_catalog_scan(&catalog, NULL, 1u) == CXF_ERR_RANGE);
    CHECK(cxf_model_catalog_scan(&catalog, dirs, 5u) == CXF_ERR_RANGE);
    CHECK(cxf_model_catalog_scan(&catalog, dirs, 3u) == CXF_OK);
    CHECK(catalog.count == 3u && catalog.directories_scanned == 2u);
    CHECK(catalog.directories_failed == 1u && catalog.duplicates == 2u);
    CHECK(!strcmp(catalog.entries[0].id, "alpha-one"));
    CHECK(catalog.entries[0].bytes == 4u && !catalog.entries[0].duplicate);
    CHECK(cxf_model_catalog_find(&catalog, "alpha-one") == &catalog.entries[0]);
    CHECK(cxf_model_catalog_find(&catalog, "zeta") == NULL);
    CHECK(cxf_model_catalog_find(&catalog, "missing") == NULL);
    CHECK(cxf_model_catalog_find(NULL, "zeta") == NULL);
    CHECK(unlink(link) == 0);
    CHECK(unlink(target) == 0);
    snprintf(target, sizeof(target), "%s/zeta.gguf", dirs[1]);
    CHECK(unlink(target) == 0);
    snprintf(target, sizeof(target), "%s/alpha one.gguf", dirs[0]);
    CHECK(unlink(target) == 0);
    snprintf(target, sizeof(target), "%s/ignore.txt", dirs[0]);
    CHECK(unlink(target) == 0);
    CHECK(rmdir(dirs[0]) == 0 && rmdir(dirs[1]) == 0 && rmdir(root) == 0);
    printf("test_catalog: %u checks passed\n", checks);
    return 0;
}
