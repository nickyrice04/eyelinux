#!/bin/bash
# SPDX-License-Identifier: MIT
# Run from Finder or macOS Terminal as the owner. No startup disk change or restart.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/../.."
test -t 0 && test -t 1 || { echo 'Open this launcher in Terminal.' >&2; exit 1; }
echo 'Focus • one Linux start. Normal v10 stays the default.'
echo 'After local authentication the installer checks the EFI files read-only.'
echo 'It adds the separate trial and arms it only if all checks pass. No restart.'
exec /opt/homebrew/bin/python3 -I -B native/boot/stage.py arm
