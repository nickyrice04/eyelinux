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
python3 -I -B - "$out/survey.jsonl" <<'PY'
import json, sys
env, idle, gpu = map(json.loads, open(sys.argv[1]))
if not (env["cleanup_mask"] and all(env["modules"]) and env["sleep_off"] and env["lid_off"]):
    sys.exit("STOP: check boot fallback and sleep protections")
if gpu.get("status") != "listed" or not gpu.get("apple_gpu") or gpu.get("software_present"):
    sys.exit("STOP: an unambiguous Apple GPU is required")
if idle["changed"] or not any(env["external"]) or any(s == "Discharging" for s in env["power"]):
    sys.exit("STOP: use stable external power and brightness for this comparison")
PY
systemctl is-active --quiet ilinux-thermald.service || { echo 'STOP: thermal manager inactive'; exit 2; }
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
    cc -O3 "${opts[@]}" benchmarks/src/vkcompute.c -o "$out/$mode" -lvulkan -lm
    timeout 60 "$out/$mode" "$out/$mode.spv" "${args[@]}" | tee "$out/$mode.jsonl"
    sleep 5
done
cc -O2 benchmarks/src/glbench.c -o "$out/glbench" -lEGL -lOpenGL
timeout 60 "$out/glbench" alu fill draws upload readback | tee "$out/gpu-gl.jsonl"
if command -v llama-bench >/dev/null; then
    if ! llama-bench --list-devices 2>&1 | grep -Ei 'Vulkan[0-9]+:.*Apple' >/dev/null; then
        echo 'Skipped GGUF, no Apple Vulkan device in llama-bench'
    else
        python3 -I -B tools/synth_gguf.py --preset llama3.2-1b --quant q4_0 --out "$out/fixture.gguf"
        echo "6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6  $out/fixture.gguf" | sha256sum -c -
        timeout 180 llama-bench -m "$out/fixture.gguf" -ngl 99 -t 6 -p 512,2048 -n 128 -r 5 -o jsonl > "$out/llama.jsonl"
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
        timeout 240 "$MLX_PYTHON" -I -B "$b/engine.py" "$out/moe$bits" > "$out/metal-pair$bits.jsonl"
        python3 -I -B "$b/compare.py" "$out/metal-pair$bits.jsonl" --reference "$ref/metal$bits.json" > "$out/check$bits.json"
        echo "Matched all $bits-bit results"
    done
    sleep 15
    timeout 180 "$MLX_PYTHON" -I -B "$b/engine.py" "$out/moe8" --tokens 256 --energy 30 | tee "$out/energy.jsonl"
else
    echo 'Skipped MLX, no verified MLX_PYTHON set'
fi
