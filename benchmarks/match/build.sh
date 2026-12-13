#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Read-only dependencies, all output under build/match. No package manager.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
b="$PWD/benchmarks/match"
o="$PWD/build/match"
[[ ! -L build && ! -L "$o" ]] || exit 1
mkdir -p "$o"/{bin,raw,tmp,summary}
export TMPDIR="$o/tmp" CLANG_MODULE_CACHE_PATH="$o/clang-cache"
case "$(uname -s)" in
Darwin)
  target=metal
  cc="${CC:-clang}"
  flags=(-mcpu=apple-m4)
  "$cc" -O2 -Wall -Wextra -Wno-missing-field-initializers "$b/meter.m" \
    -framework IOKit -framework CoreGraphics -framework Foundation -ldl -o "$o/bin/meter"
  "$cc" -O2 -DEYELINUX_APPLE benchmarks/src/glbench.c -framework OpenGL -o "$o/bin/glbench"
  "$cc" -O2 -Wall -Wextra -Werror -dynamiclib "$b/io_counter.c" -o "$o/bin/io-counter.dylib"
  swiftc -O -module-cache-path "$o/swift-cache" benchmarks/src/gpubench.swift -o "$o/bin/gpubench"
  ;;
Linux)
  target=vulkan
  cc="${CC:-cc}"
  flags=(-mcpu=native)
  if [[ -f /usr/include/EGL/egl.h && -f /usr/include/GL/gl.h ]]; then
    "$cc" -O2 -DEYELINUX_APPLE benchmarks/src/glbench.c -lEGL -lGL -o "$o/bin/glbench"
  fi
  ;;
*) echo 'Use Darwin or Linux.' >&2; exit 2 ;;
esac
for tool in cpubench membench storbench; do
  "$cc" -O3 "${flags[@]}" -pthread "benchmarks/src/$tool.c" -o "$o/bin/$tool"
done
common=(-std=c11 -O3 -Wall -Wextra -Werror -pthread)
"$cc" "${common[@]}" "$b/layout.c" -o "$o/bin/layout"
if [[ "$target" == vulkan ]]; then
  # Keep a CPU-only test available with no Vulkan runtime or headers.
  bash "$b/submit/build.sh" test "$o/submit/test"
  "$cc" "${common[@]}" -I"$o/submit/test" -DPACE_CPU_ONLY "$b/pace.c" -o "$o/bin/pace-cpu"
  [[ "${1:-}" != --cpu-only ]] || exit 0
fi
d="$o/submit/$target"
bash "$b/submit/build.sh" "$target" "$d"
if [[ "$target" == metal ]]; then
  "$cc" "${common[@]}" -I"$d" -fobjc-arc "$b/display.m" \
    -framework Foundation -framework Metal -framework QuartzCore -framework AppKit \
    -framework CoreGraphics -o "$o/bin/display"
fi
for feature in pace gap tiles; do
if [[ "$target" == metal ]]; then
  "$cc" "${common[@]}" -I"$d" -x objective-c -fobjc-arc "$b/$feature.c" \
    -framework Foundation -framework Metal -o "$o/bin/$feature"
else
  "$cc" "${common[@]}" -I"$d" -I"$d/include" -I"$o/submit/include" "$b/$feature.c" -lvulkan -o "$o/bin/$feature"
fi
done
