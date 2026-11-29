#define OMPI_SKIP_MPICXX 1
#include <mpi.h>
#ifdef CXF_MPI_ULFM
#include <mpi-ext.h>
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>
#endif

#include <array>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <string_view>
#include <sys/resource.h>

#include "agent_native.h"
extern "C" {
#include "agent_action.h"
#include "agent_basic.h"
}

namespace {
constexpr int Controller = 0, Inference = 1, Tools = 2, Request = 1, Reply = 2;
constexpr uint32_t MaxTasks = 16, Context = 4096, Batch = 128, Threads = 4;
constexpr std::string_view ReadName = "fs.read";
enum Op : uint32_t { Stop, Begin, First, Follow, Live, End, Read, Inspect, Crash };
enum Mode : uint32_t { Cold, Reuse, Shared };
#ifdef CXF_MPI_ULFM
enum Failure { NoFailure, ToolBeforeRead, ToolAfterRead, ToolAfterReceipt, InferenceLost };
#endif

/* Local ranks run the same binary. Only value types cross this boundary. */
struct Frame {
    Op op = Stop;
    uint32_t id = 0, slot = 0, size = 0, value = 0;
    int32_t status = CXF_OK;
    uint64_t prefill = 0, first_ns = 0, stored = 0, shared = 0, rss = 0;
    std::array<int32_t, 3> tokens{};
    char bytes[AGENT_LLM_REQ_CAP]{};
};

struct Options {
    const char *model = nullptr, *backend = nullptr, *root = nullptr, *ask = nullptr;
    Mode mode = Cold;
    uint32_t tasks = 1, repetitions = 1;
    int32_t gpu_layers = 0;
#ifdef CXF_MPI_ULFM
    Failure failure = NoFailure;
    const char *witness = nullptr;
#endif
};

[[noreturn]] void fail(const char *reason) {
    std::fprintf(stderr, "agentctl-mpi: %s\n", reason);
    MPI_Abort(MPI_COMM_WORLD, 2);
    std::abort();
}

void mpi(int result) {
    if (result != MPI_SUCCESS) fail("MPI transport error");
}

uint64_t now_ns() {
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}

uint64_t peak_rss() {
    rusage usage{};
    if (getrusage(RUSAGE_SELF, &usage) != 0 || usage.ru_maxrss <= 0) fail("cannot read peak RSS");
#ifdef __APPLE__
    return usage.ru_maxrss;
#else
    return uint64_t(usage.ru_maxrss) * 1024;
#endif
}

void check(const Frame &f, const MPI_Status &status, int peer, int tag) {
    int count = 0;
    mpi(MPI_Get_count(&status, MPI_BYTE, &count));
    if (count != static_cast<int>(sizeof(Frame)) || status.MPI_SOURCE != peer || status.MPI_TAG != tag ||
        f.size > sizeof f.bytes || f.slot >= MaxTasks) fail("invalid frame");
}

Frame receive(int peer, int tag) {
    Frame f;
    MPI_Status status;
    mpi(MPI_Recv(&f, sizeof f, MPI_BYTE, peer, tag, MPI_COMM_WORLD, &status));
    check(f, status, peer, tag);
    return f;
}

void send(const Frame &f, int peer, int tag) {
    mpi(MPI_Send(&f, sizeof f, MPI_BYTE, peer, tag, MPI_COMM_WORLD));
}

Frame request(Op op, uint32_t id = 0, uint32_t slot = 0, std::string_view text = {}) {
    if (text.size() > sizeof(Frame::bytes)) fail("transcript exceeds frame capacity");
    Frame f;
    f.op = op;
    f.id = id;
    f.slot = slot;
    f.size = static_cast<uint32_t>(text.size());
    if (f.size) std::memcpy(f.bytes, text.data(), f.size);
    return f;
}

void match(const Frame &answer, const Frame &request) {
    if (answer.op != request.op || answer.id != request.id || answer.slot != request.slot)
        fail("unexpected task or phase");
}

Frame infer(const Frame &f) {
    send(f, Inference, Request);
    Frame answer = receive(Inference, Reply);
    match(answer, f);
    return answer;
}

std::string fixture_prompt() {
    std::string text = "Read the matching source fragment using fs.read. Report only its summary.\n";
    for (unsigned i = 0; i < 48; ++i)
        text += "The archive contains a stable build recipe and a short audit note.\n";
    return text;
}

uint32_t number(const char *text, uint32_t max) {
    uint32_t value = 0;
    const char *end = text + std::strlen(text);
    auto result = std::from_chars(text, end, value);
    if (result.ec != std::errc{} || result.ptr != end || !value || value > max) fail("invalid numeric option");
    return value;
}

Options options(int argc, char **argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string_view key(argv[i]);
        if (++i >= argc) fail("missing option value");
        const char *value = argv[i];
        if (key == "--model") o.model = value;
        else if (key == "--backend") o.backend = value;
        else if (key == "--root") o.root = value;
        else if (key == "--ask") o.ask = value;
        else if (key == "--tasks") o.tasks = number(value, MaxTasks);
        else if (key == "--gpu-layers") o.gpu_layers = !std::strcmp(value, "0") ? 0 : number(value, 99);
        else if (key == "--repetitions") o.repetitions = number(value, 100);
#ifdef CXF_MPI_ULFM
        else if (key == "--ulfm-witness") o.witness = value;
        else if (key == "--ulfm-check") {
            const std::string_view mode(value);
            if (mode == "tool-before-read") o.failure = ToolBeforeRead;
            else if (mode == "tool-after-read") o.failure = ToolAfterRead;
            else if (mode == "tool-after-receipt") o.failure = ToolAfterReceipt;
            else if (mode == "inference") o.failure = InferenceLost;
            else fail("unknown ULFM failure case");
        }
#endif
        else if (key == "--mode") {
            if (!std::strcmp(value, "cold")) o.mode = Cold;
            else if (!std::strcmp(value, "reuse")) o.mode = Reuse;
            else if (!std::strcmp(value, "shared")) o.mode = Shared;
            else fail("unknown session mode");
        } else fail("unknown option");
    }
    if (!o.model || !o.backend || !o.root) fail("--model, --backend and --root are required");
#ifdef CXF_MPI_ULFM
    if ((o.failure != NoFailure) != (o.witness != nullptr) ||
        (o.failure != NoFailure && (o.ask || o.tasks != 1 || o.repetitions != 1 || o.mode != Cold)))
        fail("ULFM checks require --ulfm-witness and a standalone failure case");
#endif
    return o;
}

Frame execute_read(const BasicFsCfg &fs, const Frame &f) {
    Frame reply = request(Read, f.id, f.slot);
    reply.value = f.value;
    reply.status = basic_read_exec(&fs, f.bytes, f.size, reply.bytes, sizeof reply.bytes, &reply.size);
    if (reply.status == CXF_OK && !agent_policy_text(fs.policy, reply.bytes, reply.size))
        reply.status = CXF_ERR_RANGE;
    if (reply.status != CXF_OK) reply.size = 0;
    return reply;
}

void tool_rank(const Options &o) {
    const AgentPolicy policy{};
    const BasicFsCfg fs{o.root, &policy};
    uint32_t last_id = 0;
    for (;;) {
        const Frame f = receive(Controller, Request);
        if (f.op == Stop) break;
        if (f.op != Read || !f.id || f.id <= last_id) fail("invalid tool operation");
        last_id = f.id;
        send(execute_read(fs, f), Controller, Reply);
    }
}

cxf_result probe_generation(AgentNative *native, Frame &reply, uint64_t start) {
    cxf_llama_session session;
    cxf_llama *engine = agent_native_engine(native, &session);
    for (size_t i = 0; i < reply.tokens.size(); ++i) {
        cxf_llama_view view{};
        cxf_result rc = cxf_llama_session_view(engine, session, &view);
        if (rc == CXF_OK) rc = cxf_llama_greedy(engine, session, view.revision, &reply.tokens[i]);
        if (rc != CXF_OK) return rc;
        if (i == 0) reply.first_ns = now_ns() - start;
        if (i + 1 == reply.tokens.size()) break;
        rc = cxf_llama_append(engine, session, view.revision, &reply.tokens[i], 1);
        if (rc == CXF_OK) rc = cxf_llama_session_view(engine, session, &view);
        uint32_t processed = 0;
        if (rc == CXF_OK) rc = cxf_llama_prefill(engine, session, view.revision, 1, true, &processed);
        if (rc != CXF_OK) return rc;
    }
    return CXF_OK;
}

struct NativeRuntime {
    cxf_llama *engine = nullptr;
    AgentLlmCfg cfg{};
    AgentPolicy policy{};
    char tools[2048];

    explicit NativeRuntime(const Options &o) {
        cxf_llama_params config = cxf_llama_default_params();
        config.model_path = o.model;
        config.backend_path = o.backend;
        config.gpu_layers = o.gpu_layers;
        config.context_tokens = Context;
        config.max_sessions = MaxTasks + 1;
        config.batch_tokens = Batch;
        config.threads = Threads;
        if (cxf_llama_open(&config, &engine) != CXF_OK) fail("could not start the local Native engine");
        cfg.policy = &policy;
        cfg.scope = AGENT_SCOPE_LOCAL;
        std::strcpy(cfg.model, "native-mpi");
        std::strcpy(cfg.system, "Use fs.read only when the user requests a file. Answer briefly. "
                                "When the user asks for a single word, answer with that word.");
        const AgentToolSpec spec{basic_capdef_read.name, basic_capdef_read.desc,
                                 basic_capdef_read.in_schema, basic_capdef_read.out_schema};
        cfg.tools = tools;
        cfg.tools_len = agent_llm_render_tools(&spec, 1, tools, sizeof tools);
        if (!cfg.tools_len || cfg.tools_len >= sizeof tools) fail("could not publish the tool");
    }
    ~NativeRuntime() { cxf_llama_close(engine); }
    NativeRuntime(const NativeRuntime &) = delete;
    NativeRuntime &operator=(const NativeRuntime &) = delete;
};

void inference_rank(const Options &o) {
    NativeRuntime runtime(o);
    cxf_llama *engine = runtime.engine;
    AgentLlmCfg &cfg = runtime.cfg;
    std::array<AgentNative *, MaxTasks> sessions{};
    std::array<uint32_t, MaxTasks> owners{};
    AgentNative *anchor = nullptr;
    Mode mode = Cold;
    bool active = false;
    for (;;) {
        const Frame f = receive(Controller, Request);
        if (f.op == Stop) break;
        Frame reply = request(f.op, f.id, f.slot);
        cxf_llama_stats before{}, after{};
        cxf_llama_get_stats(engine, &before);
        const uint64_t start = now_ns();
        if (f.op == Begin) {
            if (active || f.value > Shared) fail("unexpected cohort start");
            active = true;
            mode = static_cast<Mode>(f.value);
            if (mode == Shared) {
                reply.status = agent_native_bind(engine, Context, 64, &anchor);
                if (reply.status == CXF_OK) reply.status = agent_native_prepare(anchor, &cfg, f.bytes, f.size);
                if (reply.status != CXF_OK) fail("shared checkpoint failed");
            }
        } else if (f.op == End) {
            if (!active) fail("unexpected cohort end");
            for (auto *&session : sessions) { agent_native_close(session); session = nullptr; }
            owners.fill(0);
            agent_native_close(anchor);
            anchor = nullptr;
            active = false;
        } else if (active && (f.op == First || f.op == Follow || f.op == Live)) {
            auto *&session = sessions[f.slot];
            auto &owner = owners[f.slot];
            if (owner && owner != f.id) fail("session owner mismatch");
            if (f.op == First && owner) fail("task started twice");
            if (f.op == Follow && owner != f.id) fail("unexpected follow-up");
            owner = f.id;
            if (!session)
                reply.status = anchor ? agent_native_fork_checkpoint(anchor, &session)
                                      : agent_native_bind(engine, Context, 64, &session);
            if (reply.status == CXF_OK && f.op == Live) {
                char raw[AGENT_LLM_RAW_CAP];
                reply.status = agent_native_chat_action(session, &cfg, f.bytes, f.size, raw, sizeof raw,
                                                        reply.bytes, sizeof reply.bytes, &reply.size);
            } else if (reply.status == CXF_OK) {
                reply.status = agent_native_prepare(session, &cfg, f.bytes, f.size);
                cxf_llama_get_stats(engine, &after);
                reply.prefill = after.evaluated_tokens - before.evaluated_tokens;
                if (reply.status == CXF_OK) reply.status = probe_generation(session, reply, start);
                if (reply.status == CXF_OK && f.op == First) {
                    const std::string call = "<tool_call>\n{\"name\":\"fs.read\",\"arguments\":{\"args\":\"note-"
                        + std::to_string(f.slot) + ".txt\"}}\n</tool_call>";
                    reply.status = agent_native_actions(session, call.data(), call.size(), reply.bytes,
                                                        sizeof reply.bytes, &reply.size);
                }
            }
            cxf_llama_get_stats(engine, &after);
            reply.stored = after.stored_tokens;
            if (reply.status != CXF_OK || f.op == Follow || (f.op == First && mode == Cold)) {
                agent_native_close(session);
                session = nullptr;
            }
        } else fail("unsupported inference operation");
        cxf_llama_get_stats(engine, &after);
        if (f.op == Begin) reply.prefill = after.evaluated_tokens - before.evaluated_tokens;
        if (after.stored_tokens > reply.stored) reply.stored = after.stored_tokens;
        reply.shared = after.shared_kv_tokens - before.shared_kv_tokens;
        if (f.op == End) reply.rss = peak_rss();
        send(reply, Controller, Reply);
    }
    if (active) fail("cohort not drained");
}

bool single_action(const Frame &f, AgentAct &a) {
    return f.status == CXF_OK && agent_act_decode(f.bytes, f.size, &a) &&
           agent_act_bytes(&a) == f.size;
}

bool read_action(const AgentAct &a) {
    return a.kind == AGENT_ACT_CALL && a.cap_len == ReadName.size() &&
           std::memcmp(a.cap, ReadName.data(), a.cap_len) == 0 &&
           agent_policy_text(nullptr, a.args, a.args_len);
}

void append_receipt(std::string &log, std::string_view args, const Frame &receipt) {
    if (log.empty() || log.back() != '\n') log += '\n';
    log += "#call fs.read " + std::to_string(args.size()) + '\n';
    log += args;
    log += '\n';
    if (receipt.status == CXF_OK) {
        log += "#result fs.read " + std::to_string(receipt.size) + "B\n";
        log.append(receipt.bytes, receipt.size);
        log += '\n';
    } else log += "#fail 1 fs.read e" + std::to_string(receipt.status) + '\n';
}

int live(const char *ask) {
    std::string log(ask);
    if (log.empty() || log.size() >= sizeof(Frame::bytes) ||
        agent_llm_data_class(log.data(), log.size()) != AGENT_DATA_TASK) {
        std::fputs("agentctl-mpi: expected a bounded user prompt\n", stderr);
        return 1;
    }
    log += '\n';
    (void)infer(request(Begin));
    int code = 1;
    for (uint32_t round = 1; round <= 4; ++round) {
        Frame output = infer(request(Live, 1, 0, log));
        AgentAct a;
        if (!single_action(output, a)) break;
        if (a.kind == AGENT_ACT_DONE) {
            std::printf("%.*s\n", int(a.args_len), a.args);
            code = 0;
            break;
        }
        if (!read_action(a)) break;
        const std::string_view args(a.args, a.args_len);
        const Frame call = request(Read, round, 0, args);
        send(call, Tools, Request);
        const Frame receipt = receive(Tools, Reply);
        match(receipt, call);
        std::fprintf(stderr, "[mpi] rank 2 fs.read status=%d bytes=%u\n", receipt.status, receipt.size);
        append_receipt(log, args, receipt);
    }
    (void)infer(request(End));
    return code;
}

void workload(const Options &o) {
    const std::string prompt = fixture_prompt();
    uint32_t id = 0;
    for (uint32_t rep = 0; rep <= o.repetitions; ++rep) {
        struct Task {
            Frame receipt{};
            MPI_Request pending = MPI_REQUEST_NULL;
            std::string args;
            uint64_t first_prefill = 0, first_token_ns = 0;
            std::array<int32_t, 3> first_tokens{};
            int32_t status = CXF_OK;
        };
        std::array<Task, MaxTasks> tasks{};
        const uint32_t count = rep ? o.tasks : 1;
        const uint32_t start_id = id + 1;
        Frame begin = request(Begin, 0, 0, prompt);
        begin.value = o.mode;
        const uint64_t submitted = now_ns();
        const Frame anchor = infer(begin);
        uint64_t stored_peak = anchor.stored, shared_tokens = 0;
        for (uint32_t slot = 0; slot < count; ++slot) {
            Task &task = tasks[slot];
            Frame output = infer(request(First, ++id, slot, prompt));
            if (output.stored > stored_peak) stored_peak = output.stored;
            shared_tokens += output.shared;
            task.first_prefill = output.prefill;
            task.first_tokens = output.tokens;
            task.first_token_ns = output.first_ns;
            AgentAct a;
            task.status = output.status;
            if (task.status != CXF_OK) continue;
            if (!single_action(output, a) || !read_action(a)) { task.status = CXF_ERR_FORMAT; continue; }
            task.args.assign(a.args, a.args_len);
            mpi(MPI_Irecv(&task.receipt, sizeof(Frame), MPI_BYTE, Tools, Reply, MPI_COMM_WORLD, &task.pending));
            send(request(Read, id, slot, task.args), Tools, Request);
        }
        for (uint32_t slot = 0; slot < count; ++slot) {
            Task &task = tasks[slot];
            const uint32_t task_id = start_id + slot;
            Frame final;
            if (task.pending != MPI_REQUEST_NULL) {
                MPI_Status status;
                mpi(MPI_Wait(&task.pending, &status));
                check(task.receipt, status, Tools, Reply);
                match(task.receipt, request(Read, task_id, slot));
                task.status = task.receipt.status;
                if (task.status == CXF_OK) {
                    const std::string expected = "fixture-" + std::to_string(slot) + "\n";
                    const std::string_view bytes(task.receipt.bytes, task.receipt.size);
                    if (bytes.size() < expected.size() || bytes.substr(bytes.size() - expected.size()) != expected)
                        task.status = CXF_ERR_FORMAT;
                }
                if (task.status == CXF_OK) {
                    std::string log = prompt;
                    append_receipt(log, task.args, task.receipt);
                    final = infer(request(Follow, task_id, slot, log));
                    task.status = final.status;
                }
            }
            uint64_t latency = now_ns() - submitted;
            if (final.stored > stored_peak) stored_peak = final.stored;
            if (rep == 0 && task.status != CXF_OK) fail("warm-up task failed");
            if (rep > 0)
                std::printf("{\"kind\":\"task\",\"rep\":%u,\"slot\":%u,\"status\":%d,"
                            "\"latency_ns\":%llu,\"first_token_ns\":%llu,\"resume_token_ns\":%llu,"
                            "\"prefill_tokens\":%llu,\"first\":[%d,%d,%d],\"final\":[%d,%d,%d]}\n",
                    rep, slot, task.status, (unsigned long long)latency,
                    (unsigned long long)task.first_token_ns, (unsigned long long)final.first_ns,
                    (unsigned long long)(task.first_prefill + final.prefill),
                    task.first_tokens[0], task.first_tokens[1], task.first_tokens[2],
                    final.tokens[0], final.tokens[1], final.tokens[2]);
        }
        const Frame end = infer(request(End));
        if (rep > 0)
            std::printf("{\"kind\":\"cohort\",\"rep\":%u,\"rss_bytes\":%llu,"
                        "\"stored_tokens\":%llu,\"shared_tokens\":%llu,\"anchor_prefill\":%llu}\n",
                rep, (unsigned long long)end.rss, (unsigned long long)stored_peak,
                (unsigned long long)shared_tokens, (unsigned long long)anchor.prefill);
    }
}

#ifdef CXF_MPI_ULFM
constexpr uint32_t BeforeFailure = 1, AfterFailure = 2;

Frame recovery_request(Op op, uint32_t epoch, uint32_t slot = 0, std::string_view bytes = {}) {
    Frame f = request(op, slot + 1, slot, bytes);
    f.value = epoch;
    return f;
}

int recovery_receive(MPI_Comm comm, int peer, int tag, Frame &frame) {
    MPI_Status status;
    const int rc = MPI_Recv(&frame, sizeof frame, MPI_BYTE, peer, tag, comm, &status);
    if (rc == MPI_SUCCESS) check(frame, status, peer, tag);
    return rc;
}

int recovery_send(MPI_Comm comm, int peer, int tag, const Frame &frame) {
    return MPI_Send(&frame, sizeof frame, MPI_BYTE, peer, tag, comm);
}

int error_class(int rc) {
    int cls;
    mpi(MPI_Error_class(rc, &cls));
    return cls;
}

Frame recovery_infer(MPI_Comm comm, int rank, const Frame &f) {
    mpi(recovery_send(comm, rank, Request, f));
    Frame reply;
    mpi(recovery_receive(comm, rank, Reply, reply));
    match(reply, f);
    if (reply.value != f.value || reply.status != CXF_OK || reply.size == 0)
        fail("inference checkpoint failed");
    return reply;
}

enum class ReceiptState { Unsent, Pending, Confirmed, Unknown };

struct ReceiptEntry {
    Frame call;
    Frame receipt{};
    ReceiptState state = ReceiptState::Unsent;

    bool dispatch() {
        if (state != ReceiptState::Unsent) return false;
        state = ReceiptState::Pending;
        return true;
    }
    bool accept(const Frame &reply, uint32_t epoch) {
        if (state != ReceiptState::Pending || call.value != epoch || reply.value != epoch ||
            reply.op != Read || reply.id != call.id || reply.slot != call.slot ||
            (reply.status == CXF_OK) != (reply.size > 0))
            return false;
        receipt = reply;
        state = ReceiptState::Confirmed;
        return true;
    }
    void peer_lost() {
        if (state == ReceiptState::Pending) state = ReceiptState::Unknown;
    }
};

/* This witness belongs to the fault-injection test. The controller cannot use
 * it as a receipt. Exclusive creates also detect an unexpected second attempt. */
void witness(const Options &o, uint32_t id, const char *phase, std::string_view record) {
    const int dir = open(o.witness, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (dir < 0) fail("invalid witness directory");
    const std::string name = std::to_string(id) + "." + phase;
    const int fd = openat(dir, name.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (fd < 0) fail("duplicate or unwritable tool witness");
    if (write(fd, record.data(), record.size()) != static_cast<ssize_t>(record.size()) ||
        fsync(fd) || close(fd) || close(dir)) fail("could not save tool witness");
}

[[noreturn]] void crash_worker() {
    if (kill(getpid(), SIGKILL)) fail("failed to inject worker loss");
    _exit(125);
}

struct RecoveryNative {
    NativeRuntime runtime;
    std::array<AgentNative *, 2> sessions{};

    explicit RecoveryNative(const Options &o) : runtime(o) {}
    ~RecoveryNative() {
        for (auto *session : sessions) agent_native_close(session);
    }

    Frame run(const Frame &f) {
        if (f.op != Inspect || f.slot >= sessions.size() || f.id != f.slot + 1)
            fail("invalid recovery session operation");
        auto *&session = sessions[f.slot];
        if (!session && agent_native_bind(runtime.engine, Context, 64, &session) != CXF_OK)
            fail("could not bind recovery session");
        cxf_llama_stats before{}, after{};
        cxf_llama_get_stats(runtime.engine, &before);
        if (agent_native_prepare(session, &runtime.cfg, f.bytes, f.size) != CXF_OK)
            fail("could not replay the session history");
        cxf_llama_get_stats(runtime.engine, &after);
        cxf_llama_session handle;
        agent_native_engine(session, &handle);
        cxf_llama_view view{};
        std::array<int32_t, Context> tokens;
        if (cxf_llama_session_view(runtime.engine, handle, &view) != CXF_OK ||
            view.committed != view.evaluated || !view.evaluated || view.evaluated > tokens.size() ||
            cxf_llama_read(runtime.engine, handle, 0, tokens.data(), view.evaluated) != CXF_OK)
            fail("could not read evaluated canonical tokens");
        const std::string_view bytes(reinterpret_cast<const char *>(tokens.data()), view.evaluated * sizeof(int32_t));
        Frame reply = recovery_request(f.op, f.value, f.slot, bytes);
        reply.prefill = after.evaluated_tokens - before.evaluated_tokens;
        reply.stored = view.evaluated;
        if (probe_generation(session, reply, now_ns()) != CXF_OK) fail("recovery greedy probe failed");
        return reply;
    }
};

struct Survivors {
    MPI_Comm comm = MPI_COMM_NULL;
    std::array<int, 2> original{};
    int controller = -1;
    int inference = -1;
};

Survivors regroup(int role, int failed) {
    Survivors group;
    mpi(MPIX_Comm_shrink(MPI_COMM_WORLD, &group.comm));
    mpi(MPI_Comm_set_errhandler(group.comm, MPI_ERRORS_RETURN));
    int count;
    mpi(MPI_Comm_size(group.comm, &count));
    if (count != static_cast<int>(group.original.size())) fail("expected two survivors");
    mpi(MPI_Allgather(&role, 1, MPI_INT, group.original.data(), 1, MPI_INT, group.comm));
    const int remaining = failed == Inference ? Tools : Inference;
    for (int i = 0; i < count; ++i) {
        if (group.original[i] == Controller) group.controller = i;
        if (group.original[i] == remaining) group.inference = i;
    }
    int ready = group.controller >= 0 && group.inference >= 0;
    mpi(MPIX_Comm_agree(group.comm, &ready));
    if (!ready) fail("survivor role agreement failed");
    return group;
}

void surviving_worker(MPI_Comm comm, int controller, RecoveryNative &native) {
    for (;;) {
        Frame f;
        mpi(recovery_receive(comm, controller, Request, f));
        if (f.value != AfterFailure) fail("stale operation on the rebuilt communicator");
        if (f.op == Stop) break;
        if (f.op != Inspect) fail("rebuilt communicator accepts inference only");
        mpi(recovery_send(comm, controller, Reply, native.run(f)));
    }
}

void recovery_worker(const Options &o, int role, int failed) {
    const AgentPolicy policy{};
    const BasicFsCfg fs{o.root, &policy};
    std::unique_ptr<RecoveryNative> native;
    if (role == Inference) native = std::make_unique<RecoveryNative>(o);
    uint32_t last_read = 0;
    for (;;) {
        Frame f;
        int rc = recovery_receive(MPI_COMM_WORLD, Controller, Request, f);
        if (rc != MPI_SUCCESS) {
            if (error_class(rc) != MPIX_ERR_REVOKED) fail("unexpected pre-recovery transport error");
            break;
        }
        if (f.value != BeforeFailure) fail("invalid pre-recovery epoch");
        if (f.op == Crash && role == failed) crash_worker();
        if (f.op == Read && role == Tools) {
            if (f.id <= last_read || f.id > 2 || f.slot != f.id - 1) fail("unexpected tool operation");
            last_read = f.id;
            if (f.id == 2 && o.failure == ToolBeforeRead) crash_worker();
            witness(o, f.id, "started", "ok\n");
            const Frame receipt = execute_read(fs, f);
            witness(o, f.id, "finished", std::to_string(receipt.status) + '\n');
            if (f.id == 2 && o.failure == ToolAfterRead) crash_worker();
            mpi(recovery_send(MPI_COMM_WORLD, Controller, Reply, receipt));
        } else if (f.op == Inspect && native) {
            mpi(recovery_send(MPI_COMM_WORLD, Controller, Reply, native->run(f)));
        } else fail("unexpected operation before recovery");
    }
    Survivors group = regroup(role, failed);
    if (!native) native = std::make_unique<RecoveryNative>(o);
    surviving_worker(group.comm, group.controller, *native);
    mpi(MPI_Barrier(group.comm));
    mpi(MPI_Comm_free(&group.comm));
}

void confirm_receipt(ReceiptEntry &entry, const Frame &reply) {
    Frame stale = reply;
    stale.value = AfterFailure;
    Frame wrong_task = reply;
    wrong_task.slot ^= 1;
    Frame wrong_operation = reply;
    ++wrong_operation.id;
    const std::string suffix = "fixture-" + std::to_string(entry.call.slot) + '\n';
    const std::string_view body(reply.bytes, reply.size);
    if (entry.accept(stale, BeforeFailure) || entry.accept(wrong_task, BeforeFailure) ||
        entry.accept(wrong_operation, BeforeFailure) ||
        reply.status != CXF_OK || body.size() < suffix.size() ||
        body.substr(body.size() - suffix.size()) != suffix ||
        !entry.accept(reply, BeforeFailure) || entry.accept(reply, BeforeFailure))
        fail("receipt reconciliation failed");
}

void recovery_controller(const Options &o, int failed) {
    std::array<ReceiptEntry, 2> journal{{
        {recovery_request(Read, BeforeFailure, 0, "note-0.txt")},
        {recovery_request(Read, BeforeFailure, 1, "note-1.txt")},
    }};
    std::array<std::string, 2> histories;
    std::array<Frame, 2> reference{};
    int failure = MPI_SUCCESS;
    for (auto &entry : journal) {
        if (!entry.dispatch()) fail("tool dispatch was not admitted");
        failure = recovery_send(MPI_COMM_WORLD, Tools, Request, entry.call);
        Frame reply;
        if (failure == MPI_SUCCESS) failure = recovery_receive(MPI_COMM_WORLD, Tools, Reply, reply);
        if (failure != MPI_SUCCESS) break;
        confirm_receipt(entry, reply);
        const uint32_t slot = entry.call.slot;
        histories[slot] = "Report the observed file content from the scoped tool receipt.\n";
        append_receipt(histories[slot], std::string_view(entry.call.bytes, entry.call.size), entry.receipt);
        reference[slot] = recovery_infer(MPI_COMM_WORLD, Inference,
                                         recovery_request(Inspect, BeforeFailure, slot, histories[slot]));
    }
    const bool lost_receipt = o.failure == ToolBeforeRead || o.failure == ToolAfterRead;
    if (!lost_receipt) {
        if (failure != MPI_SUCCESS) fail("unexpected failure before the receipt was confirmed");
        failure = recovery_send(MPI_COMM_WORLD, failed, Request, recovery_request(Crash, BeforeFailure));
        Frame missing;
        if (failure == MPI_SUCCESS) failure = recovery_receive(MPI_COMM_WORLD, failed, Reply, missing);
    }
    if (failure == MPI_SUCCESS || error_class(failure) != MPIX_ERR_PROC_FAILED)
        fail("fault injection did not produce MPIX_ERR_PROC_FAILED");
    mpi(MPIX_Comm_revoke(MPI_COMM_WORLD));
    Survivors group = regroup(Controller, failed);
    std::array<uint64_t, 2> replay{}, canonical{};
    unsigned unknown = 0, resumed = 0;
    for (auto &entry : journal) {
        entry.peer_lost();
        const uint32_t slot = entry.call.slot;
        // Read-only and mutating tools follow the same unknown-result rule.
        if (entry.dispatch()) fail("an existing tool operation was admitted for replay");
        if (entry.state == ReceiptState::Unknown) {
            Frame late = recovery_request(Read, BeforeFailure, slot, "unconfirmed");
            if (entry.accept(late, AfterFailure) || entry.accept(late, BeforeFailure))
                fail("an unknown operation accepted a late receipt");
            ++unknown;
            continue;
        }
        if (entry.state != ReceiptState::Confirmed || entry.accept(entry.receipt, AfterFailure))
            fail("confirmed receipt did not remain stable");
        const Frame expected = reference[slot];
        const Frame response = recovery_infer(group.comm, group.inference,
                                               recovery_request(Inspect, AfterFailure, slot, histories[slot]));
        if (response.size != expected.size || response.stored != expected.stored ||
            std::memcmp(response.bytes, expected.bytes, response.size) || response.tokens != expected.tokens)
            fail("history reconstruction differs from the pre-failure reference");
        if (failed == Inference ? response.prefill != response.stored : response.prefill >= response.stored)
            fail("unexpected cold or resident KV state on the survivor");
        replay[slot] = response.prefill;
        canonical[slot] = response.stored;
        ++resumed;
    }
    if (unknown != unsigned(lost_receipt) || resumed + unknown != journal.size())
        fail("unexpected receipt states after recovery");
    if (resumed == 2 && reference[0].size == reference[1].size &&
        std::memcmp(reference[0].bytes, reference[1].bytes, reference[0].size) == 0)
        fail("expected two different session histories");
    mpi(recovery_send(group.comm, group.inference, Request, recovery_request(Stop, AfterFailure)));
    mpi(MPI_Barrier(group.comm));
    mpi(MPI_Comm_free(&group.comm));
    std::printf("{\"failed_rank\":%d,\"survivors\":[%d,%d],\"new_inference_rank\":%d,"
                "\"epoch\":%u,\"confirmed\":%u,\"unknown\":%u,\"resumed\":%u,"
                "\"canonical_tokens\":[%llu,%llu],\"replayed_prefill_tokens\":[%llu,%llu]}\n",
                failed, group.original[0], group.original[1], group.inference, AfterFailure,
                resumed, unknown, resumed, (unsigned long long)canonical[0], (unsigned long long)canonical[1],
                (unsigned long long)replay[0], (unsigned long long)replay[1]);
}

void ulfm_check(const Options &o, int role) {
    const char *enabled = std::getenv("OMPI_MCA_mpi_ft_enable");
    const char *pml = std::getenv("OMPI_MCA_pml");
    if (!enabled || std::strcmp(enabled, "1") || !pml || std::strcmp(pml, "ob1"))
        fail("ULFM checks require mpirun --with-ft ulfm --mca pml ob1");
    const int failed = o.failure == InferenceLost ? Inference : Tools;
    mpi(MPI_Comm_set_errhandler(MPI_COMM_WORLD, MPI_ERRORS_RETURN));
    if (role == Controller) recovery_controller(o, failed);
    else recovery_worker(o, role, failed);
}
#endif
} // namespace

int main(int argc, char **argv) {
    if (MPI_Init(&argc, &argv) != MPI_SUCCESS) return 2;
    int rank = -1, world = 0, local_count = 0;
    mpi(MPI_Comm_rank(MPI_COMM_WORLD, &rank));
    mpi(MPI_Comm_size(MPI_COMM_WORLD, &world));
    MPI_Comm local;
    mpi(MPI_Comm_split_type(MPI_COMM_WORLD, MPI_COMM_TYPE_SHARED, rank, MPI_INFO_NULL, &local));
    mpi(MPI_Comm_size(local, &local_count));
    mpi(MPI_Comm_free(&local));
    if (world != 3 || local_count != 3) fail("exactly three ranks on one host are required");
    const Options o = options(argc, argv);
    int result = 0;
    try {
#ifdef CXF_MPI_ULFM
        if (o.failure != NoFailure) ulfm_check(o, rank);
        else
#endif
        if (rank == Inference) inference_rank(o);
        else if (rank == Tools) tool_rank(o);
        else {
            if (o.ask) result = live(o.ask);
            else workload(o);
            send(request(Stop), Inference, Request);
            send(request(Stop), Tools, Request);
        }
    } catch (...) { fail("unexpected local rank failure"); }
    mpi(MPI_Finalize());
    return result;
}
