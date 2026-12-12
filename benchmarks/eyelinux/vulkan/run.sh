#!/bin/bash
# SPDX-License-Identifier: MIT
# No network or installations. Use an empty new working directory.
set -euo pipefail
umask 077
if [[ $# -lt 2 || $# -gt 3 || ( $1 != --check && $1 != --native ) ]]; then
    echo "usage: run.sh --check|--native NEW_DIRECTORY [VERIFIED_MODEL]" >&2
    exit 2
fi
[[ $(uname -s) == Linux && $(uname -m) == aarch64 ]] || { echo "Linux ARM64 required" >&2; exit 2; }
if [[ $1 == --native ]]; then
    [[ $EUID -ne 0 && $(uname -r) == 7.3.0-1-58-ARCH ]] && grep -aq 'apple,j716c' /proc/device-tree/compatible ||
        { echo "Expected v10 J716c and an ordinary desktop user" >&2; exit 2; }
fi
src=$(cd "$(dirname "$0")" && pwd)
mkdir -- "$2"
work=$(cd "$2" && pwd)
export TMPDIR="$work" XDG_CACHE_HOME="$work/cache" MESA_SHADER_CACHE_DISABLE=true
shaders=$work
if ! command -v glslangValidator >/dev/null || ! command -v spirv-val >/dev/null; then
    shaders="$work/verified"
    python3 -I -B "$src/shaders.py" --stage "$shaders"
fi
includes=()
if [[ ! -f /usr/include/vulkan/vulkan.h ]]; then
    archive="$src/../../../build/astra-lab/vulkan-headers.tar.gz"
    if [[ $shaders == "$work" && -f "$work/../include/vulkan/vulkan.h" ]]; then
        includes=(-I"$work/../include")
    elif [[ -f $archive ]]; then
        python3 -I -B "$src/../headers.py" "$archive" "$work/include"
        includes=(-I"$work/include")
    else
        echo "Missing Vulkan headers" >&2
        exit 2
    fi
fi
cc -std=c11 -O3 -Wall -Wextra -Werror "${includes[@]}" "$src/replay.c" -o "$work/replay" -lvulkan -lm
if [[ $shaders == "$work" ]]; then
    for variant in basic subgroup; do
        flags=()
        if [[ $variant == subgroup ]]; then flags=(-DSUBGROUP=1); fi
        glslangValidator --quiet -V --target-env vulkan1.1 "${flags[@]}" "$src/expert.comp" -o "$work/$variant.spv"
        spirv-val --target-env vulkan1.1 "$work/$variant.spv"
    done
fi
run=(timeout -k 5 60 "$work/replay" "$1")
if [[ $# == 3 ]]; then
    python3 -I -B "$src/extract.py" "$3" | "${run[@]}" oq8e "$shaders/basic.spv" "$shaders/subgroup.spv"
else
    "${run[@]}" fixture "$shaders/basic.spv" "$shaders/subgroup.spv"
fi
