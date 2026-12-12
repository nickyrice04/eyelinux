#!/bin/bash
# SPDX-License-Identifier: MIT
# Native desktop only. Local files in build/, no installs, no downloads or setting changes.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = aarch64 ] && [ "$(id -u)" != 0 ] ||
    { echo 'Use an unprivileged Linux ARM session.' >&2; exit 2; }
grep -aq 'apple,j716c' /proc/device-tree/compatible || { echo 'Expected J716c' >&2; exit 2; }
[ "$(uname -r)" = 7.3.0-1-58-ARCH ] || { echo 'Review kernel before comparing with v10' >&2; exit 2; }
mkdir -p build
out=$(mktemp -d build/eyelinux-native.XXXXXXXX)
echo "Local results in $out"
b=benchmarks/eyelinux
ref=benchmarks/results/macos-2026-12-11-eyelinux
python3 -I -B tools/eyelinux/survey.py | tee "$out/survey.jsonl"
verify_run() { python3 -I -B "$b/verify.py" "$1" "$out" "$ref"; }
verify_run survey
{
    uname -sr
    cc --version | head -1
    glslangValidator --version
    pacman -Q mesa-aurora vulkan-aurora || true
} > "$out/versions.txt"
for mode in routed vkcompute; do
    opts=()
    src=benchmarks/src/vkcompute.comp
    args=(512 7)
    if [ "$mode" = routed ]; then
        opts=(-DEYELINUX_ROUTED)
        src=$b/routed.comp
        args=()
    fi
    glslangValidator -V "$src" -o "$out/$mode.spv"
    spirv-val "$out/$mode.spv"
    cc -O3 -DEYELINUX_APPLE "${opts[@]}" benchmarks/src/vkcompute.c -o "$out/$mode" -lvulkan -lm
    timeout -k 5 60 "$out/$mode" "$out/$mode.spv" "${args[@]}" | tee "$out/$mode.jsonl"
    verify_run survey
    sleep 5
done
cc -O2 benchmarks/src/glbench.c -o "$out/glbench" -lEGL -lOpenGL
timeout -k 5 60 "$out/glbench" alu fill draws upload readback 2> "$out/gl-errors.txt" | tee "$out/gpu-gl.jsonl"
[ ! -s "$out/gl-errors.txt" ] || { echo 'STOP: GL diagnostics present'; exit 2; }
verify_run gl
verify_run survey
if command -v llama-bench >/dev/null; then
    device=$(timeout -k 5 30 llama-bench --list-devices 2>&1 |
        sed -nE 's/^[[:space:]]*(Vulkan[0-9]+):.*Apple.*/\1/p')
    if [[ ! "$device" =~ ^Vulkan[0-9]+$ ]]; then
        echo 'Skipped GGUF, no Apple Vulkan device in llama-bench'
    else
        python3 -I -B tools/synth_gguf.py --preset llama3.2-1b --quant q4_0 --out "$out/fixture.gguf"
        echo "6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6  $out/fixture.gguf" | sha256sum -c -
        timeout -k 5 180 llama-bench --device "$device" -m "$out/fixture.gguf" -ngl 99 -t 6 -p 512,2048 -n 128 -r 5 -o jsonl > "$out/llama.jsonl"
        verify_run survey
        verify_run llama
        python3 -I -B - "$out/llama.jsonl" <<'PY'
import json,sys
for r in map(json.loads,open(sys.argv[1])):
    print(r["build_commit"], r["backends"], r["n_prompt"], r["n_gen"], r["avg_ts"])
PY
    fi
else
    echo 'Skipped GGUF, no llama-bench'
fi
if [ -n "${MLX_PYTHON:-}" ]; then
    for bits in 4 8; do
        python3 -I -B "$b/fixture.py" "$out/moe$bits" --bits "$bits"
        timeout -k 5 240 "$MLX_PYTHON" -I -B "$b/engine.py" "$out/moe$bits" > "$out/metal-pair$bits.jsonl"
        python3 -I -B "$b/compare.py" "$out/metal-pair$bits.jsonl" --reference "$ref/metal$bits.json" > "$out/check$bits.json"
        verify_run survey
        echo "Matched all $bits-bit results"
    done
    sleep 15
    timeout -k 5 180 "$MLX_PYTHON" -I -B "$b/engine.py" "$out/moe8" --tokens 256 --energy 30 | tee "$out/energy.jsonl"
    verify_run survey
    verify_run energy
else
    echo 'Skipped MLX, no verified MLX_PYTHON set'
fi
