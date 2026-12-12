#!/usr/bin/env python3
"""Inspect local files and register owner-selected software in the Linux desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unicodedata

HERE = Path(__file__).resolve()
SYSTEM = Path("/usr/share/applications")
# Filename hints only. Never trust a disk label or execute a command from the image.
NATIVE = {
    "firefox": ("firefox", "org.mozilla.firefox"),
    "vlc": ("vlc", "org.videolan.VLC"),
    "inkscape": ("org.inkscape.Inkscape", "inkscape"),
    "gimp": ("gimp", "org.gimp.GIMP"),
    "blender": ("blender", "org.blender.Blender"),
    "krita": ("org.kde.krita", "krita"),
    "libreoffice": ("libreoffice-startcenter",),
    "obsidian": ("obsidian",),
    "thunderbird": ("thunderbird", "org.mozilla.Thunderbird"),
    "audacity": ("audacity", "org.audacityteam.Audacity"),
}
PE = {0x14c: ("x86", 0x10b), 0x8664: ("x86_64", 0x20b)}
LIMIT = 16 * 1024**3


def check(condition, message):
    if not condition:
        raise ValueError(message)


def target():
    check(sys.platform == "linux" and platform.machine() in ("aarch64", "arm64"),
          "Registration and launch require native ARM64 Linux. Use inspect here.")
    check(os.geteuid() != 0, "Use an ordinary desktop account.")


def safe_text(value):
    check(value and all(not unicodedata.category(c).startswith("C") for c in value),
          "Control characters are unsupported.")
    return value


def paths(key):
    check(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", key), "Invalid app ID.")
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")
    check(home.is_absolute(), "XDG_DATA_HOME must be absolute.")
    safe_text(str(home))
    return home/"eyelinux"/"apps"/key, home/"applications"/f"eyelinux-{key}.desktop"


def regular(path):
    check(stat.S_ISREG(path.lstat().st_mode), "Expected a regular file, without symlinks.")
    return path


def inspect_file(path):
    """Bounded header inspection only. Malformed executables can still pass."""
    suffix = path.suffix.lower()
    with regular(path).open("rb") as f:
        size = os.fstat(f.fileno()).st_size
        h = f.read(64)
        check(len(h) == 64, "Truncated input.")
        if suffix == ".dmg":
            check(size >= 512, "Truncated DMG.")
            f.seek(-512, 2)
            check(f.read(4) == b"koly", "Expected a UDIF disk image trailer.")
            return "dmg"
        if suffix == ".appimage":
            check(h[:6] == b"\x7fELF\x02\x01" and h[8:11] == b"AI\x02"
                  and h[18:20] == b"\xb7\x00", "Only AArch64 type 2 AppImage files are supported.")
            return "aarch64"
        check(suffix == ".exe" and h[:2] == b"MZ", "Expected a Windows PE .exe, .dmg or .AppImage.")
        offset = int.from_bytes(h[60:64], "little")
        check(64 <= offset <= size - 96, "Invalid PE offset.")
        f.seek(offset)
        signature, machine, count, _, _, _, opt, flags = struct.unpack("<4sHHIIIHH", f.read(24))
        check(signature == b"PE\0\0" and flags & 2 and not flags & 0x2000,
              "Expected an executable PE image, excluding DLLs.")
        check(machine in PE, f"Unsupported PE machine 0x{machine:04x}. Only x86 and x64 use Wine here.")
        arch, magic = PE[machine]
        check(1 <= count <= 96 and opt >= 72 and offset + 24 + opt + 40*count <= size,
              "Invalid PE header or section count.")
        optional = f.read(72)
        check(int.from_bytes(optional[:2], "little") == magic and
              int.from_bytes(optional[68:70], "little") in (2, 3),
              "Expected a Windows GUI or console program, excluding drivers.")
        return arch


def native_hint(path):
    name = path.stem.casefold()
    for key, names in NATIVE.items():
        if re.match(re.escape(key) + r"(?=$|[0-9 _.-])", name):
            return key, next((n for n in names if (SYSTEM/f"{n}.desktop").is_file()), None)
    return None, None


def available():
    routes = []
    if sys.platform == "linux" and platform.machine() in ("aarch64", "arm64"):
        if shutil.which("FEXInterpreter"):
            if os.sysconf("SC_PAGESIZE") == 4096:
                routes.append("fex")
            elif shutil.which("userpages") and "user4k=on" in Path("/proc/cmdline").read_text().split():
                routes.append("userpages")
            if shutil.which("muvm"):
                routes.append("muvm")
    return routes


def describe(path):
    arch = inspect_file(path)
    hint, native = native_hint(path)
    print(f"Header: {arch}. This check does not establish safety, ownership or compatibility.")
    if hint:
        print(f"Filename suggests {hint}. System desktop entry: {native or 'not found'}.")
    if arch == "dmg":
        print("Mac disk image. No extraction or Mac execution. Only an existing Linux equivalent can be linked.")
    elif arch in ("x86", "x86_64"):
        print("Wine route candidates:", ", ".join(available()) or "none detected")
        print("Requires guest Wine at /usr/bin/wine and a configured FEX rootfs. "
              "Wine has access to your files. Only import trusted software.")
        if arch == "x86":
            print("32-bit Windows support in the guest is also required.")
    else:
        print("Native AppImage. The Linux host must support its runtime.")
    return arch, native


def digest(path):
    with regular(path).open("rb") as f:
        result = hashlib.sha256()
        for block in iter(lambda: f.read(1024**2), b""):
            result.update(block)
        return result.hexdigest()


def quoted(arg):
    arg = safe_text(str(arg))
    check("%" not in arg, "Move the script out of a path containing percent signs.")
    return '"' + re.sub(r'["$`\\]', lambda m: '\\' + m[0], arg).replace('\\', '\\\\') + '"'


def desktop(app, folder):
    argv = ("/usr/bin/python3", "-I", "-B", HERE, "run", app["id"])
    icon = app.get("icon") or str(folder/"icon.svg")
    name = safe_text(app["name"]).replace("\\", "\\\\")
    icon = safe_text(icon).replace("\\", "\\\\")
    return ("[Desktop Entry]\nType=Application\nVersion=1.0\n"
            f"Name={name}\nIcon={icon}\nExec={' '.join(map(quoted, argv))}\n"
            "Terminal=false\nCategories=Utility;\n")


def icon_svg(key):
    # Only the sanitized ID and its digest enter SVG. Leave EXE resources untouched.
    color = hashlib.sha256(key.encode()).hexdigest()[:6]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" width="96" height="96">'
            '<rect x="4" y="4" width="88" height="88" rx="22" fill="#192330"/>'
            f'<path d="M8 65 Q48 23 88 65 Q48 98 8 65" fill="#{color}"/>'
            '<circle cx="48" cy="62" r="14" fill="#fff"/><circle cx="48" cy="62" r="8" fill="#18232e"/>'
            f'<text x="48" y="34" text-anchor="middle" fill="#fff" font-family="sans-serif" '
            f'font-size="22" font-weight="bold">{key[:2].upper()}</text></svg>\n')


def write_manifest(folder, app):
    with tempfile.NamedTemporaryFile("w", dir=folder, encoding="utf-8", delete=False) as f:
        json.dump(app, f, indent=2)
        f.write("\n")
    os.replace(f.name, folder/"app.json")


def register(path, name, key, route, setup=False, native=None, icon=None):
    target()
    arch = inspect_file(path)
    check(0 < len(safe_text(name)) <= 80 and name == name.strip(), "Invalid display name.")
    folder, entry = paths(key)
    app = dict(id=key, name=name, native=native, route=route, arch=arch,
               stage="setup" if setup else "ready")
    if route == "native":
        check(native and native_hint(path)[1] == native and shutil.which("gio"),
              "No matching system application or gio.")
        text = (SYSTEM/f"{native}.desktop").read_text(encoding="utf-8")
        theme = re.search(r"^Icon=([A-Za-z0-9_.-]+)$", text, re.M)
        app["icon"] = theme[1] if theme else native
    else:
        check(native is None and arch != "dmg", "No native application selected for this disk image.")
        check((arch == "aarch64" and route == "appimage") or
              (arch in ("x86", "x86_64") and route in available()), "Runtime unavailable.")
        size = path.stat().st_size
        check(size <= LIMIT, "This importer caps local copies at 16 GiB.")
    check(not setup or route in ("userpages", "fex", "muvm"), "Setup mode is only for Windows.")
    if icon:
        with regular(icon).open("rb") as f:
            image = f.read(2 * 1024**2 + 1)
        check(24 <= len(image) <= 2 * 1024**2 and
              image[:16] == b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" and
              all(0 < v <= 1024 for v in struct.unpack(">II", image[16:24])),
              "Choose a trusted PNG up to 1024×1024 and 2 MiB.")
        app["icon"] = str(folder/"icon.png")
    content = desktop(app, folder)
    check(not os.path.lexists(entry), "Launcher already exists. Choose a different ID.")
    entry.parent.mkdir(parents=True, exist_ok=True)
    folder.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    folder.mkdir(mode=0o700)  # Exclusive, including retained data from a detached launcher.
    try:
        if route != "native":
            check(shutil.disk_usage(folder).free >= size + 256*1024**2, "Insufficient disk space.")
            payload = folder/("program.AppImage" if route == "appimage" else "program.exe")
            shutil.copyfile(path, payload)
            payload.chmod(0o700 if route == "appimage" else 0o600)
            check(inspect_file(payload) == arch, "File changed during import.")
            app.update(file=payload.name, sha256=digest(payload))
            if not icon:
                (folder/"icon.svg").write_text(icon_svg(key), encoding="utf-8")
        if icon:
            (folder/"icon.png").write_bytes(image)
        write_manifest(folder, app)
        # Same filesystem, no overwrite, and the menu never sees a partial entry.
        with tempfile.NamedTemporaryFile("w", dir=entry.parent, encoding="utf-8", delete=False) as f:
            f.write(content)
        try:
            os.link(f.name, entry)
        finally:
            os.unlink(f.name)
    except Exception:
        shutil.rmtree(folder)
        raise
    print(f"Registered {key}. Nothing has run. Opening the launcher executes the selected program.")
    if setup:
        print(f"After setup use: eyelinux-import finish {key}")


def load_app(key):
    target()
    folder, entry = paths(key)
    check(not folder.is_symlink(), "Symlinked app directory.")
    app = json.loads(regular(folder/"app.json").read_text(encoding="utf-8"))
    check(app["id"] == key, "Wrong app ID.")
    return app, folder, entry


def inside(root, relative):
    path = root/relative
    check(not Path(relative).is_absolute() and ".." not in Path(relative).parts
          and path.resolve() == root.resolve()/relative, "Path leaves the app or uses a symlink.")
    return regular(path)


def command(app, folder):
    route = app["route"]
    if route == "native":
        native = app["native"]
        check(native in {n for names in NATIVE.values() for n in names}, "Unknown native entry.")
        path = SYSTEM/f"{native}.desktop"
        check(path.is_file() and shutil.which("gio"), "Native app or gio is missing.")
        return ["gio", "launch", str(path)], {}
    payload = inside(folder, app["file"])
    check(inspect_file(payload) == app["arch"] and digest(payload) == app["sha256"],
          "Executable changed since import. Review it before registering again.")
    if route == "appimage":
        check(app["arch"] == "aarch64", "Wrong AppImage architecture.")
        return [str(payload)], {}
    check(app["arch"] in ("x86", "x86_64") and route in available(), "Wine route unavailable.")
    prefix = folder/"prefix"
    check(not prefix.is_symlink(), "Symlinked Wine prefix.")
    env = {"WINEPREFIX": str(prefix), "WINEDEBUG": "-all",
           "WINEDLLOVERRIDES": "winemenubuilder.exe=d"}
    base = ["FEXInterpreter", "/usr/bin/wine", str(payload)]
    if route == "userpages":
        base = ["userpages", "4k", *base]
    elif route == "muvm":
        base = ["muvm", "--emu=fex", *("-e=" + k for k in env), "--", *base]
    return base, env


def run(key, retry):
    app, folder, _ = load_app(key)
    setup = app["stage"] in ("setup", "pending")
    check(app["stage"] == "ready" or setup, "Invalid launch state.")
    if app["stage"] == "pending" and not retry:
        raise ValueError(f"Setup already started. Use finish {key}, or run {key} --retry-setup.")
    argv, env = command(app, folder)
    if setup:
        app["stage"] = "pending"
        write_manifest(folder, app)
    cwd = None if app["native"] else str((folder/app["file"]).parent)
    return subprocess.run(argv, env={**os.environ, **env}, cwd=cwd, check=False).returncode


def finish(key, selected):
    app, folder, _ = load_app(key)
    check(app["stage"] == "pending", "Start setup first.")
    root = folder/"prefix/drive_c"
    check(root.is_dir() and root.resolve() == folder.resolve()/"prefix/drive_c",
          "No local C drive. Check guest Wine and setup.")
    if not selected:
        print("Choose the intended application with --exe 'path relative to drive_c'.")
        for base, dirs, names in os.walk(root):
            if Path(base) == root:
                dirs[:] = [d for d in dirs if d.lower() != "windows"]
            for n in names:
                if n.lower().endswith(".exe"):
                    print(json.dumps(str((Path(base)/n).relative_to(root))))
        return
    payload = inside(root, selected)
    arch = inspect_file(payload)
    check(arch in ("x86", "x86_64"), "Choose a Windows executable inside the prefix.")
    app.update(file=str(payload.relative_to(folder)), sha256=digest(payload), arch=arch, stage="ready")
    write_manifest(folder, app)
    print("The launcher now opens the installed application.")


def detach(key):
    app, folder, entry = load_app(key)
    check(regular(entry).read_text(encoding="utf-8") == desktop(app, folder),
          "Launcher was edited. Leaving it in place.")
    entry.unlink()
    print("Removed only the menu entry. Retained the application and its data.")


def add(args):
    path = args.file
    arch, native = describe(path)
    name = safe_text(args.name or path.stem)
    key = args.id or re.sub("[^a-z0-9]+", "-", name.lower())[:48].strip("-")
    paths(key)
    if args.native or arch == "dmg":
        check(native, "No installed match. Obtain the vendor's native ARM64 Linux version separately.")
        route = "native"
    elif arch == "aarch64":
        route = "appimage"
    else:
        route = args.runtime or next(iter(available()), None)
        check(route in available(), "No eligible runtime. See the FEX and Wine prerequisites.")
    if route != "native":
        native = None
    check(not args.runtime or route == args.runtime, "Conflicting runtime choice.")
    setup = args.setup
    if args.action == "open" and arch in ("x86", "x86_64") and not native:
        choice = input("Is this a setup program or a standalone executable? [setup/portable/cancel] ")
        check(choice in ("setup", "portable"), "Cancelled.")
        setup = choice == "setup"
    print(f"Name: {name} | ID: {key} | Route: {route} | Setup: {setup}")
    if args.action == "open":
        check(input("Type add to register this launcher without running it: ") == "add", "Cancelled.")
    register(path, name, key, route, setup, native, args.icon)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("inspect", help="read file headers only").add_argument("file", type=Path)
    for action, help_text in (("open", "interactive import"), ("add", "register a launcher")):
        p = sub.add_parser(action, help=help_text)
        p.add_argument("file", type=Path)
        p.add_argument("--name")
        p.add_argument("--id")
        p.add_argument("--icon", type=Path, help="owner-supplied trusted PNG")
        p.add_argument("--setup", action="store_true", help="register a Windows installer for a single start")
        p.add_argument("--native", action="store_true", help="use an existing Linux desktop application")
        p.add_argument("--runtime", choices=("userpages", "muvm", "fex"))
    p = sub.add_parser("run", help="execute the registered program as your user")
    p.add_argument("id")
    p.add_argument("--retry-setup", action="store_true")
    p = sub.add_parser("finish", help="list candidates or point the launcher at a Windows installation")
    p.add_argument("id")
    p.add_argument("--exe", help="relative path within this app's C drive")
    sub.add_parser("detach", help="remove only the unchanged launcher").add_argument("id")
    args = parser.parse_args()
    if args.action == "inspect":
        describe(args.file)
    elif args.action in ("open", "add"):
        add(args)
    elif args.action == "run":
        return run(args.id, args.retry_setup)
    elif args.action == "finish":
        finish(args.id, args.exe)
    elif args.action == "detach":
        detach(args.id)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, EOFError, struct.error) as exc:
        print(f"eyelinux-import: {exc}", file=sys.stderr)
        sys.exit(1)
