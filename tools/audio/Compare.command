#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/../.."
test ! -L build
mkdir -p build
work=$(mktemp -d "$PWD/build/audio.XXXXXXXX")
export TMPDIR="$work" CLANG_MODULE_CACHE_PATH="$work/clang"
cd tools/audio
clang -O2 -Wall -Werror -fobjc-arc -framework AVFoundation -framework Foundation \
  -framework CoreMedia -framework IOKit -framework CoreAudio \
  -Wl,-sectcreate,__TEXT,__info_plist,Info.plist compare.m -o "$work/compare"
codesign --force -s - --entitlements audio.entitlements "$work/compare"
codesign --verify "$work/compare"
clang -O2 -Wall -Werror test_narrow.c -o "$work/synthetic"
"$work/synthetic"
if [[ ${1:-} == --self-test ]]; then exit 0; fi
if [[ ${1:-} == --guided ]]; then mode=--guided; else test "$#" = 0; mode=--attended; fi
cd "$work"
echo waiting > status
trap 'echo "exit $?" > status' EXIT
./compare "$mode"
printf 'Summary saved locally in build/%s/result.json\n' "${work##*/}"
