#!/usr/bin/env python3
"""Build the Eyelinux boot film to an empty staging directory. No host configuration."""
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
WIDTH, HEIGHT = 480, 270
DEFAULT_FILM = "firstlight"
LAP_PERCENT = 40
FILMS = {
    "firstlight": ("firstlight.c", 201, "First Light",
                   "Light traces Seymour’s outline. A purple galaxy fills it, three eyes form "
                   "from stardust and blink twice, then Eyelinux appears below."),
    "nocturne": ("nocturne.c", 126, "Nocturne",
                 "Seymour’s three glass eyes follow a reflection as the Eyelinux wordmark appears"),
    "stargazer": ("stargazer.c", 156, "Stargazer",
                  "Seymour wakes inside an eye of stars and catches the dot for the i in Eyelinux"),
    "parallax": ("parallax.c", 126, "Parallax",
                 "A silver ribbon turns to reveal Seymour’s three optical lenses"),
    "waddle": ("eyes.c", 216, "One Small Step",
               "Seymour takes a tumble and spells Eyelinux with three sparks of light"),
}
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


def build(out, scale=2, preview=True, film=DEFAULT_FILM):
    source, count, title, description = FILMS[film]
    lap = 65 if film == "firstlight" else 0
    w, h = WIDTH*scale, HEIGHT*scale

    def stage(name, hold=None):
        text = (HERE / name).read_text()
        (out / name if name.endswith(".html") else theme / name).write_text(
            text.replace("@TITLE@", title).replace("@ALT@", description)
            .replace("@LAST@", str(count-1)).replace("@HOLD@", str(hold))
            .replace("@LAP@", str(lap)).replace("@PERCENT@", str(LAP_PERCENT))
            .replace("@FRACTION@", f"{LAP_PERCENT / 100:.2f}")
            .replace("@WIDTH@", str(w)).replace("@HEIGHT@", str(h)))
    if out.is_symlink() or (out.exists() and any(out.iterdir())):
        raise ValueError("stage to a new or empty directory")
    out.mkdir(exist_ok=True, parents=True)
    theme = out / THEME
    theme.mkdir(parents=True)
    stage("eyelinux.plymouth")
    sheet = []
    digests = []
    hashes = set()
    with tempfile.TemporaryDirectory(dir=out) as temp:
        exe = str(Path(temp).resolve() / "eyes")
        subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-O2", "-Wall",
                        "-Wextra", "-Werror", "-std=c99", str(HERE / source),
                        "-o", exe, "-lm"], check=True, env={**os.environ, "TMPDIR": str(Path(temp).resolve())})
        with subprocess.Popen([exe, str(scale), "--png-rows"], stdout=subprocess.PIPE) as process:
            if preview:
                movie = bytearray(header(w, h) + chunk(b"acTL", struct.pack(">II", count, 0)))
            for i in range(count):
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
                    delay = 150 if i == count-1 else 4
                    movie += chunk(b"fcTL", struct.pack(">IIIIIHHBB", max(0,2*i-1),
                                                        w,h,0,0,delay,100,0,0))
                    movie += (chunk(b"fdAT", struct.pack(">I",2*i)+data)
                              if i else chunk(b"IDAT",data))
            if process.stdout.read(1) or process.wait():
                raise ValueError("unexpected frame count or encoder failure")
    if len(hashes) < count-10 or digests[-1][:64] != digests[-2][:64]:
        raise ValueError("unexpectedly static film or moving hold")
    hold = count-1
    while hold and digests[hold-1][:64] == digests[-1][:64]:
        hold -= 1
    stage("eyelinux.script", hold)
    shutil.copyfile(theme / f"frame-{count-1}.png", theme / "hold.png")
    if preview:
        movie_name = title.lower().replace(" ", "-") + ".png"
        (out / movie_name).write_bytes(movie + chunk(b"IEND"))
        (out / "frames.sha256").write_text("".join(digests))
        for start in range(0, count, 60):
            frames = sheet[start:start+60]
            # Pad only the contact sheet. Never lengthen a film to fill the last row.
            frames.extend([[bytes(240*3)] * 135] * (-len(frames) % 6))
            rgb = b"".join(cell[row] for k in range(0,len(frames),6)
                            for row in range(135) for cell in frames[k:k+6])
            tall = 135 * len(frames)//6
            contact = header(1440,tall) + chunk(b"IDAT", pixels(1440,tall,rgb)) + chunk(b"IEND")
            (out / f"sheet-{start}.png").write_bytes(contact)
        stage("preview.html")
        if lap:
            stage("rehearse.html", hold)
    return {"film":film, "frames":count, "unique":len(hashes), "size":[w,h],
            "theme_bytes":sum(p.stat().st_size for p in theme.iterdir())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--scale", type=int, choices=(1,2,3,4), default=2)
    parser.add_argument("--film", choices=FILMS, default=DEFAULT_FILM)
    parser.add_argument("--package-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.scale, not args.package_only, args.film)))
