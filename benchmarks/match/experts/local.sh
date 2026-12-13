#!/bin/bash
# SPDX-License-Identifier: MIT
# One previously verified Mac checkpoint, eight expert slices over a private pipe.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
[[ $(uname -s) == Darwin ]] || exit 2
python3 -I -B benchmarks/eyelinux/vulkan/extract.py "$1" | build/match/experts/run --run oq8e
