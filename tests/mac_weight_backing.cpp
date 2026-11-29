// Mac/b10938 acceptance only. Inspect live host tensor addresses without copying weights.
#include "cxf/llama.h"
#include "llama_internal.h"
#include "llama-model.h"
#include "gguf.h"
#include <libproc.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <set>

static bool backed_by_file(uintptr_t start, size_t length, uint64_t file_offset, const struct stat &file) {
    uintptr_t cursor = start;
    while (cursor - start < length) {
        proc_regionwithpathinfo region{};
        int n = proc_pidinfo(getpid(), PROC_PIDREGIONPATHINFO, cursor, &region, sizeof(region));
        assert(n == sizeof(region));
        const auto &vm = region.prp_prinfo;
        const auto &node = region.prp_vip.vip_vi.vi_stat;
        assert(vm.pri_address <= cursor && cursor - vm.pri_address < vm.pri_size);
        if (node.vst_dev != static_cast<uint32_t>(file.st_dev) || node.vst_ino != file.st_ino)
            return false;
        assert(vm.pri_offset + (cursor - vm.pri_address) == file_offset + (cursor - start));
        cursor = vm.pri_address + vm.pri_size;
    }
    return true;
}

int main(int argc, char **argv) {
    assert(argc == 4);
    cxf_llama_params p = cxf_llama_default_params();
    p.model_path = argv[1];
    p.backend_path = argv[2];
    std::string mode = argv[3];
    if (mode == "mmap") p.load_mode = CXF_LLAMA_LOAD_MMAP;
    else if (mode == "none") p.load_mode = CXF_LLAMA_LOAD_NONE;
    else assert(mode == "auto");
    cxf_llama *engine = nullptr;
    assert(cxf_llama_open(&p, &engine) == CXF_OK);
    cxf_llama_session session;
    assert(cxf_llama_session_new(engine, &session) == CXF_OK);
    const char input[] = "The next five numbers after 1, 2, 3 are";
    int32_t tokens[64];
    uint32_t count;
    assert(cxf_llama_tokenize(engine, input, sizeof(input)-1, true, tokens, 64, &count) == CXF_OK);
    assert(cxf_llama_append(engine, session, 1, tokens, count) == CXF_OK);
    std::vector<int32_t> generated;
    for (unsigned i = 0; i < 8; ++i) {
        cxf_llama_view view;
        uint32_t used;
        int32_t token;
        assert(cxf_llama_session_view(engine, session, &view) == CXF_OK);
        assert(cxf_llama_prefill(engine, session, view.revision, 512, true, &used) == CXF_OK);
        assert(used == (i ? 1u : count));
        assert(cxf_llama_greedy(engine, session, view.revision, &token) == CXF_OK);
        generated.push_back(token);
        if (cxf_llama_is_eog(engine, token)) break;
        assert(cxf_llama_append(engine, session, view.revision, &token, 1) == CXF_OK);
    }

    rusage_info_v2 usage{};
    assert(proc_pid_rusage(getpid(), RUSAGE_INFO_V2, reinterpret_cast<rusage_info_t *>(&usage)) == 0);
    // Read GGUF metadata only. Group all backend references to the same source tensor,
    // including the input/output heads when the model ties their weights.
    gguf_context *meta = gguf_init_from_file(argv[1], {true, nullptr});
    struct stat file{};
    assert(meta && stat(argv[1], &file) == 0);
    const auto &tensors = llama_internal_get_tensor_map(cxf_llama_native_model(engine));
    size_t unique_bytes = 0, multiple_address_bytes = 0, file_bytes = 0;
    size_t metal_refs = 0, tied_refs = 0;
    bool cpu_embedding = false, metal_embedding = false;
    std::map<int64_t, std::set<uintptr_t>> addresses;
    std::set<int64_t> file_tensors;
    for (const auto &[name, tensor] : tensors) {
        const int64_t id = gguf_find_tensor(meta, name.c_str());
        assert(id >= 0 && tensor->data && tensor->buffer);
        size_t bytes = gguf_get_tensor_size(meta, id);
        assert(bytes == ggml_nbytes(tensor));
        uintptr_t start = reinterpret_cast<uintptr_t>(tensor->data);
        auto &seen = addresses[id];
        if (seen.empty()) unique_bytes += bytes;
        else {
            assert(name == "token_embd.weight");
            ++tied_refs;
            for (uintptr_t prior : seen)
                assert(start == prior || start + bytes <= prior || prior + bytes <= start);
            if (!seen.count(start)) multiple_address_bytes += bytes;
        }
        seen.insert(start);
        if (backed_by_file(start, bytes, gguf_get_data_offset(meta) + gguf_get_tensor_offset(meta, id), file)
            && file_tensors.insert(id).second) file_bytes += bytes;
        const std::string buffer = ggml_backend_buffer_name(tensor->buffer);
        bool metal = buffer.find("MTL") != std::string::npos || buffer.find("Metal") != std::string::npos;
        if (metal) ++metal_refs;
        if (name == "token_embd.weight") {
            metal_embedding |= metal;
            cpu_embedding |= buffer.find("CPU") != std::string::npos;
        }
    }
    assert(static_cast<int64_t>(addresses.size()) == gguf_get_n_tensors(meta));
    assert(metal_refs && tied_refs == 1 && cpu_embedding && metal_embedding);
    std::printf("{\"mode\":\"%s\",\"tensor_refs\":%zu,\"distinct_tensors\":%zu,"
                "\"metal_refs\":%zu,\"tied_refs\":%zu,\"payload_bytes\":%zu,"
                "\"file_backed_payload_bytes\":%zu,\"extra_tied_address_bytes\":%zu,"
                "\"resident_bytes\":%llu,\"physical_footprint_bytes\":%llu,\"generated_ids\":[",
                argv[3], tensors.size(), addresses.size(), metal_refs, tied_refs, unique_bytes,
                file_bytes, multiple_address_bytes, (unsigned long long)usage.ri_resident_size,
                (unsigned long long)usage.ri_phys_footprint);
    for (size_t i = 0; i < generated.size(); ++i) std::printf("%s%d", i ? "," : "", generated[i]);
    std::puts("]}");
    gguf_free(meta);
    cxf_llama_close(engine);
}
