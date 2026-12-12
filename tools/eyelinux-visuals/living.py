#!/usr/bin/env python3
"""Generate a local Omarchy theme in a fresh folder. No install or network."""
import argparse
import colorsys
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
W, H, FPS = 960, 600, 12
RGB = W * H * 3
FF = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-n"]


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name+".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


png = sibling("build")


def palette(frame):
    """Sample the scene. Keep textual colours distinct even for dim, grey artwork."""
    samples = [tuple(frame[i:i+3]) for i in range(0,len(frame),3*311)]
    dark = min(samples, key=sum)
    vivid = max(samples, key=lambda p: max(p)-min(p)+sum(p)/16)
    h, s, v = colorsys.rgb_to_hsv(*(c/255 for c in vivid))
    if s < .12 or v < .2:
        h = .57
    accent = bytes(round(c*255) for c in colorsys.hsv_to_rgb(h,.45,1))
    bg = bytes(min(38,c//2+12) for c in dark)
    fg = bytes.fromhex("e6e8ef")
    colors = [bg, bytes.fromhex("ff838c"),bytes.fromhex("79d5ac"),bytes.fromhex("ffd380"),
              bytes.fromhex("80b9ff"),bytes.fromhex("ca9cff"),bytes.fromhex("6dd4dc"),fg]
    colors += [bytes.fromhex("667493")] + [bytes(c+(255-c)//3 for c in p) for p in colors[1:]]
    theme = dict(accent=accent, background=bg, foreground=fg, cursor=fg,
                 selection_foreground=bg, selection_background=accent)
    theme.update({f"color{i}":v for i,v in enumerate(colors)})
    return "".join(f'{name} = "#{color.hex()}"\n' for name,color in theme.items())


def model_command(prompt, diffusion, vae, t5, seed, output):
    if not (0 < len(prompt.strip()) <= 1500) or any(ord(c)<32 for c in prompt):
        raise ValueError("enter one descriptive sentence")
    if not all(p.is_file() for p in (diffusion,vae,t5)):
        raise ValueError("supply three existing local model files")
    return ["sd-cli", "-M", "vid_gen", "--diffusion-model", str(diffusion.resolve()),
            "--vae", str(vae.resolve()), "--t5xxl", str(t5.resolve()), "-p",
            "A locked tripod shot. "+prompt+". Very subtle back and forth motion. Fixed light.",
            "-n", "text, people, camera movement, zoom, scene cuts, strobing",
            "-W", "832", "-H", "480", "--video-frames", "49", "--fps", "12",
            "--steps", "30", "--sampling-method", "euler", "--cfg-scale", "6",
            "-s", str(seed), "-o", str(output)]


def palindrome(frames):
    if len(frames) < 3:
        raise ValueError("need at least three source frames")
    return [*frames, *frames[-2::-1]]


def decode(path):
    if not path.is_file():
        raise ValueError("video must be a local regular file")
    result = subprocess.run([*FF, "-protocol_whitelist", "file,pipe", "-i", str(path.resolve()),
                             "-map", "0:v:0", "-an", "-sn", "-frames:v", "49",
                             "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                            check=True, stdout=subprocess.PIPE, timeout=120)
    return palindrome([result.stdout[i:i+RGB] for i in range(0,len(result.stdout),RGB)])


def render(frames, target):
    """Write a truecolour, silent APNG for review or encoding. Require an exact seam."""
    if frames[0] != frames[-1] or len(frames) < 4:
        raise ValueError("open loop")
    if all(f == frames[0] for f in frames[1:]):
        raise ValueError("no motion")
    with target.open("xb") as f:
        f.write(png.header(W,H) + png.chunk(b"acTL",struct.pack(">II",len(frames),0)))
        for i, source in enumerate(frames):
            data = png.pixels(W,H,source)
            f.write(png.chunk(b"fcTL",struct.pack(">IIIIIHHBB",max(0,2*i-1),W,H,0,0,1,FPS,0,0)))
            f.write(png.chunk(b"fdAT",struct.pack(">I",2*i)+data) if i else png.chunk(b"IDAT",data))
        f.write(png.chunk(b"IEND"))


def ffmpeg(loop, path, count, tmp):
    # Keep one GOP in the body. Reuse the first compressed sample as the final
    # sync point, since two lossy encodes of one RGB frame need not match.
    body, closing = tmp/"body.mp4", tmp/"close.mp4"
    subprocess.run([*FF,"-ignore_loop","1","-i",str(loop),"-an","-frames:v",str(count-1),
                    "-vf","scale=out_color_matrix=bt709,format=yuv420p","-c:v","libx264",
                    "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
                    "-g",str(count),"-sc_threshold","0","-bf","0","-crf","16",
                    "-r",str(FPS),str(body)],check=True,timeout=180)
    subprocess.run([*FF,"-i",str(body),"-c","copy","-frames:v","1",str(closing)],check=True,timeout=30)
    listing = tmp/"join.txt"
    listing.write_text("file 'body.mp4'\nfile 'close.mp4'\n")
    subprocess.run([*FF,"-f","concat","-safe","1","-i",str(listing),"-c","copy",
                    "-movflags","+faststart",str(path)],check=True,timeout=60)
    # Decode every frame and use the displayed first frame for the still.
    result = subprocess.run([*FF,"-i",str(path),"-an","-fps_mode","passthrough",
                             "-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                            check=True,stdout=subprocess.PIPE,timeout=60)
    return verify(result.stdout, count)


def verify(samples, count):
    head = samples[:RGB]
    if len(samples) != count*RGB or head != samples[-RGB:]:
        raise ValueError("encoded loop failed frame count or seam check")
    if all(head == samples[i:i+RGB] for i in range(RGB,len(samples)-RGB,RGB)):
        raise ValueError("no motion survived encoding")
    return head


def macos(loop, path, count, tmp):
    # Local Apple frameworks can render the sample without installing FFmpeg.
    first = tmp/"still.rgb"
    env = {**os.environ,"TMPDIR":str(tmp),"CLANG_MODULE_CACHE_PATH":str(tmp/"modules")}
    subprocess.run(["swift","-module-cache-path",str(tmp/"modules"),str(HERE/"encode.swift"),
                    str(loop),str(path),str(count),str(first)],check=True,env=env,timeout=180)
    return first.read_bytes()


def generate(args):
    out = args.output.absolute()
    if out.exists() or out.is_symlink():
        raise ValueError("choose a new theme directory")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmpname:
        tmp = Path(tmpname)
        theme = tmp/"theme"
        bg = theme/"backgrounds"
        bg.mkdir(parents=True)
        if args.source == "observatory":
            frames = list(sibling("observatory").night(args.seed))
        else:
            if not shutil.which("ffmpeg"):
                raise ValueError("model and video inputs need FFmpeg with libx264")
            if args.source == "wan":
                source = tmp/"source.avi"
                command = model_command(args.prompt,args.diffusion,args.vae,args.t5,args.seed,source)
                subprocess.run(command,cwd=tmp,check=True,timeout=3600)
            else:
                source = args.video
            frames = decode(source)
        count = len(frames)
        loop = tmp/"review.png"
        render(frames,loop)
        first = frames[0]
        del frames
        movie = bg/"loops"/"0-eyelinux.mp4"
        if not args.preview_only:
            movie.parent.mkdir()
            if shutil.which("ffmpeg"):
                first = ffmpeg(loop,movie,count,tmp)
            elif sys.platform == "darwin":
                first = macos(loop,movie,count,tmp)
            else:
                raise ValueError("H.264 requires FFmpeg with libx264 or macOS with Swift")
        if args.preview_only:
            loop.rename(theme/"motion.png")
        still = png.header(W,H)+png.chunk(b"IDAT",png.pixels(W,H,first))+png.chunk(b"IEND")
        (bg/"0-eyelinux.png").write_bytes(still)
        (theme/"preview.png").write_bytes(still)
        (theme/"colors.toml").write_text(palette(first))
        facts = {"source":args.source,"frames":count,"fps":FPS,"size":[W,H],
                 "mp4_bytes":movie.stat().st_size if movie.is_file() else None,
                 "seam_rgb_sha256":hashlib.sha256(first).hexdigest()}
        theme.rename(out)
        return facts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--seed",type=int,default=17)
    parser.add_argument("--preview-only",action="store_true",help="keep an animated PNG instead of MP4")
    sub = parser.add_subparsers(dest="source",required=True)
    sub.add_parser("observatory",help="procedural moonlit lake sample, no weights")
    sub.add_parser("video",help="trusted local clip").add_argument("video",type=Path)
    wan = sub.add_parser("wan",help="local Wan 2.1 T2V via stable-diffusion.cpp")
    wan.add_argument("prompt")
    for key in ("diffusion","vae","t5"):
        wan.add_argument("--"+key,type=Path,required=True)
    try:
        print(json.dumps(generate(parser.parse_args())))
    except (ValueError,OSError) as e:
        parser.error(str(e))
    except subprocess.SubprocessError:
        parser.error("local renderer failed. No theme published.")


if __name__ == "__main__":
    main()
