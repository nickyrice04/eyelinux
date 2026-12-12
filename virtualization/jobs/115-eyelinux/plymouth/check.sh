#!/bin/bash
# SPDX-License-Identifier: MIT
# Guest only. Both arguments point into the job's private tmpfs workspace.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
theme=$(realpath -e "$1/usr/share/plymouth/themes/eyelinux")
scratch=$(mktemp -d "$2"/splash-test.XXXXXXXX)
chmod 755 "$scratch"
test -r /usr/lib/plymouth/script.so
pacman -Q plymouth
# Resolve both theme paths against the staged files, leaving the original alone.
python3 -I -B - "$theme" "$scratch/theme.plymouth" <<'PY'
from pathlib import Path
import sys
theme, out = map(Path,sys.argv[1:])
text = (theme/"eyelinux.plymouth").read_text()
base = "/usr/share/plymouth/themes/eyelinux"
if text.count(base) != 2 or "ModuleName=script" not in text:
    raise SystemExit("unexpected Plymouth descriptor")
out.write_text(text.replace(base,str(theme)))
PY
TMPDIR="$scratch" cc -O2 -Wall -Wextra -Werror -std=gnu11 -rdynamic \
    "$here/check.c" -o "$scratch/check" $(pkg-config --cflags --libs ply-splash-core ply-splash-graphics) -ldl
cd "$scratch"
runuser -u nobody -- env HOME="$scratch" timeout 30 ./check "$scratch/theme.plymouth" "$theme"
