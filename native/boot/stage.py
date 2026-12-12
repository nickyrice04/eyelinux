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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import focus

ROOT = focus.HERE.parents[1]
MARK = 'aura-try'
ESP_SIZE = 2 << 30
MIN_FREE = 128 << 20
DISKUTIL = '/usr/sbin/diskutil'
SUDO = '/usr/bin/sudo'
require = focus.require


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
    if data == focus.MARKER.replace(b'armed',b'spent',1):
        return 'spent'
    raise ValueError('Another trial or an unrecognized marker exists. Left untouched.')


def plan(esp, files):
    require(status(esp) == 'clear', 'Trial marker present. No replacement allowed.')
    needed = {}
    for name,data in files.items():
        old = read(esp/name,64<<20,optional=True)
        require(old is None or old == data, 'Different candidate exists: ' + name)
        if old is None:
            needed[name] = data
    require(shutil.disk_usage(esp).free >= MIN_FREE + sum(map(len,needed.values())),
            'Insufficient free space for the trial and 128 MiB reserve')
    return needed


def arm(esp, files, publish):
    for name,data in plan(esp,files).items():
        publish(esp/name,data)
    # Never put a marker in place for incomplete, changed or unverified files.
    for name,data in files.items():
        require(read(esp/name,len(data)) == data,'Candidate readback failed: ' + name)
    require(status(esp) == 'clear','Marker changed during staging')
    publish(esp/MARK,focus.MARKER)
    require(status(esp) == 'armed','Could not verify marker. Check status before startup.')


def cancel(esp, remove):
    require(status(esp) == 'armed','No armed Focus trial. Nothing removed.')
    remove(esp/MARK)
    require(status(esp) == 'clear','Check marker before startup')


def disk_info(*args):
    data = subprocess.check_output([DISKUTIL,*args],stderr=subprocess.DEVNULL)
    return plistlib.loads(data)


def device():
    disks = disk_info('list','-plist','internal','physical')['AllDisksAndPartitions']
    efi = [p for d in disks for p in d.get('Partitions',[]) if p.get('Content')=='EFI']
    require(len(efi)==1 and efi[0]['Size']==ESP_SIZE,'Expected one 2 GiB internal EFI partition')
    dev = efi[0]['DeviceIdentifier']
    info = disk_info('info','-plist',dev)
    require(info['Internal'] and info['TotalSize']==ESP_SIZE and not info.get('MountPoint'),
            'EFI volume already mounted or unexpected layout')
    return dev


def sudo(*args, data=None):
    # Only fixed system utilities run elevated. Names and arguments never enter a shell string.
    result = subprocess.run([SUDO,'-n',*args],input=data,stdout=subprocess.DEVNULL)
    require(result.returncode==0,'Administrator operation failed: '+Path(args[0]).name)


@contextmanager
def mounted(readonly):
    dev = device()
    with tempfile.TemporaryDirectory(dir=ROOT/'build',prefix='focus-mount-',
                                     delete=False) as name:
        mount = Path(name)
        try:
            options = ['readOnly'] if readonly else []
            sudo(DISKUTIL,'mount',*options,'-mountPoint',name,dev)
            try:
                info = disk_info('info','-plist',dev)
                require(info.get('MountPoint') == name and os.path.ismount(name) and
                        info.get('FilesystemType')=='msdos' and info['TotalSize']==ESP_SIZE,
                        'Mount verification failed')
                yield mount
            finally:
                sudo(DISKUTIL,'unmount',dev)
        finally:
            # Never recursively clean a mount point, even when unmount failed.
            if not os.path.ismount(name):
                mount.rmdir()


def publish(path, data):
    # Exclusive creation, verify, sync, then no-clobber rename on the same filesystem.
    # A partial write cannot replace the default or be mistaken for an armed marker.
    tmp = path.with_name(path.name+'.focus-part')
    require(not os.path.lexists(tmp) and not os.path.lexists(path),'Destination occupied')
    sudo('/bin/sh','-c','set -C; /bin/cat > "$1"','focus',str(tmp),data=data)
    require(read(tmp,len(data))==data,'Temporary file verification failed')
    os.sync()
    sudo('/bin/mv','-n',str(tmp),str(path))
    os.sync()
    require(not os.path.lexists(tmp) and read(path,len(data))==data,'Final file verification failed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('check','arm','status','cancel'))
    opt = parser.parse_args()
    require(sys.platform=='darwin' and os.getuid()!=0,'Run as the regular macOS account')
    require(sys.version_info >= (3,12),'Python 3.12+ required')
    require((ROOT/'build').is_dir() and not (ROOT/'build').is_symlink(),'Check build directory')
    preparing = opt.action in ('arm','check')
    if preparing:
        film = focus.payload(ROOT/'build/eyelinux-visuals/orange-work/theme')
    device()
    # Prompt only through Terminal. A password never reaches this program.
    require(subprocess.call([SUDO,'-v'])==0,'Administrator authorization unavailable')
    with mounted(readonly=True) as esp:
        state = status(esp)
        print('Focus trial marker:',state)
        if preparing:
            files = files_for(esp,film)
            if state=='armed':
                require(all(read(esp/n,len(v))==v for n,v in files.items()),'Armed files differ')
                print('Identical trial already armed. No changes.')
                return
            plan(esp,files)
            print('Verified v10, quiet start, fallback, orange artwork and space.')
        if opt.action=='cancel':
            require(state=='armed','No armed Focus trial. Nothing removed.')
    if opt.action in ('check','status'):
        return
    with mounted(readonly=False) as esp:
        if opt.action=='arm':
            require(files_for(esp,film)==files,'Installed boot files changed. Stop.')
            arm(esp,files,publish)
        else:
            cancel(esp,lambda p:sudo('/bin/rm',str(p)))
            os.sync()
    print('One Focus start armed.' if opt.action=='arm' else 'Focus marker removed.')
    print('Normal v10 is still the default. No restart requested.')


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,EOFError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
        detail = str(exc) if isinstance(exc,ValueError) else type(exc).__name__
        sys.exit('Stopped. '+detail+' Verify status before using the Linux trial.')
