#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
o="$PWD/build/match"
out="$o/experts"
src=benchmarks/match/experts
[[ ! -L build && ! -L $o && ! -L $out ]] || exit 1
mkdir -p "$out" "$o/tmp"
export TMPDIR="$o/tmp" CLANG_MODULE_CACHE_PATH="$o/clang-cache"
python3 -I -B "$src/inputs.py" header "$out"
flags=(-I"$out" -std=c11 -Wall -Wextra -Werror -O3 -fno-fast-math)
case "$(uname -s)" in
Darwin)
  clang "${flags[@]}" -x objective-c -fobjc-arc "$src/runner.c" -framework Metal -framework Foundation -o "$out/run"
  ;;
Linux)
  if command -v glslangValidator >/dev/null && command -v spirv-val >/dev/null; then
    for variant in basic subgroup; do
      options=()
      if [[ $variant = subgroup ]]; then options=(-DSUBGROUP=1); fi
      glslangValidator --quiet -V --target-env vulkan1.1 "${options[@]}" \
        benchmarks/eyelinux/vulkan/expert.comp -o "$out/$variant.spv"
      spirv-val --target-env vulkan1.1 "$out/$variant.spv"
    done
  else
    python3 -I -B "$src/inputs.py" offline "$out"
  fi
  "${CC:-cc}" "${flags[@]}" -I"$o/submit/vulkan/include" -I"$o/submit/include" \
    "$src/runner.c" -lvulkan -lm -o "$out/run"
  ;;
*) exit 2 ;;
esac
