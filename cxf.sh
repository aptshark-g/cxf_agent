#!/bin/sh
# 一键构建并进入 cxf 会话。所有默认值都可用同名环境变量覆盖。
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if [ "${1:-}" = receipt ]; then
    shift
    exec python3 -B "$ROOT/tools/operation_receipt.py" "$@"
fi
if [ "${1:-}" = gc ]; then
    shift
    if [ "${1:-}" = manifest ]; then
        shift
        exec python3 -B "$ROOT/tools/file_manifest.py" "$@"
    fi
    exec python3 -B "$ROOT/tools/file_gc.py" "$@"
fi
if [ "${1:-}" = launch ] || { [ "$#" = 0 ] && [ -t 0 ]; }; then
    if [ "${1:-}" = launch ]; then shift; fi
    exec python3 "$ROOT/tools/launch_tui.py" "$@"
fi
if [ "${1:-}" = http ]; then shift; fi

if [ "${1:-}" = gateway ]; then
    shift
    exec python3 "$ROOT/tools/run_inference_gateway.py" "$@"
fi

if [ "${1:-}" = native ]; then
    shift
    : "${CXF_ROOT:=$ROOT}"
    : "${CXF_LLAMA_SDK:=$ROOT/build/llama.cpp-b10938}"
    : "${CXF_LLAMA_RUNTIME:=$ROOT/local-model/runtime/llama-b10938}"
    : "${CXF_LLAMA_MODEL:=$ROOT/local-model/models/Qwen3-0.6B-Q8_0.gguf}"
    if [ -z "${CXF_MODEL_DIRS+x}" ]; then
        CXF_MODEL_DIRS=$(dirname -- "$CXF_LLAMA_MODEL")
    fi
    export CXF_MODEL_DIRS CXF_LLAMA_RUNTIME
    exec python3 "$ROOT/tools/native_launcher.py" "$CXF_LLAMA_SDK" "$CXF_LLAMA_RUNTIME" "$CXF_LLAMA_MODEL" "$CXF_ROOT" "$@"
fi

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    cat <<'EOF'
用法：./cxf.sh [agentctl 部署参数]
      ./cxf.sh gc --dry-run [--root DIR | --registered] [--json]
      ./cxf.sh gc manifest {capture,list,import,show,trace,check,apply} --help
      ./cxf.sh receipt {serve,write,trace} --help
      ./cxf.sh native [agentctl 原生部署参数]
      ./cxf.sh gateway --demo
      ./cxf.sh gateway --key-file /path/to/provider.secret

交互启动或 ./cxf.sh launch 进入后端窗口选择器；./cxf.sh http 进入原 HTTP REPL。
管道输入和显式部署参数继续使用原 HTTP REPL。
native 进入 llama.cpp 进程内 REPL，不启动 HTTP 服务。

native 环境变量：
  CXF_LLAMA_SDK       默认 build/llama.cpp-b10938
  CXF_LLAMA_RUNTIME   默认 local-model/runtime/llama-b10938
  CXF_LLAMA_MODEL     默认 local-model/models/Qwen3-0.6B-Q8_0.gguf
  CXF_LLAMA_LOAD_MODE 本地权重加载方式 auto（默认）、mmap 或 none
  CXF_ROOT            默认 cxf.sh 所在目录

通用环境变量：
  CXF_LLM_URL    默认 http://127.0.0.1:8000/v1/chat/completions
  CXF_LLM_MODEL  默认 local-model
  CXF_LLM_KEY    可选，由本地端点决定是否需要
  test.run 默认 macOS 文件隔离与禁网；无后端时拒绝执行。
  --test-cgroup DIR                   Linux 隔离所需的 cgroup v2 委派父目录
  --test-read DIR / --test-write DIR   扩展 macOS 隔离命令目录权限
  --test-net deny|allow                macOS 隔离模式的独立网络授权
  --test-toolchain BIN_DIR --test-sdk SDK_DIR  绑定 macOS 工具链与 SDK
  --test-isolation off                 显式取消 OS 隔离
  CXF_ROOT       默认 cxf.sh 所在目录；agent 可读取的根目录
  CXF_MODEL_SCOPE local 或 cloud；HTTP 默认未知，云外发默认拒绝
  CXF_CLOUD_EGRESS deny / task / workspace；启动者显式授权
  CXF_NET_SCOPE  http.post 独立声明 local 或 cloud
  CXF_CONFIG     默认 cxf.sh 所在目录的 agentctl.json

JSON 中的字段优先于环境变量，并在每次任务前自动重载。

示例：
  ./cxf.sh
  ./cxf.sh --model-scope local --config /path/to/agentctl.json
  CXF_LLM_MODEL=qwen3 ./cxf.sh --model-scope local
  ./cxf.sh --write /path/to/workspace --trace /tmp/cxf.trace
  ./cxf.sh --model-scope local --root /path/to/workspace --write /path/to/workspace --test-write /path/to/workspace --test-command 'DEVELOPER_DIR=/Library/Developer/CommandLineTools make test' --rounds 16
EOF
    exit 0
fi

: "${CXF_LLM_URL:=http://127.0.0.1:8000/v1/chat/completions}"
: "${CXF_LLM_MODEL:=local-model}"
: "${CXF_ROOT:=$ROOT}"
: "${CXF_CONFIG:=$ROOT/agentctl.json}"
export CXF_LLM_URL CXF_LLM_MODEL

printf 'cxf: config   %s\n' "$CXF_CONFIG"
printf 'cxf: root     %s\n' "$CXF_ROOT"
make -C "$ROOT" build/agentctl
exec python3 -B "$ROOT/tools/file_ownership.py" "$ROOT/build/agentctl" --repl --root "$CXF_ROOT" --config "$CXF_CONFIG" "$@"
