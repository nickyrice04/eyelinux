#!/bin/bash
# SPDX-License-Identifier: MIT
# Guest only. Both arguments point into the job's private tmpfs workspace.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
builder=$(realpath -e tools/eyelinux-visuals/build.py)
theme=$(realpath -e "$1/usr/share/plymouth/themes/eyelinux")
scratch=$(mktemp -d "$2"/splash-test.XXXXXXXX)
chmod 755 "$scratch"
test -r /usr/lib/plymouth/script.so
pacman -Q plymouth
TMPDIR="$scratch" cc -O2 -Wall -Wextra -Werror -std=gnu11 -rdynamic \
    "$here/check.c" -o "$scratch/check" $(pkg-config --cflags --libs ply-splash-core ply-splash-graphics) -ldl
cd "$scratch"

exercise() {
    local film=$1 staged=$2 descriptor="$scratch/$1.plymouth"
    # Resolve both theme paths against the staged files, leaving the original alone.
    python3 -I -B - "$film" "$staged" "$descriptor" <<'PY'
from pathlib import Path
import sys
film = sys.argv[1]
theme, out = map(Path,sys.argv[2:])
title, last = {
    "firstlight": ("First Light",200),
    "nocturne": ("Nocturne",125), "stargazer": ("Stargazer",155),
    "parallax": ("Parallax",125), "waddle": ("One Small Step",215)
}[film]
text = (theme/"eyelinux.plymouth").read_text()
base = "/usr/share/plymouth/themes/eyelinux"
if text.count(base) != 2 or "ModuleName=script" not in text or f"Description={title}" not in text:
    raise SystemExit("unexpected Plymouth descriptor")
if len(list(theme.glob("frame-*.png"))) != last+1:
    raise SystemExit("unexpected frame count")
if (theme/"hold.png").read_bytes() != (theme/f"frame-{last}.png").read_bytes():
    raise SystemExit("wrong handoff for selected film")
out.write_text(text.replace(base,str(theme)))
PY
    if [[ "$film" == "$primary" ]]; then
        runuser -u nobody -- env HOME="$scratch" timeout 15 ./check "$descriptor" "$staged" "$film" interrupt
    fi
    if [[ "$film" == firstlight ]]; then
        runuser -u nobody -- env HOME="$scratch" timeout 15 ./check "$descriptor" "$staged" "$film" trace
    fi
    runuser -u nobody -- env HOME="$scratch" timeout 30 ./check "$descriptor" "$staged" "$film" full
    if [[ "$film" == "$primary" ]]; then
        for trial in refresh elapsed; do
            runuser -u nobody -- env HOME="$scratch" timeout 30 ./check \
                "$descriptor" "$staged" "$film" "$trial" | tee "$scratch/$trial.log"
        done
        python3 -I -B - "$scratch" <<'PYTHON'
from pathlib import Path
import json, sys
def result(mode):
    lines=(Path(sys.argv[1])/(mode+".log")).read_text().splitlines()
    return next(json.loads(line) for line in lines if line.startswith('{"bench"'))
refresh, elapsed = result("refresh"), result("elapsed")
if refresh["skipped"] or elapsed["hold_ms"] < elapsed["target_ms"]-160:
    raise SystemExit("invalid control or premature hold")
if not elapsed["skipped"] or elapsed["hold_ms"] > refresh["hold_ms"]+160:
    raise SystemExit("elapsed timing regressed")
PYTHON
    fi
}

primary=firstlight
if grep -qx 'Description=Nocturne' "$theme/eyelinux.plymouth"; then
    primary=nocturne
elif grep -qx 'Description=One Small Step' "$theme/eyelinux.plymouth"; then
    primary=waddle
elif grep -qx 'Description=Parallax' "$theme/eyelinux.plymouth"; then
    primary=parallax
elif grep -qx 'Description=Stargazer' "$theme/eyelinux.plymouth"; then
    primary=stargazer
fi
exercise "$primary" "$theme"
# Each alternate uses private scratch. Only the selected film enters the package.
install -d -m 755 "$scratch/source"
install -m 644 "${builder%/*}"/{build.py,eyes.c,parallax.c,stargazer.c,nocturne.c,firstlight.c,studio.h,letters.h,raster.h,eyelinux.script,eyelinux.plymouth} "$scratch/source/"
for alternate in firstlight nocturne stargazer parallax waddle; do
    if [[ "$alternate" == "$primary" ]]; then continue; fi
    tree="$scratch/alternate-$alternate"
    install -d -m 755 -o nobody "$tree"
    runuser -u nobody -- env HOME="$tree" timeout 120 python3 -I -B "$scratch/source/build.py" \
        "$tree" --package-only --film "$alternate"
    exercise "$alternate" "$tree/usr/share/plymouth/themes/eyelinux"
done
