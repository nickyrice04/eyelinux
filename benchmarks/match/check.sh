#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline checks only. No GPU, sensor, microphone, model or account access.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
base=benchmarks/match
py="${PYTHON:-python3}"
[[ ! -L build && ! -L build/match ]] || exit 1
mkdir -p build/match/tmp
export TMPDIR="$PWD/build/match/tmp"
for file in "$base"/*.sh "$base"/*/*.sh; do bash -n "$file"; done
for file in "$base"/test_*.py "$base"/{prefix,video}/test_*.py; do
    "$py" -I -B "$file"
done
bash "$base/submit/build.sh" test "$PWD/build/match/submit/test"
echo 'Matched workload checks passed'
