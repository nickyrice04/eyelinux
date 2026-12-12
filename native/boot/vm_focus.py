# SPDX-License-Identifier: MIT
"""Make a guest-only copy of the Focus initrd for the private ARM test guest."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import focus

# The virtual machine has a built-in VirtIO disk and no Apple devices. Use
# scratch targets in the initial RAM filesystem to exercise the same guard.
# Mounting the guest root over them never adds anything to its filesystem.
VM = b"""#!/usr/bin/bash
export PATH=/usr/bin
set -e
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs /run
mkdir -p /new_root/{etc/plymouth,usr/share/plymouth/themes/omarchy,usr/lib/plymouth}
: >/new_root/etc/plymouth/plymouthd.conf
: >/new_root/usr/lib/plymouth/script.so
for ((i=0;i<100;i++)); do
    [[ -b /dev/vda ]] && break
    sleep 0.1
done
""" + focus.SWITCH


def make(source, stage):
    base = focus.inflate(source.read_bytes(),focus.INITRD,'initramfs')
    # Run the same hook just before mounting over the test targets. Guest
    # Plymouth stays disabled. Test its plugin independently on a RAM display.
    return focus.extend(base, VM, focus.payload(stage),
                        hook=focus.HOOK + b'mount -t btrfs -o rw,subvol=@ /dev/vda /new_root\n')


if __name__=='__main__':
    source,stage,output = map(Path,sys.argv[1:])
    with output.open('xb') as f:
        f.write(make(source,stage))
