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
runuser -u nobody -- env HOME=/run timeout 30 "$a/check-film" \
    "$a/theme/omarchy.plymouth" "$a/theme" focus full "$a/iris"
echo 'Focus trial guest passed'
