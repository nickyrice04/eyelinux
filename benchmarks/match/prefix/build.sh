#!/usr/bin/env bash
# Use an existing shared build of llama.cpp. No network, installation or sudo.
set -euo pipefail
umask 077
cd "$(dirname "$0")"/../../..
out="${1:-build/match/prefix/llama-prefix}"
libraries=(-lllama-common -lllama -lggml -lggml-base)
case "$(uname -s)" in
    Darwin)
        llama="${LLAMA_ROOT:-/opt/homebrew/opt/llama.cpp}"
        ggml="${GGML_ROOT:-/opt/homebrew/opt/ggml}"
        ;;
    Linux)
        llama="${LLAMA_ROOT:-/usr}"
        ggml="${GGML_ROOT:-$llama}"
        libraries+=(-lcrypto)
        ;;
    *) echo "Requires Metal on macOS or Vulkan on Linux" >&2; exit 2 ;;
esac
lib="${LLAMA_LIB:-$llama/lib}"
gglib="${GGML_LIB:-$ggml/lib}"
headers="${GGML_INCLUDE:-$ggml/include}"
mkdir -p -- "$(dirname "$out")"
python3 -I -B - "$llama/include/llama.h" <<'PY'
import hashlib, sys
from pathlib import Path
if hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() != "db39eaf53de25f88d0803f5a1eb77206ee86d4e3c968dd54a83690cb021b8cda":
    sys.exit("Expected the b10280 llama.h header. Check LLAMA_ROOT.")
PY
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Wpedantic -fno-fast-math \
    -isystem "$llama/include" -isystem "$headers" \
    benchmarks/match/prefix/prefix.cpp -o "$out" \
    -L"$lib" -L"$gglib" "-Wl,-rpath,$lib" "-Wl,-rpath,$gglib" \
    "${libraries[@]}"
