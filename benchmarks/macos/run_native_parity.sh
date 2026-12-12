#!/bin/bash
# SPDX-License-Identifier: MIT
# macOS side of the matched native parity set (benchmarks/native-parity-set.txt), the same
# commands the J716c Linux session runs with ilinux-baseline. Adds total system power from the
# battery controller's telemetry (no root), sampled every second during an idle period and the
# power phases, and Metal GPU numbers as a macOS-only reference.
#   benchmarks/macos/run_native_parity.sh OUT_DIR
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:?out dir}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
if [ -z "${CAFFEINATED:-}" ]; then export CAFFEINATED=1; exec caffeinate -i "$0" "$@"; fi
BIN="$(mktemp -d "${TMPDIR:-/tmp}/native-parity.XXXXXX")"
trap 'rm -rf "$BIN"' EXIT
F="-O3 -mcpu=apple-m4 -pthread"
clang $F "$ROOT/benchmarks/src/cpubench.c" -o "$BIN/cpubench"
clang $F "$ROOT/benchmarks/src/membench.c" -o "$BIN/membench"
clang -O2 "$ROOT/benchmarks/src/glbench.c" -o "$BIN/glbench" -framework OpenGL 2>/dev/null
swiftc -O -module-cache-path "$BIN/swift-cache" "$ROOT/benchmarks/src/gpubench.swift" -o "$BIN/gpubench"

state() {  # environment snapshot, no identifiers
  {
    echo "phase=$1 date=$(date -u +%FT%TZ)"
    sw_vers | tr '\n' ' '; echo
    echo "model=$(sysctl -n hw.model) chip=$(sysctl -n machdep.cpu.brand_string) mem=$(sysctl -n hw.memsize)"
    echo "loadavg=$(sysctl -n vm.loadavg)"
    pmset -g batt | sed -n '1,2p' | sed -E 's/\(id=[0-9]+\)//'
    pmset -g | grep -iE 'lowpowermode|powermode' || true
    pmset -g therm 2>/dev/null | grep -v '^$' || true
    clang --version | head -1
  } > "$OUT/env-$1.txt" 2>&1
}

system_load() {  # total system power in mW, from the battery controller
  ioreg -rn AppleSmartBattery | grep -o '"SystemLoad"=[0-9]*' | head -1 | cut -d= -f2
}

sample_power() {  # label: sample once a second until the marker file goes away
  local label=$1 marker=$2
  while [ -e "$marker" ]; do
    printf '{"label":"%s","t":%s,"system_mw":%s}\n' "$label" "$(date +%s)" "$(system_load || echo null)"
    sleep 1
  done >> "$OUT/power.jsonl"
}

powered() {  # label command...: run the command while sampling power
  local label=$1 marker="$BIN/sampling"; shift
  touch "$marker"; sample_power "$label" "$marker" & local sampler=$!
  "$@"
  rm -f "$marker"; wait "$sampler" || true
}

state start
grep -v '^#' "$ROOT/benchmarks/native-parity-set.txt" | while read -r program args; do
  [ -n "$program" ] || continue
  case "$program" in
    cpubench) out=cpu.jsonl ;; membench) out=mem.jsonl ;; glbench) out=gpu-gl.jsonl ;; *) continue ;;
  esac
  "$BIN/$program" $args >> "$OUT/$out" 2>> "$OUT/errors.txt" || echo "failed: $program $args" >> "$OUT/errors.txt"
  sleep 3
done
state after-set
# Power phases, the same as ilinux-baseline's: 60 s each (see native_parity.POWER_PHASES).
sleep 20
powered idle-60s sleep 60
powered fma-1t-60s "$BIN/cpubench" fma -t 1 -s 60 -r 1 >> "$OUT/power-runs.jsonl"
sleep 20
powered fma-18t-60s "$BIN/cpubench" fma -t 18 -s 60 -r 1 >> "$OUT/power-runs.jsonl"
state after-power
"$BIN/gpubench" all >> "$OUT/gpu-metal.jsonl" 2>> "$OUT/errors.txt" || echo "failed: gpubench" >> "$OUT/errors.txt"
state end
echo "results in $OUT"
