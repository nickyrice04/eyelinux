#!/bin/bash
# SPDX-License-Identifier: MIT
# Run only in the offline job guest. No login or real display.
set -euo pipefail
a=/run/eyelinux
test "$(cat "$a/ready")" = focus
test "$(findmnt -no FSTYPE /run)" = tmpfs
systemctl show -p DropInPaths --value plymouth-start.service |grep -F /run/systemd/system/plymouth-start.service.d/eyelinux.conf
test -r /run/systemd/user/graphical-session.target.d/eyelinux.conf
grep -q '^ConditionUser=omarchy$' /run/systemd/user/eyelinux-focus.service
grep -q '^Environment=EYELINUX_FOCUS=1$' /run/systemd/user/eyelinux-focus.service
test -s "$a/theme/glint.png"
/usr/lib/qt6/bin/qmlformat "$a/Handoff.qml" >/dev/null
python3 -I -B "$a/ready.py" "" && exit 1
test "$(find "$a/theme" -name 'frame-*.png'|wc -l)" = 201
test "$(find "$a/iris" -name 'zoom-*.png'|wc -l)" = 41
cmp "$a/theme/hold.png" "$a/theme/frame-200.png"
test -r "$a/ready.py"
grep -F 'file:///run/eyelinux/iris/zoom-' "$a/Handoff.qml"
# Same bind as the service, with only the destination redirected to scratch.
mkdir "$a/check"
systemd-run --quiet --wait --pipe -p "BindReadOnlyPaths=$a/theme:$a/check" \
    /usr/bin/cmp "$a/check/hold.png" "$a/theme/hold.png"
cc -O2 -Wall -Wextra -Werror -std=gnu11 -rdynamic /mnt/job/check.c -o "$a/check-film" \
   $(pkg-config --cflags --libs ply-splash-core ply-splash-graphics) -ldl
# Keep the checker's reference reads separate from the plugin under test.
cp "$a/theme"/frame-*.png "$a/check/"
systemctl show -p ExecStartPre --value plymouth-start.service |grep -q 'touch -a -d @1'
for mode in interrupt full; do
    args=()
    if [[ $mode == full ]]; then args+=("$a/iris"); fi
    /usr/bin/bash -c '/usr/bin/touch -a -d @1 -- /run/eyelinux/theme/frame-*.png'
    systemd-run --quiet --wait --pipe -p "BindReadOnlyPaths=$a/theme:$a/check-bind" \
        /usr/bin/runuser -u nobody -- env HOME=/run timeout 30 "$a/check-film" \
        "$a/theme/omarchy.plymouth" "$a/check" focus "$mode" "${args[@]}"
    python3 -I -B - "$a" "$mode" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import ready
n = ready.resume_pose(Path(sys.argv[1]) / "theme")
print("Focus",sys.argv[2],"resume pose",n)
assert (9 <= n < 65) if sys.argv[2] == "interrupt" else (n == 195)
PY
done
bash /mnt/job/guest-qt.sh
echo 'Focus trial guest passed'
