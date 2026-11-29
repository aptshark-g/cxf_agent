/* Compile the pinned reader consistently in make and optional native builders. */
#define YYJSON_READER_DEPTH_LIMIT 65
#define YYJSON_DISABLE_NON_STANDARD 1
#include "../third_party/yyjson/yyjson.c"
