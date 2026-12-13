#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")"/../../..
test "$(uname -sm)" = "Darwin arm64" || { echo "Requires Apple silicon" >&2; exit 2; }
dest="$PWD/build/match/video"
mkdir -p "$dest/bin" "$dest/tmp" "$dest/tmp/modules"
export TMPDIR="$dest/tmp" HOME="$dest/tmp" CLANG_MODULE_CACHE_PATH="$dest/tmp/modules"
clang -O2 -fobjc-arc -Wall -Wextra -Werror -dynamiclib \
    benchmarks/match/video/vtbridge.m \
    -framework Foundation -framework CoreMedia -framework CoreVideo \
    -framework VideoToolbox -o "$dest/bin/libvtbridge.dylib"
