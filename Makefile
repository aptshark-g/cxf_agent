CC      ?= cc
CXX     ?= c++
CFLAGS  ?= -std=c11 -O2 -Wall -Wextra -Wpedantic -MMD -MP -Iinclude
LDFLAGS ?=
LDLIBS  ?= -lm

SRC := src/base.c src/alloc.c src/arena.c src/table.c src/ring.c \
       src/service.c src/world.c src/type.c src/soa.c src/str.c src/sb.c \
       src/bitmap.c src/buf.c src/blob.c src/namemap.c src/algo.c src/csr.c \
       src/pqueue.c src/vec.c src/cost.c src/roofline.c src/cost_residual.c src/cost_kalman.c \
       src/runtime.c src/catalog.c src/process.c
OBJ := $(SRC:.c=.o)

# 生成物进版本库，make 不自动跑生成器 —— 生成器需要 clang 与 python，
# 构建本身不应该依赖它们。改了结构体或服务要自己跑 make gen。
GENSRC := tests/soa_types.gen.c tests/services.gen.c \
          tests/agent_types.gen.c tests/agent_caps.gen.c tests/agent_fs.gen.c
GENOBJ := $(GENSRC:.c=.o)

# 两类产物必须分开链接。服务表里的条目是 extern 引用 CXF_SERVICE 定义的符号，
# 把它们链进不需要服务的测试，会因缺符号直接链接失败 —— 而不是延迟到运行期。
TYPE_GENOBJ := tests/soa_types.gen.o
SVC_OBJ     := tests/services.o tests/services.gen.o

# agent 第一刀：类型 + 能力服务 + 模块实现
AGENT_OBJ := tests/agent_types.gen.o tests/agent_caps.o tests/agent_caps.gen.o \
             tests/agent_fs.o tests/agent_fs.gen.o \
             tests/agent_net.o \
             tests/agent.o

# 协议层：传输 + 协议（test_llm 与 test_agent 共用；test_agent 里有一节把
# 它接进能力层跑完整 tick）
LLM_OBJ := tests/agent_http.o tests/agent_llm.o tests/agent_tool_names.o tests/agent_json.o tests/agent_yyjson.o tests/agent_policy.o tests/agent_sandbox.o

all: build/test_ds build/test_world build/test_soa build/test_registry \
     build/test_service build/test_agent build/test_stress build/test_llm build/bench_ds

build/test_cost: src/cost.o tests/test_cost.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/cost.o tests/test_cost.c $(LDFLAGS) $(LDLIBS)

build/test_cost_residual: src/cost_residual.o tests/test_cost_residual.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/cost_residual.o tests/test_cost_residual.c $(LDFLAGS) $(LDLIBS)

build/test_cost_kalman: src/cost_kalman.o tests/test_cost_kalman.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/cost_kalman.o tests/test_cost_kalman.c $(LDFLAGS) $(LDLIBS)

build/test_roofline: src/cost.o src/roofline.o tests/test_roofline.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/cost.o src/roofline.o tests/test_roofline.c $(LDFLAGS) $(LDLIBS)

build/test_stress: $(OBJ) tests/test_stress.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) tests/test_stress.c $(LDFLAGS) $(LDLIBS)

build/test_runtime: src/runtime.o tests/test_runtime.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/runtime.o tests/test_runtime.c $(LDFLAGS) $(LDLIBS)

build/test_catalog: src/catalog.o tests/test_catalog.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/catalog.o tests/test_catalog.c $(LDFLAGS) $(LDLIBS)

build/test_process: src/process.o tests/test_process.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ src/process.o tests/test_process.c $(LDFLAGS) $(LDLIBS)

build/test_agent: $(OBJ) $(AGENT_OBJ) $(LLM_OBJ) tests/test_agent.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(AGENT_OBJ) $(LLM_OBJ) tests/test_agent.c $(LDFLAGS) $(LDLIBS)

# 协议层：传输 + 协议，与内核无关（只用到 base 的结果码）
build/test_llm: $(OBJ) $(LLM_OBJ) tests/test_llm.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(LLM_OBJ) tests/test_llm.c $(LDFLAGS) $(LDLIBS)

build/test_tool_names: $(OBJ) $(LLM_OBJ) tests/test_tool_names.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(LLM_OBJ) tests/test_tool_names.c $(LDFLAGS) $(LDLIBS)

build/test_json_default: tests/agent_json.c tests/agent_json.h tests/agent_yyjson.o tests/test_json_default.c
	@mkdir -p build
	$(CC) $(CFLAGS) -DCXF_JSON_TEST -o $@ tests/agent_json.c tests/agent_yyjson.o tests/test_json_default.c $(LDFLAGS) $(LDLIBS)

build/test_service: $(OBJ) $(SVC_OBJ) tests/test_service.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(SVC_OBJ) tests/test_service.c $(LDFLAGS) $(LDLIBS)

build/test_registry: $(OBJ) $(TYPE_GENOBJ) tests/test_registry.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(TYPE_GENOBJ) tests/test_registry.c $(LDFLAGS) $(LDLIBS)

build/test_soa: $(OBJ) $(TYPE_GENOBJ) tests/test_soa.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(TYPE_GENOBJ) tests/test_soa.c $(LDFLAGS) $(LDLIBS)

build/test_ds: $(OBJ) tests/test_ds.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) tests/test_ds.c $(LDFLAGS) $(LDLIBS)

build/test_world: $(OBJ) tests/test_world.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) tests/test_world.c $(LDFLAGS) $(LDLIBS)

build/bench_ds: $(OBJ) tests/bench_ds.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) tests/bench_ds.c $(LDFLAGS) $(LDLIBS)

# 上下文预算对比台（docs/agent.md §4.15）：产出的是一张曲线，不是"过/不过"，
# 所以与 bench_ds 同类，不进 make test。只依赖 libc，不链内核。
build/bench_budget: tests/bench_budget.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/bench_budget.c $(LDFLAGS) $(LDLIBS)

# 第一个**可执行**的 agent 回路（docs/agent.md §4.16.3）。
#
# 真模型运行不进 make test：非确定、要花钱、要网络。REPL 回归使用本地假端点，
# 覆盖真实 HTTP 与进程交互，不需要 key；它与 test_agent 的剧本档互补。
tests/agent_sandbox.o: tests/agent_ownership.h

build/agentctl: $(OBJ) $(AGENT_OBJ) $(LLM_OBJ) tests/agent_basic.o tests/agent_segment.o tests/agentctl.c tests/agentctl_config.c tests/agentctl_config.h tests/agent_window_history.h tests/agent_ownership.h
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $(OBJ) $(AGENT_OBJ) $(LLM_OBJ) tests/agent_basic.o tests/agent_segment.o tests/agentctl.c tests/agentctl_config.c $(LDFLAGS) $(LDLIBS)

build/test_segment: tests/agent_segment.o tests/test_segment.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/agent_segment.o tests/test_segment.c $(LDFLAGS) $(LDLIBS)

build/bench_segment: tests/agent_segment.o tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/bench_segment.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/agent_segment.o tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/bench_segment.c $(LDFLAGS) $(LDLIBS)

build/bench_test_sandbox: tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/bench_test_sandbox.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/bench_test_sandbox.c $(LDFLAGS) $(LDLIBS)

build/cxf-worker-read: tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/agent_worker_read.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS) $(LDLIBS)

build/test_agent_sandbox: tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/test_agent_sandbox.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/test_agent_sandbox.c $(LDFLAGS) $(LDLIBS)

build/sandbox_probe: tests/sandbox_probe.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/sandbox_probe.c $(LDFLAGS) $(LDLIBS)

build/linux_sandbox_probe: tests/linux_sandbox_probe.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/linux_sandbox_probe.c $(LDFLAGS) $(LDLIBS)

build/test_agent_policy: tests/agent_basic.o tests/agent_fs.o tests/agent_policy.o tests/agent_sandbox.o tests/test_agent_policy.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/agent_basic.o tests/agent_fs.o tests/agent_policy.o tests/agent_sandbox.o tests/test_agent_policy.c $(LDFLAGS) $(LDLIBS)

build/test_agent_basic: tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/test_agent_basic.c
	@mkdir -p build
	$(CC) $(CFLAGS) -o $@ tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/test_agent_basic.c $(LDFLAGS) $(LDLIBS)

%.o: %.c
	$(CC) $(CFLAGS) -c -o $@ $<

# 头文件改动必须触发重编，否则改了结构体布局而 .o 没跟上会静默错位。
-include $(OBJ:.o=.d) $(AGENT_OBJ:.o=.d) $(LLM_OBJ:.o=.d) tests/agent_basic.d tests/agent_segment.d

build/test_self_speculate: tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/agent_speculate.cpp tests/agent_speculate.h tests/test_self_speculate.cpp
	@mkdir -p build
	$(CXX) -std=c++17 -O2 -Wall -Wextra -Wpedantic -Iinclude -Itests -o $@ tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o tests/agent_speculate.cpp tests/test_self_speculate.cpp $(LDFLAGS) -pthread $(LDLIBS)

build/test_versioned_edit: tests/agent_basic.c tests/agent_basic.h tests/agent_policy.o tests/agent_sandbox.o tests/test_versioned_edit.c
	@mkdir -p build
	$(CC) $(CFLAGS) -DCXF_EDIT_TEST -o $@ tests/agent_basic.c tests/agent_policy.o tests/agent_sandbox.o tests/test_versioned_edit.c $(LDFLAGS) $(LDLIBS)

test: build/cxf-worker-read build/test_runtime build/test_catalog build/test_process build/test_json_default build/test_tool_names build/test_segment build/test_versioned_edit build/test_self_speculate build/test_ds build/test_world build/test_soa build/test_registry \
      build/test_service build/test_agent build/test_stress build/test_llm build/agentctl build/test_agent_basic build/test_agent_policy build/test_agent_sandbox build/sandbox_probe build/test_cost build/test_roofline build/test_cost_residual build/test_cost_kalman
	./build/test_runtime
	./build/test_catalog
	./build/test_process
	./build/test_roofline
	./build/test_segment
	./build/test_cost_residual
	./build/test_cost_kalman
	./build/test_cost
	./build/test_ds
	./build/test_world
	./build/test_soa
	./build/test_registry
	./build/test_service
	./build/test_agent
	./build/test_stress
	./build/test_llm
	./build/test_tool_names
	./build/test_json_default
	./build/test_agent_basic
	./build/test_agent_policy
	./build/test_agent_sandbox
	./build/test_self_speculate
	./build/test_versioned_edit
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_self_speculate_report.py
	python3 tests/test_agentctl_repl.py
	python3 -B tests/test_launch_tui.py
	python3 -B tests/test_file_ownership.py
	python3 -B tests/test_file_manifest.py
	python3 -B tests/test_operation_receipt.py
	python3 -B tests/test_node_window.py
	python3 -B tests/test_windows_summary.py
	python3 -B tests/test_resident_checkpoint.py
	python3 -B tests/test_lan_review.py
	python3 -B tests/test_bonsai_live_review.py
	python3 -B tests/test_review_content.py
	python3 -B tests/test_window_tool_history.py
	python3 -B tests/test_bonsai_host_kv.py
	python3 -B tests/test_bonsai_host_states.py
	python3 -B tests/test_bonsai_switch.py
	python3 -B tests/test_shared_evidence.py
	python3 -B tests/test_affinity_loop.py
	python3 -B tests/test_affinity_discussion.py
	python3 -B tests/test_affinity_reveal.py
	python3 -B tests/test_hybrid_affinity.py
	python3 -B tests/test_bonsai_agent_tasks.py
	python3 tests/test_agent_foundation.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_versioned_edit_cli.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_cloud_observe.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_action_granularity.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_segment_cli.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_segment_metrics.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_tool_names_cli.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_public_tool_dispatch.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_json_default_cli.py
	python3 tests/test_agent_data_policy.py
	python3 tests/test_agent_sandbox.py
	python3 tests/test_cpp_batch.py

.PHONY: test-operation-receipts test-node-window
test-node-window: build/agentctl build/cxf-worker-read
	python3 -B tests/test_node_window.py
	python3 -B tests/test_windows_summary.py
	python3 -B tests/test_resident_checkpoint.py
	python3 -B tests/test_lan_review.py
	python3 -B tests/test_bonsai_live_review.py

test-operation-receipts:
	python3 -B tests/test_operation_receipt.py

test-docs: build/agentctl
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_tool_docs.py
	PYTHONDONTWRITEBYTECODE=1 python3 tools/check_tool_manual.py --live
	PYTHONDONTWRITEBYTECODE=1 python3 tools/check_docs_maintenance.py

test-linux-sandbox: build/agentctl build/linux_sandbox_probe
	@test -n "$(CXF_TEST_CGROUP)" || { echo "Set CXF_TEST_CGROUP to the dedicated cgroup v2 test delegation."; exit 2; }
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_linux_sandbox.py --cgroup "$(CXF_TEST_CGROUP)"

test-linux-worker: build/agentctl build/cxf-worker-read
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_linux_worker.py $(if $(CXF_WORKER_TEST_IMAGE),--docker-image "$(CXF_WORKER_TEST_IMAGE)")
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_linux_worker_reconnect.py $(if $(CXF_WORKER_TEST_IMAGE),--docker-image "$(CXF_WORKER_TEST_IMAGE)")

build/tool-receipt-capture: tests/tool_receipt_capture.c tests/agent_basic.o tests/agent_policy.o tests/agent_sandbox.o
	@mkdir -p build
	$(CC) $(CFLAGS) -Itests -o $@ $^ $(LDFLAGS) $(LDLIBS)

test-impact-review: build/tool-receipt-capture
	python3 -B tests/test_impact_review.py
	python3 -B tests/test_impact_long.py
	python3 -B tests/test_impact_windows.py
	python3 -B tests/test_impact_pairs.py
	python3 -B tests/test_impact_bands.py
	python3 -B tests/test_impact_tail.py
	python3 -B tests/test_metal_tail.py

.PHONY: test-impact-review

test-inference-gateway: build/agentctl
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_inference_gateway.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_gateway_sse.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_gateway_lengths.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_gateway_tail.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_gateway_resident.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_gateway_concurrent.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_gateway_shared.py

test-draft-prefill:
	PYTHONDONTWRITEBYTECODE=1 python3 tests/test_draft_prefill.py

test-repl: build/agentctl
	python3 tests/test_agentctl_repl.py
	python3 -B tests/test_launch_tui.py
	python3 -B tests/test_window_tool_history.py

# Optional, real libllama/model acceptance. Default tests need neither dependency.
# Additional paths/options: python3 tools/test_llama_context.py --help
test-llama:
	python3 tools/test_llama_context.py

# Optional native chat/tool provider. Pass explicit SDK/runtime/model paths via
# the Python entry point when they differ from this machine's local install.
test-native-chat:
	python3 tools/build_agent_native.py --test

# Optional owner-thread KV restore acceptance; add --bench-kv-worker via Python
# for measurements separate from sanitizers and default regression.
test-kv-worker:
	python3 tools/build_agent_native.py --test-kv-worker

test-stream:
	python3 tools/build_agent_native.py --test-stream

# Optional C draft worker. Runtime and SDK must be from the same pinned release.
LLAMA_SDK ?= build/llama.cpp-b10938
LLAMA_RUNTIME ?= local-model/runtime/llama-b10938
LLAMA_MODEL ?= local-model/models/Qwen3-0.6B-Q8_0.gguf
DRAFTCTL_OUT ?= build/draftctl
draftctl:
	@test "$$(git -C "$(LLAMA_SDK)" rev-parse HEAD)" = f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93
	@case "$$("$(LLAMA_RUNTIME)/llama-server" --version 2>&1)" in \
	  *f1e44dcc1*) ;; *) echo "draftctl requires the matching llama.cpp b10938 runtime" >&2; exit 1 ;; esac
	@mkdir -p "$(dir $(DRAFTCTL_OUT))"
	$(CC) $(filter-out -MMD -MP,$(CFLAGS)) -Isrc \
	  -isystem "$(LLAMA_SDK)/include" -isystem "$(LLAMA_SDK)/ggml/include" \
	  -isystem "$(LLAMA_SDK)/vendor/hash" -isystem "$(LLAMA_SDK)/vendor/hash/sha256" \
	  $(SRC) src/llama.c tools/draftctl.c tools/draft_review_sse.c tools/draft_token_profile.c tests/agent_yyjson.c \
	  "$(LLAMA_SDK)/vendor/hash/sha256/sha256.c" \
	  -L"$(LLAMA_RUNTIME)" -Wl,-rpath,"$(abspath $(LLAMA_RUNTIME))" \
	  -lllama -lggml -lggml-base -pthread $(LDFLAGS) $(LDLIBS) -o "$(DRAFTCTL_OUT)"

# Diagnostic build only. Ordinary draftctl does not link the Metal observer.
draftctl-metal-tail:
	@mkdir -p build
	$(CXX) -std=c++17 -O2 -DCXF_METAL_TAIL -c tests/agent_metal_probe.mm -o build/agent-metal-tail.o
	$(MAKE) draftctl DRAFTCTL_OUT=build/draftctl-metal-tail \
	    CFLAGS="$(CFLAGS) -DCXF_REVIEW_LOCK_TRACE -DCXF_METAL_TAIL" \
	    LDFLAGS="$(LDFLAGS) build/agent-metal-tail.o -lc++ -framework Metal -framework Foundation"

.PHONY: draftctl-metal-tail

test-native-draft: draftctl
	python3 -B tests/test_native_draft.py --draftctl "$(DRAFTCTL_OUT)" \
	  --backend "$(LLAMA_RUNTIME)" --model "$(LLAMA_MODEL)"

bench: build/bench_ds
	./build/bench_ds

budget: build/bench_budget
	./build/bench_budget

# 真跑一次（需要 CXF_LLM_URL / CXF_LLM_MODEL / CXF_LLM_KEY）。用法：
#   make live ROOT=$PWD Q="在仓库里找 pqueue 的 decrease-key 在哪实现"
# 不给 Q 就从 stdin 读一行。
live: build/agentctl
	@if [ -z "$(ROOT)" ]; then echo "用法: make live ROOT=目录 Q=问题"; exit 2; fi
	@if [ -n "$(Q)" ]; then printf '%s\n' "$(Q)" | ./build/agentctl --root "$(ROOT)" $(ARGS); \
	else ./build/agentctl --root "$(ROOT)" $(ARGS); fi

gen:
	python3 tools/gen_registry.py -I include tests/soa_types.h
	python3 tools/gen_registry.py tests/services.c
	python3 tools/gen_registry.py -I include tests/agent_types.h
	python3 tools/gen_registry.py tests/agent_caps.c
	python3 tools/gen_registry.py tests/agent_fs.c

# 延迟 / 吞吐曲线（docs/agent.md §4.17）：K 档并发 × R 轮闭环保压。
# 与 budget 同族 —— 产出曲线，不产出过/不过，所以不进 make test。
#   make probe K=1,2,4,8 R=2
probe:
	@if [ -z "$$CXF_LLM_URL" ] || [ -z "$$CXF_LLM_MODEL" ]; then \
		echo "用法: CXF_LLM_URL=… CXF_LLM_MODEL=… [CXF_LLM_KEY=…] make probe K=1,2,4,8 R=2"; exit 2; fi
	python3 tools/probe_latency.py $(if $(K),K=$(K)) $(if $(R),R=$(R)) $(if $(Q),Q=$(Q))

clean:
	rm -rf build $(OBJ) $(GENOBJ) tests/services.o tests/agent.o tests/agent_caps.o \
	       tests/agent_fs.o tests/agent_net.o $(LLM_OBJ) tests/agent_basic.o

.PHONY: all test test-repl test-llama test-native-chat test-kv-worker test-stream test-linux-sandbox test-linux-worker test-inference-gateway test-draft-prefill draftctl test-native-draft bench budget live gen probe clean

.PHONY: test-kv-handoff
test-kv-handoff:
	python3 tests/test_kv_handoff.py
