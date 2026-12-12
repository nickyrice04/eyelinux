# SPDX-License-Identifier: MIT
"""Offline performance study of this Mac's selected images. Only counts leave the lab."""
import argparse
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_lab import CLI, DEST, SAMPLES, regular, require, validate

TOPICS = {
    "submission": rb"submit|commandbuffer|commandqueue|commit|waitfor|dispatch",
    "memory": rb"allocat|memcpy|copyfrom|transfer|upload|flush|synchroniz",
    "inference": rb"matmul|gather|quantiz|encoder|stream|dispatch",
    "idle": rb"idle|powers[tT]ate|residency|workloop|clockgate|frequency|wakeup",
    "display": rb"framebuffer|present|refresh|vblank|brightness|backlight",
}

# Only fixed categories and counts can reach a connected agent. A missing
# name may mean stripped symbols or an indirect call, not absent work.
CALLS = {
    "sync": r"wait|barrier|synchroniz",
    "submission": r"enqueue|submit|dispatch|commit",
    "movement": r"memcpy|memmove|blit|copyfrom|transfer",
    "allocation": r"alloc|dealloc|release|retain",
    "power": r"clockgate|powerstate|idle|wakeup|frequency",
}


def observations(items):
    """Count resolved functions with recognizable calls, not runtime frequencies."""
    counts = dict.fromkeys(CALLS, 0)
    for item in items:
        if not item.get("ok"):
            continue
        body = item.get("pseudo_code", "").partition("{")[2]
        names = re.findall(r"[a-zA-Z_][\w:]*\s*(?=\()", body)
        for group, pattern in CALLS.items():
            if any(re.search(pattern, name, re.I) for name in names):
                counts[group] += 1
    return counts


def candidates(data, topic):
    """Read only section-defined code symbols inside __text. Never execute a target."""
    offset = 32
    text = symbols = None
    count = struct.unpack_from("<I", data, 16)[0]
    require(0 < count <= 4096, "Unexpected Mach-O layout")
    for _ in range(count):
        cmd, size = struct.unpack_from("<II", data, offset)
        require(8 <= size <= len(data)-offset, "Truncated load command")
        if cmd == 25:  # LC_SEGMENT_64
            sections = struct.unpack_from("<I", data, offset+64)[0]
            require(72 + 80*sections <= size, "Incomplete segment")
            for i in range(sections):
                section = offset + 72 + 80*i
                if data[section:section+16].rstrip(b"\0") == b"__text":
                    text = struct.unpack_from("<QQI", data, section+32)
        if cmd == 2:  # LC_SYMTAB
            symbols = struct.unpack_from("<IIII", data, offset+8)
        offset += size
    require(text and text[2]+text[1] <= len(data), "Missing text section")
    hits = {}
    if symbols:
        start, count, strings, length = symbols
        require(start+16*count <= len(data) and strings+length <= len(data), "Invalid symbols")
        pattern = re.compile(TOPICS[topic], re.I)
        for i in range(count):
            index, kind, _, _, addr = struct.unpack_from("<IBBHQ", data, start+16*i)
            if kind & 0xe0 or kind & 0xe != 0xe or not 0 < index < length:
                continue
            if text[0] <= addr < text[0]+text[1] and addr % 4 == 0:
                name = data[strings+index:strings+min(index+512, length)].split(b"\0")[0]
                if pattern.search(name):
                    hits[addr] = name.decode("ascii", "replace")
    return text, hits


def invoke(lab, image, command, params):
    # The sandbox has only a read-only runtime, the verified tool, one inert image
    # and an empty temporary home. No display, host sockets, user folders or network.
    cmd = ["/usr/bin/bwrap", "--unshare-all", "--new-session", "--die-with-parent",
           "--clearenv", "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/bin", "/bin",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--ro-bind", lab/CLI, "/craft",
           "--ro-bind", image, "/source.macho", "--chdir", "/tmp",
           "/craft", "--deep", "--project", "/tmp/local.cany", command,
           "--json", json.dumps(params), "/source.macho"]
    result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=75)
    require(result.returncode == 0, "Offline tool unavailable or refused this image")
    return json.loads(result.stdout)["result"]


def study(lab, sample, topic, offset):
    require(sys.platform == "linux" and os.geteuid() != 0 and os.uname().machine == "aarch64",
            "Run from the regular Linux ARM64 desktop account")
    require(not lab.is_symlink() and not lab.parent.is_symlink() and lab.stat().st_uid == os.getuid()
            and lab.stat().st_mode & 0o077 == 0, "Expected a private lab directory")
    validate(CLI, regular(lab/CLI))
    image = lab / (sample + ".macho")
    raw = regular(image)
    validate(image.name, raw)
    _, names = candidates(raw, topic)
    addresses = sorted(names)[offset:offset+3]
    if not addresses:
        print("No matching code symbols in this window. No policy inferred.")
        return
    requested = [hex(a) for a in addresses]
    result = invoke(lab, image, "native-functions-decompile", {"addresses": requested})
    matched = {int(item["entry"], 0) for item in result["items"]
               if item.get("ok") and item.get("pseudo_code")}
    require(matched and matched.issubset(addresses), "Engine could not resolve the selected functions")
    dest = Path(tempfile.mkdtemp(dir=lab, prefix=f"{sample}-{topic}-"))
    with (dest/"study.json").open("x") as out:
        json.dump(dict(names={hex(a): names[a] for a in addresses}, result=result), out)
    print(f"{sample} {topic}: {len(names)} candidate symbols, {len(matched)}/{len(addresses)} resolved.")
    print("Functions with possible named calls:", json.dumps(observations(result["items"])))
    print("Private result saved under build/astra-lab. Symbol names alone do not establish behavior.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=SAMPLES)
    parser.add_argument("topic", choices=TOPICS)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    if args.offset < 0:
        parser.error("Use a nonnegative offset")
    os.umask(0o077)
    try:
        study(DEST, args.sample, args.topic, args.offset)
    except (OSError, ValueError, KeyError, TypeError, struct.error, subprocess.SubprocessError):
        sys.exit("Offline study unavailable. Check local tools and target support. Keep raw data private.")
