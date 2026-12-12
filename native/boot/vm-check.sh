#!/bin/bash
# SPDX-License-Identifier: MIT
# Boot only the offline ARM test guest. Source is an existing pinned v10 archive.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
test "$#" = 2
test ! -L build
vm="$PWD/../apple-silicon-linux-research/virtualization"
lock="$PWD/../ilinux-publish/tools/lock.sh"
run=$(mktemp -d "$PWD/build/focus-vm.XXXXXXXX")
echo "Guest scratch: ${run##*/}"
mkdir "$run/job"
python3 -I -B native/boot/vm_focus.py "$1" "$2" "$run/guest.gz"
cp virtualization/jobs/115-eyelinux/plymouth/check.c "$run/job/"
cp native/boot/guest-test.sh "$run/job/run.sh"
cp native/boot/guest-qt.sh "$run/job/"
owner="focus-${run##*/}-$$"
"$lock" acquire vm "$owner" 'Focus trial on VirtIO'
trap '"$lock" release vm "$owner"' EXIT
TMPDIR="$run" caffeinate -i "$vm/bin/vzrun" --no-net --cpus 6 --mem 8 \
    --kernel "$vm/images/alarm/Image-7.1.6-vzrun2-pkg" --initrd "$run/guest.gz" \
    --cmdline 'console=hvc0 root=/dev/vda rootflags=subvol=@ rw rootwait rdinit=/focus-init quiet loglevel=3 panic=2 plymouth.enable=0 eyelinux.focus=1 systemd.mask=systemd-networkd-wait-online.service' \
    --disk "$vm/images/alarm/root-btrfs.img" --share "$run/job:job" \
    </dev/null >"$run/console.log" 2>&1
log="$run/job/out/run.log"
grep -Fx 'Focus trial guest passed' "$log"
tail -1 "$log" |grep -Eq '^vzjob: start=[^ ]+ end=[^ ]+ exit=0$'
