#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline host tests from a clean checkout. No device access or live accounts.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
test ! -L build
mkdir -p build
tmp=$(mktemp -d "$PWD/build/test.XXXXXXXX")
export TMPDIR="$tmp" CLANG_MODULE_CACHE_PATH="$tmp/modules"
py=${PYTHON:-python3}
suite() { "$py" -I -B -m unittest discover -s "$1"; }
suite native/boot
suite tools/trackpad
suite tools/audio
bash -n tools/audio/Compare.command
cc -O2 -Wall -Werror tools/audio/test_narrow.c -o "$tmp/audio-test" -lm
"$tmp/audio-test"
for script in native/boot/*.sh native/boot/*.command benchmarks/eyelinux/native.sh; do bash -n "$script"; done
suite tools/eyelinux
suite tools/eyelinux-hardware
suite tools/eyelinux-import
suite tools/eyelinux-visuals
suite benchmarks/eyelinux
suite benchmarks/eyelinux/quality
bash benchmarks/match/check.sh
"$py" -I -B benchmarks/eyelinux/games/test_games.py
"$py" -I -B benchmarks/eyelinux/vulkan/test_layout.py
q=benchmarks/eyelinux/qwen4
for test in checkpoint codec compare branch; do "$py" -I -B "$q/test_$test.py"; done
"$py" -I -B "$q/gather/build.py" "$tmp/gather"
"$py" -I -B "$q/gather/bench.py" "$tmp/gather" --reps 5
d=benchmarks/results/macos-2026-12-11-eyelinux/qwen4
compare() { "$py" -I -B "$q/compare.py" "$@" >/dev/null; }
compare "$d"/{baseline,queued,ram,pread,pack-python,pack-native,wide}.jsonl
compare "$d"/{long,widelong}.jsonl
compare "$d"/{desk-narrow,desk-wide}.jsonl
echo 'Passed host checks and three groups of decoder trials.'
