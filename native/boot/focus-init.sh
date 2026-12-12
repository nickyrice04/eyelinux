# SPDX-License-Identifier: MIT
# Sourced in a subshell after v10 mounts its root. Nothing is written to /new_root.
# switch_root moves the existing /run tmpfs into the new root.
focus_copy() {
    local f
    mkdir -p /run/eyelinux/{theme,iris} || return 1
    for f in /focus/theme/* /focus/iris/* /focus/{Handoff.qml,ready.py,plymouthd.conf}; do
        cat "$f" > "/run/eyelinux/${f#/focus/}" || return 1
    done
    # Publish only after the last frame. Don't create mount targets on disk.
    [[ -f /new_root/etc/plymouth/plymouthd.conf &&
       -d /new_root/usr/share/plymouth/themes/omarchy &&
       -f /new_root/usr/lib/plymouth/script.so ]] || return 1
    mkdir -p /run/systemd/system/plymouth-start.service.d \
        /run/systemd/user/graphical-session.target.d || return 1
    cat /focus/eyelinux-focus.service > /run/systemd/user/eyelinux-focus.service || return 1
    cat /focus/desktop.conf > /run/systemd/user/graphical-session.target.d/eyelinux.conf || return 1
    cat /focus/splash.conf > /run/systemd/system/plymouth-start.service.d/eyelinux.conf || return 1
    echo focus > /run/eyelinux/ready
}
umask 022
while read -r source target kind rest; do
    if [[ $target == /run && $kind == tmpfs ]]; then
        focus_copy
        exit $?
    fi
done < /proc/mounts
exit 1
