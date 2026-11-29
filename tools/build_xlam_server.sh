#!/bin/sh
# Build the E88 server from the pinned dependency without modifying the user's SDK.
set -eu
sdk=${1:?usage: build_xlam_server.sh PATH_TO_LLAMA_CPP BUILD_DIR}
out=${2:?missing build directory}
rev=f1e44dcc11d8802d107bd7331a3d3fd3e6f57b93
mkdir -p "$out"
out=$(cd "$out" && pwd)
if [ ! -e "$out/src" ]; then
    stage=$(mktemp -d "$out/.source.XXXXXX")
    trap 'rm -rf "$stage"' EXIT
    git -C "$sdk" archive -o "$stage/upstream.tar" "$rev"
    mkdir "$stage/src"
    tar -xf "$stage/upstream.tar" -C "$stage/src"
    python3 - "$stage/src/common/chat-auto-parser-generator.cpp" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
old = 'std::string tool_start = "{";'
new = 'std::string tool_start = format.tools_array_wrapped ? "[" : "{";'
s = p.read_text()
assert s.count(old) == 1
p.write_text(s.replace(old, new))
PY
    mv "$stage/src" "$out/src"
fi
cmake -S "$out/src" -B "$out/cmake" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_APP=OFF \
    -DLLAMA_BUILD_UI=OFF -DLLAMA_OPENSSL=OFF -DGGML_NATIVE=OFF -DGGML_METAL=ON
cmake --build "$out/cmake" --target llama-server -j 6
