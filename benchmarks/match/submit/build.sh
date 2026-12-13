#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
umask 077
if [[ $# != 2 || -z "$2" ]]; then
    echo "usage: bash build.sh metal|vulkan|test OUTPUT_DIRECTORY" >&2
    exit 2
fi
src="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$2"
out="$(cd "$2" && pwd)"
export TMPDIR="$out/tmp"
export CLANG_MODULE_CACHE_PATH="$out/modules"
mkdir -p "$TMPDIR"
flags=(-std=c11 -O3 -Wall -Wextra -Werror -I"$out")
python3 -I -B - "$src" "$out" <<'PY'
import hashlib
from pathlib import Path
import sys

src, out = map(Path, sys.argv[1:])
digest = hashlib.sha256()
for name in ('step.inc', 'harness.h', 'chain.metal', 'chain.comp'):
    digest.update(name.encode() + b'\0' + (src/name).read_bytes())
(out/'fixture.h').write_text('#define FIXTURE_SHA256 "' + digest.hexdigest() + '"\n')
PY
case "$1" in
    metal)
        python3 -I -B - "$src" "$out" <<'PY'
import json
from pathlib import Path
import sys

src, out = map(Path, sys.argv[1:])
code = (src/'chain.metal').read_text().replace('#include "step.inc"', (src/'step.inc').read_text())
(out/'source.h').write_text('#define SHADER_SOURCE @' + json.dumps(code) + '\n')
PY
        "${CC:-clang}" "${flags[@]}" -fobjc-arc -framework Foundation -framework Metal \
            "$src/metal.m" -o "$out/submit"
        ;;
    vulkan)
        if command -v glslangValidator >/dev/null && command -v spirv-val >/dev/null; then
            glslangValidator --target-env vulkan1.1 -V "$src/chain.comp" -o "$out/chain.spv"
            spirv-val --target-env vulkan1.1 "$out/chain.spv"
        else
            python3 -I -B "$src/offline.py" "$out"
        fi
        python3 -I -B - "$out" <<'PY'
from pathlib import Path
import struct
import sys

out = Path(sys.argv[1])
words = struct.iter_unpack("<I", (out/'chain.spv').read_bytes())
(out/'spirv.h').write_text('static const uint32_t shader[] = {' +
                           ','.join(hex(w[0]) for w in words) + '};\n')
PY
        if [[ "$(uname -s)" = Darwin ]]; then
            : "${VK_RUNTIME:?Set VK_RUNTIME to an existing local Vulkan SDK root}"
            flags+=(-I"$VK_RUNTIME/include" -L"$VK_RUNTIME/lib" -Wl,-rpath,"$VK_RUNTIME/lib")
        elif [[ ! -f /usr/include/vulkan/vulkan.h ]]; then
            sdk="$src/../../../build/astra-lab/vulkan-headers.tar.gz"
            [[ -f "$sdk" ]] || sdk="$src/../../../build/eyelinux/vulkan-headers.tar.gz"
            if [[ -f "$sdk" ]]; then
                if [[ ! -f "$out/include/vulkan/vulkan.h" ]]; then
                    python3 -I -B "$src/../../eyelinux/headers.py" "$sdk" "$out/include"
                fi
                flags+=(-I"$out/include")
            elif [[ -f "$out/../include/vulkan/vulkan.h" ]]; then
                flags+=(-I"$out/../include")
            fi
        fi
        "${CC:-cc}" "${flags[@]}" "$src/vulkan.c" -lvulkan -o "$out/submit"
        ;;
    test)
        "${CC:-cc}" "${flags[@]}" "$src/mock.c" -o "$out/mock"
        python3 -I -B "$src/tests.py" "$out/mock"
        ;;
    *) echo "unknown build target" >&2; exit 2 ;;
esac
