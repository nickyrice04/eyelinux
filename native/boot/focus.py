# SPDX-License-Identifier: MIT
"""Build a one-boot Focus extension to the pinned iLinux v10 SSD image.

All transformations are in memory. This module neither mounts nor writes EFI.
No installation identifier is serialized outside the EFI Stage 2 copy.
"""
import gzip
import hashlib
import io
from pathlib import Path
import re
import stat
from early import logo_record

HERE = Path(__file__).resolve().parent
VISUALS = HERE.parents[1] / 'tools/eyelinux-visuals'
SPLASH = 'usr/share/plymouth/themes/eyelinux'
ZOOM = 'usr/share/eyelinux/iris'
# Mac render of the accepted orange cut, scale 2, --package-only.
FILM = '06ce9a5ff36536e404da9282c8a41bc1b2e915d8b4e166abd36b0fa9f5545df0'
# Uncompressed SSD startup archive rebuilt from the v9 userland and v10 modules.
INITRD = '4488f3774d061a8f92474a7a5a2f93dc418fd4d7775abfbed5e9d9c4e79939c7'
KERNEL = 'ef12d993962674faeb48e5d95bd83b84910f728de4b410734450e665d169a11b'
TREE = 'e885adebf1f90e582e59ad07ec315e3e3cc618ad35d675d7fb607601ebd0f8c0'
HEAD = 3899392
QUIET = 'e214d29d55785954776fa59843502c88261259d1843768a28000d5f59cfa5b99'
VERBOSE = '9212c5b3e78e7d9ce3899f69226fdf30e03cc8818155b4746ce7e9a18adc2f58'
V9 = '17a03caf6d8f59b25f3fa7fd36e36e8a83abe63f4fac7e6a4d3717904995903e'
TRIAL = 'aurora/stage2-focus2.bin'
IMAGE = 'aurora/focus2.cpio.gz'
FIRST_SPENT = b'spent\naurora/stage2-focus.bin\n'
MARKER = b'armed\n' + TRIAL.encode() + b'\n'
SWITCH = b'exec switch_root /new_root /usr/lib/systemd/systemd\n'
HOOK = b'( . /focus/init.sh ) || echo "Focus unavailable, continuing v10" > /dev/kmsg\n'
ID = rb'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}'
ARGS = (b'console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 panic=0 arm64.nomte ')
LINE = re.compile(rb'(boot=' + ID + rb';aurora/v10/Image\.gz;aurora/v10/t6050-j716c-j716s\.dtb;)'
                  rb'aurora/v10/initramfs\.cpio\.gz\nchosen\.bootargs=' + re.escape(ARGS)
                  + rb'(root=PARTUUID=' + ID + rb' rootflags=subvol=@,noatime,compress=zstd\n)')
# Keep the real console for exceptional paths. No forced login, mode change or delay.
FOCUS_ARGS = (b'console=tty0 rdinit=/focus-init rw quiet splash loglevel=3 panic=0 arm64.nomte '
              b'logo.nologo plymouth.use-simpledrm systemd.show_status=false eyelinux.focus=1 ')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inflate(data, expected, name):
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        raw = stream.read(64 << 20)
    require(digest(raw) == expected, 'Unrecognized v10 ' + name)
    return raw


def trial_stage(current, quiet, rescue):
    require(digest(current[:HEAD]) in (QUIET, VERBOSE), 'Default is not v10')
    require(digest(quiet[:HEAD]) == QUIET, 'Unknown quiet Stage 2')
    require(current[HEAD:] == quiet[HEAD:], 'Quiet and default boot lines differ')
    match = LINE.fullmatch(current[HEAD:])
    require(match, 'Unexpected v10 boot lines')
    old = current[HEAD:].replace(b'aurora/v10/', b'aurora/v9/').replace(b'j716c-j716s', b'j716c')
    require(digest(rescue[:HEAD]) == V9 and rescue[HEAD:] == old, 'Unexpected v9 rescue copy')
    return (quiet[:HEAD] + logo_record() + match[1] + IMAGE.encode() + b'\nchosen.bootargs='
            + FOCUS_ARGS + match[2])


def payload(stage):
    """Whitelist every asset. Never extract a downloaded package into an initramfs."""
    names = [f'{SPLASH}/frame-{i}.png' for i in range(201)]
    names += [f'{SPLASH}/{n}' for n in ('glint.png','hold.png','eyelinux.script','eyelinux.plymouth')]
    names += [f'{ZOOM}/zoom-{i}.png' for i in range(41)]
    inputs = {}
    for name in sorted(names):
        f = stage / name
        require(f.is_file() and not f.is_symlink() and f.stat().st_size <= 2<<20, 'Missing or invalid film asset')
        inputs[name] = f.read_bytes()
    manifest = b''.join(n.encode() + b'\0' + hashlib.sha256(data).digest() for n,data in inputs.items())
    require(digest(manifest) == FILM, 'Expected the approved 960 by 540 orange Focus render')
    files = {n.replace(SPLASH,'theme').replace(ZOOM,'iris'):data for n,data in inputs.items()}
    files['theme/omarchy.plymouth'] = files.pop('theme/eyelinux.plymouth').replace(
        b'/' + SPLASH.encode(), b'/run/eyelinux/theme')
    files['Handoff.qml'] = (VISUALS/'Handoff.qml').read_bytes().replace(
        b'/' + SPLASH.encode(), b'/run/eyelinux/theme').replace(
        b'/' + ZOOM.encode(), b'/run/eyelinux/iris')
    files['ready.py'] = (VISUALS/'ready.py').read_bytes()
    files['init.sh'] = (HERE/'focus-init.sh').read_bytes()
    # Only Plymouth's service namespace sees the trial descriptor and zero delay.
    files['plymouthd.conf'] = b'[Daemon]\nTheme=omarchy\nShowDelay=0\n'
    files['splash.conf'] = b"""[Service]
# Reset only the private tmpfs copies. A read by Plymouth marks the pose.
# A missing touch or noatime mount simply starts the continuation at zero.
ExecStartPre=-/usr/bin/bash -c '/usr/bin/touch -a -d @1 -- /run/eyelinux/theme/frame-*.png'
BindReadOnlyPaths=/run/eyelinux/plymouthd.conf:/etc/plymouth/plymouthd.conf
BindReadOnlyPaths=/run/eyelinux/theme:/usr/share/plymouth/themes/omarchy
"""
    files['desktop.conf'] = b'[Unit]\nWants=eyelinux-focus.service\n'
    files['eyelinux-focus.service'] = b"""[Unit]
Description=Focus desktop handoff
ConditionUser=omarchy
ConditionKernelCommandLine=eyelinux.focus=1
ConditionPathExists=/run/eyelinux/ready
ConditionFileIsExecutable=/usr/bin/quickshell
After=wayland-session-waitenv.service
PartOf=graphical-session.target

[Service]
Type=exec
Environment=EYELINUX_FOCUS=1
ExecStart=/usr/bin/quickshell --path /run/eyelinux/Handoff.qml
RuntimeMaxSec=16
TimeoutStopSec=1
Restart=no
"""
    return files


def entry(name, data, inode, mode):
    path = name.encode('ascii') + b'\0'
    fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0)
    header = b'070701' + b''.join(b'%08x' % i for i in fields) + path
    return header + bytes(-len(header)%4) + data + bytes(-len(data)%4)


def extend(raw, startup, files, *, hook=HOOK):
    """Insert new entries at the original newc trailer. Keep /init intact."""
    end = raw.rfind(b'070701', 0, raw.rfind(b'TRAILER!!!\0'))
    require(end > 0 and raw[end+110:].rstrip(b'\0') == b'TRAILER!!!', 'Invalid newc trailer')
    require(startup.count(SWITCH) == 1, 'Missing v10 switch_root')
    out = bytearray(raw[:end])
    out += entry('focus-init', startup.replace(SWITCH, hook + SWITCH), 1000, stat.S_IFREG|0o755)
    for i,folder in enumerate(('focus','focus/theme','focus/iris'),1001):
        out += entry(folder,b'',i,stat.S_IFDIR|0o755)
    for i,(name,data) in enumerate(sorted(files.items()),1004):
        out += entry('focus/'+name,data,i,stat.S_IFREG|0o644)
    out += raw[end:end+124]
    out += bytes(-len(out)%512)
    return gzip.compress(bytes(out),compresslevel=6,mtime=0)


def candidate(initrd, files):
    raw = inflate(initrd, INITRD, 'initramfs')
    # The pinned builder writes init last. No archive member is extracted to disk.
    begin = raw.rfind(b'#!/usr/bin/bash\n# Find the btrfs root')
    end = raw.rfind(b'070701',0,raw.rfind(b'TRAILER!!!\0'))
    require(0 < begin < end, 'Missing /init')
    return extend(raw, raw[begin:end].rstrip(b'\0'), files)
