#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stage one Focus start. The only on-disk changes are separate trial files on the ESP."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import focus

ROOT = focus.HERE.parents[1]
MARK = 'aura-try'
RETIRED = 'focus1-spent'
ESP_SIZE = 2 << 30
MIN_FREE = 128 << 20
DISKUTIL = '/usr/sbin/diskutil'
SUDO = '/usr/bin/sudo'
require = focus.require
LAB_STATE = ROOT/'build/astra-transfer/launcher-state'


def note(message):
    # Write only the launcher's fixed status, never terminal contents or credentials.
    print(message, flush=True)
    if '--lab' in sys.argv:
        fd = os.open(LAB_STATE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as out:
            print(message, file=out)
    elif sys.argv[1:] == ['arm'] and (ROOT/'build/focus-trial').is_dir():
        fd = os.open(ROOT/'build/focus-trial/focus2-state',
                     os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as out:
            print(message, file=out)


def read(path, limit, optional=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return None
        raise ValueError('Missing ' + path.name) from None
    require(stat.S_ISREG(info.st_mode) and info.st_size <= limit, 'Unexpected ' + path.name)
    return path.read_bytes()


def files_for(esp, film):
    """Validate the complete running configuration before preparing either new file."""
    for folder in (esp/'aurora', esp/'aurora/v10'):
        require(folder.is_dir() and not folder.is_symlink(), 'Missing v10 folder')
    def stage(name):
        return read(esp/'aurora'/name, focus.HEAD+2048)
    trial = focus.trial_stage(stage('stage2.bin'), stage('stage2-v10-j716s-quiet.bin'),
                              stage('stage2.bin.v9'))
    base = esp/'aurora/v10'
    require(focus.digest(read(base/'t6050-j716c-j716s.dtb',1<<20)) == focus.TREE, 'Unexpected device tree')
    focus.inflate(read(base/'Image.gz',32<<20),focus.KERNEL,'kernel')
    initrd = focus.candidate(read(base/'initramfs.cpio.gz',16<<20),film)
    return {focus.IMAGE:initrd, focus.TRIAL:trial}


def status(esp):
    data = read(esp/MARK,512,optional=True)
    if data is None:
        return 'clear'
    if data == focus.MARKER:
        return 'armed'
    if data == focus.FIRST_SPENT:
        return 'first-spent'
    if data == focus.MARKER.replace(b'armed',b'spent',1):
        return 'spent'
    raise ValueError('Another trial or an unrecognized marker exists. Left untouched.')


def plan(esp, files, expected='clear'):
    require(expected in ('clear', 'first-spent') and status(esp) == expected,
            'Trial marker present or changed. No replacement allowed.')
    if expected == 'first-spent':
        require(not os.path.lexists(esp/RETIRED), 'Previous marker backup already exists')
    needed = {}
    for name,data in files.items():
        old = read(esp/name,64<<20,optional=True)
        require(old is None or old == data, 'Different candidate exists: ' + name)
        if old is None:
            needed[name] = data
    require(shutil.disk_usage(esp).free >= MIN_FREE + sum(map(len,needed.values())),
            'Insufficient free space for the trial and 128 MiB reserve')
    return needed


def arm(esp, files, publish, expected='clear', move=None):
    require(expected != 'first-spent' or move is not None, 'Cannot archive the previous marker')
    for name,data in plan(esp,files,expected).items():
        publish(esp/name,data)
    # Never put a marker in place for incomplete, changed or unverified files.
    for name,data in files.items():
        require(read(esp/name,len(data)) == data,'Candidate readback failed: ' + name)
    require(status(esp) == expected,'Marker changed during staging')
    if expected == 'first-spent':
        require(not os.path.lexists(esp/RETIRED),'Previous marker backup appeared')
        move(esp/MARK, esp/RETIRED)
        require(read(esp/RETIRED,512) == focus.FIRST_SPENT, 'Previous marker backup failed')
    require(status(esp) == 'clear','Marker present before publication')
    publish(esp/MARK,focus.MARKER)
    require(status(esp) == 'armed','Could not verify marker. Check status before startup.')


def verified(esp, files):
    require(status(esp) == 'armed', 'Expected armed marker')
    require(all(read(esp/n,len(v)) == v for n,v in files.items()), 'Armed files differ')


def cancel(esp, remove):
    require(status(esp) == 'armed','No armed Focus trial. Nothing removed.')
    remove(esp/MARK)
    require(status(esp) == 'clear','Check marker before startup')


def disk_info(*args):
    data = subprocess.check_output([DISKUTIL,*args],stderr=subprocess.DEVNULL)
    return plistlib.loads(data)


def partition():
    disks = disk_info('list','-plist','internal','physical')['AllDisksAndPartitions']
    efi = [p for d in disks for p in d.get('Partitions',[]) if p.get('Content')=='EFI']
    require(len(efi)==1 and efi[0]['Size']==ESP_SIZE,'Expected one 2 GiB internal EFI partition')
    return efi[0]['DeviceIdentifier']


def device():
    dev = partition()
    info = disk_info('info','-plist',dev)
    require(info['Internal'] and info['TotalSize']==ESP_SIZE and not info.get('MountPoint'),
            'EFI volume already mounted or unexpected layout')
    return dev


def sudo(*args, data=None):
    # Only fixed system utilities run elevated. Names and arguments never enter a shell string.
    result = subprocess.run([SUDO,'-n',*args],input=data,stdout=subprocess.DEVNULL)
    operation = Path(args[0]).name
    if args[0] == DISKUTIL:
        operation += ' ' + args[1] + (' readOnly' if 'readOnly' in args else '')
    require(result.returncode==0,f'Administrator operation failed: {operation} ({result.returncode})')


@contextmanager
def mounted(readonly):
    dev = device()
    # Disk Arbitration can deny mounts under Documents. Keep the mount inside
    # a private temporary parent even when FAT replaces the mountpoint's mode.
    parent = Path(tempfile.mkdtemp(dir='/private/tmp', prefix='focus-mount-'))
    mount = parent / 'efi'
    try:
        mount.mkdir(mode=0o700)
        options = ['readOnly'] if readonly else []
        sudo(DISKUTIL,'mount',*options,'-mountPoint',str(mount),dev)
        try:
            info = disk_info('info','-plist',dev)
            require(info.get('MountPoint') == str(mount) and mount.is_mount(),
                    'Unexpected EFI mount point')
            # Mounted TotalSize can describe the usable FAT volume. Pin the
            # partition size from the physical disk list before and after mount.
            require(partition() == dev and info.get('DeviceIdentifier') == dev and
                    info.get('Internal') and info.get('Content') == 'EFI',
                    'Mounted EFI partition changed')
            require(info.get('FilesystemType') == 'msdos', 'Unexpected EFI filesystem')
            require(bool(os.statvfs(mount).f_flag & os.ST_RDONLY) == readonly,
                    'Unexpected EFI mount access mode')
            yield mount
        finally:
            sudo(DISKUTIL,'unmount',dev)
    finally:
        # Never recursively clean a mount point, even when unmount failed.
        if not mount.is_mount():
            if mount.exists():
                mount.rmdir()
            parent.rmdir()


def move_aside(source, dest):
    sudo('/bin/mv','-n',str(source),str(dest))
    os.sync()


def publish(path, data):
    # Exclusive creation, verify, sync, then no-clobber rename on the same filesystem.
    # A partial write cannot replace the default or be mistaken for an armed marker.
    tmp = path.with_name(path.name+'.focus-part')
    require(not os.path.lexists(tmp) and not os.path.lexists(path),'Destination occupied')
    sudo('/bin/sh','-c','set -C; /bin/cat > "$1"','focus',str(tmp),data=data)
    require(read(tmp,len(data))==data,'Temporary file verification failed')
    os.sync()
    move_aside(tmp, path)
    require(not os.path.lexists(tmp) and read(path,len(data))==data,'Final file verification failed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('check','arm','status','cancel'))
    parser.add_argument('--lab',action='store_true',help='Include the private research archive with this trial')
    opt = parser.parse_args()
    require(not opt.lab or opt.action in ('check','arm'), 'Use --lab with check or arm')
    require(sys.platform=='darwin' and os.getuid()!=0,'Run as the regular macOS account')
    require(sys.version_info >= (3,12),'Python 3.12+ required')
    require((ROOT/'build').is_dir() and not (ROOT/'build').is_symlink(),'Check build directory')
    preparing = opt.action in ('arm','check')
    extra = {}
    if preparing:
        film = focus.payload(ROOT/'build/focus-motion/theme')
    device()
    if opt.lab:
        import private_lab
        note('Preparing the private research archive in the Mac workspace.')
        extra[private_lab.NAME] = private_lab.package()
    note('Waiting for macOS administrator authentication to check EFI.')
    # Prompt only through Terminal. A password never reaches this program.
    require(subprocess.call([SUDO,'-v'])==0,'Administrator authorization unavailable')
    note('Checking the installation and trial marker read-only.')
    with mounted(readonly=True) as esp:
        state = status(esp)
        print('Focus trial marker:',state)
        if preparing:
            files = files_for(esp,film) | extra
            if state=='armed':
                verified(esp,files)
            else:
                plan(esp,files,state)
                print('Verified v10, quiet start, fallback, orange artwork and space.')
        if opt.action=='cancel':
            require(state=='armed','No armed Focus trial. Nothing removed.')
    if preparing and state=='armed':
        note('Identical trial already armed and verified. EFI unmounted.')
        return
    if opt.action in ('check','status'):
        note('Read-only check complete. EFI unmounted. Marker: '+state)
        return
    note('Rechecking v10 before staging.' if preparing else 'Checking the marker before cancellation.')
    with mounted(readonly=False) as esp:
        if opt.action=='arm':
            require((files_for(esp,film) | extra)==files,'Installed boot files changed. Stop.')
            note('Staging separate files and verifying before the one-start marker.')
            arm(esp,files,publish,state,move_aside)
        else:
            cancel(esp,lambda p:sudo('/bin/rm',str(p)))
            os.sync()
    if opt.action=='arm':
        note('Checking the armed trial on a fresh read-only mount.')
        with mounted(readonly=True) as esp:
            verified(esp,files)
            require(files_for(esp,film) | extra == files,'Changed v10 after staging')
            if state == 'first-spent':
                require(read(esp/RETIRED,512) == focus.FIRST_SPENT, 'Missing previous marker backup')
        note('One Focus start armed and verified. EFI unmounted.' if not extra else
             'One Focus start and encrypted lab verified. EFI unmounted.')
    else:
        print('Focus marker removed.')
    print('Normal v10 is still the default. No restart requested.')


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,EOFError,RuntimeError,OSError,subprocess.SubprocessError,zlib.error) as exc:
        detail = str(exc) if isinstance(exc,ValueError) else type(exc).__name__
        note('Stopped. '+detail+' Verify status before using the Linux trial.')
        sys.exit(1)
