#!/usr/bin/env python3
"""Build One Small Step to an empty staging directory. No host configuration."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT, COUNT = 480, 270, 216
THEME = Path("usr/share/plymouth/themes/eyelinux")
PNG = b"\x89PNG\r\n\x1a\n"


def chunk(kind, data=b""):
    return (struct.pack(">I", len(data)) + kind + data +
            struct.pack(">I", zlib.crc32(kind + data)))


def header(w, h):
    return PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))


def pixels(w, h, rgb):
    if len(rgb) != w * h * 3:
        raise ValueError("wrong RGB frame size")
    rows = b"".join(b"\0" + rgb[i:i+3*w] for i in range(0, len(rgb), 3*w))
    return zlib.compress(rows, 6)


def miniature(w, h, rgb):
    # Nearest sample for the contact sheet only.
    stride = w // 240
    return [b"".join(rgb[3*i:3*i+3] for i in range(row*w, (row+1)*w, stride))
            for row in range(0, h, stride)]


def check(index, w, h, rgb):
    if len(rgb) != w*h*3 or (index > 0) != bool(rgb.strip(b"\0")):
        raise ValueError(f"blank, short or unexpected initial frame at {index}")
    if (rgb[:w*3].strip(b"\0") or rgb[-w*3:].strip(b"\0") or
            any(rgb[j::3*w].strip(b"\0") for j in (0,1,2,3*w-3,3*w-2,3*w-1))):
        raise ValueError(f"cropped artwork at {index}")


def build(out, scale=2, preview=True):
    if out.is_symlink() or (out.exists() and any(out.iterdir())):
        raise ValueError("stage to a new or empty directory")
    out.mkdir(exist_ok=True, parents=True)
    theme = out / THEME
    theme.mkdir(parents=True)
    for name in ("eyelinux.script", "eyelinux.plymouth"):
        shutil.copyfile(HERE / name, theme / name)
    w, h = WIDTH*scale, HEIGHT*scale
    sheet = []
    digests = []
    hashes = set()
    with tempfile.TemporaryDirectory(dir=out) as temp:
        exe = str(Path(temp).resolve() / "eyes")
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-O2", "-Wall",
                        "-Wextra", "-Werror", "-std=c99", str(HERE / "eyes.c"),
                        "-o", exe, "-lm"], check=True, env={**os.environ, "TMPDIR": str(Path(temp).resolve())})
        with subprocess.Popen([exe, str(scale), "--png-rows"], stdout=subprocess.PIPE) as process:
            if preview:
                movie = bytearray(header(w, h) + chunk(b"acTL", struct.pack(">II", COUNT, 0)))
            for i in range(COUNT):
                rgb = process.stdout.read(w*h*3)
                check(i, w, h, rgb)
                rows = process.stdout.read((w*3+1)*h)
                if len(rows) != (w*3+1)*h or rows[::w*3+1] != b"\4"*h:
                    raise ValueError(f"bad filtered rows at frame {i}")
                data = zlib.compress(rows, 6)
                path = theme / f"frame-{i}.png"
                png = header(w,h) + chunk(b"IDAT",data) + chunk(b"IEND")
                path.write_bytes(png)
                digest = hashlib.sha256(png).hexdigest()
                hashes.add(digest)
                digests.append(f"{digest}  {path.relative_to(out)}\n")
                if preview:
                    sheet.append(miniature(w,h,rgb))
                    # 25 fps. The browser preview holds the last pose before replaying.
                    delay = 150 if i == COUNT-1 else 4
                    movie += chunk(b"fcTL", struct.pack(">IIIIIHHBB", max(0,2*i-1),
                                                        w,h,0,0,delay,100,0,0))
                    movie += (chunk(b"fdAT", struct.pack(">I",2*i)+data)
                              if i else chunk(b"IDAT",data))
            if process.stdout.read(1) or process.wait():
                raise ValueError("unexpected frame count or encoder failure")
    if len(hashes) < 205 or digests[-1][:64] != digests[-2][:64]:
        raise ValueError("unexpectedly static film or moving hold")
    if preview:
        (out / "one-small-step.png").write_bytes(movie + chunk(b"IEND"))
        (out / "frames.sha256").write_text("".join(digests))
        for start in range(0, COUNT, 60):
            frames = sheet[start:start+60]
            rgb = b"".join(cell[row] for k in range(0,len(frames),6)
                            for row in range(135) for cell in frames[k:k+6])
            tall = 135 * len(frames)//6
            contact = header(1440,tall) + chunk(b"IDAT", pixels(1440,tall,rgb)) + chunk(b"IEND")
            (out / f"sheet-{start}.png").write_bytes(contact)
        shutil.copyfile(HERE / "preview.html", out / "preview.html")
    return {"frames":COUNT, "unique":len(hashes), "size":[w,h],
            "theme_bytes":sum(p.stat().st_size for p in theme.iterdir())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--scale", type=int, choices=(1,2,3,4), default=2)
    parser.add_argument("--package-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.scale, not args.package_only)))
