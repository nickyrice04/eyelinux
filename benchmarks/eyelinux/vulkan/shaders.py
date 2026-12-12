# SPDX-License-Identifier: MIT
"""Verify the offline VM shader set against this checkout before Vulkan loads it."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/eyelinux"))
from headers import PIN as SDK_PIN

# Update these together only after compiling and validating in the ARM VM.
# Neither the files on the transfer volume nor a local manifest select pins.
SOURCES = {
    "benchmarks/eyelinux/routed.comp": "e3bb2c91a13339c524d2fff388901532b4da4fdb8afeb25cbcba9f7c2163a3a2",
    "benchmarks/src/vkcompute.comp": "b2de635f3fe003f6f95cff329bb91e8a3ff4f825df250b304ef9ad0e74f85aa0",
    "benchmarks/eyelinux/vulkan/expert.comp": "558f55c8f4a99805beb4df87d11888b4ba30a5b56cd2f2beb8746ebf4e7740ee",
    "benchmarks/eyelinux/vulkan/layout.h": "2042a489feec7b24ff6425e58e39a34c32925ebb76f01e48cc263ee5790ab246",
}
MODULES = {
    "routed.spv": "945a5b4658a6bb371c3f3d8f235b262f82962445a48e70b85f904976e0ee4649",
    "vkcompute.spv": "9e128eb5eee803d0df5e86fb4f70dc566fc1374c3e2169d1729229a34cbe9314",
    "basic.spv": "d46bfa6796f7463d5084a975aa30870b58929ad68b550186c3aecc40fe165efd",
    "subgroup.spv": "206e298a76aa0485d4308c9de494eba0b2c627d38328de87bd681b4dc679ff9c",
}


def checked(path, digest, limit=1 << 20):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"expected regular file {path.name}")
        data = f.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    return data


def stage(root, out=None):
    bundle = root / "build/astra-lab"
    if bundle.is_symlink() or bundle.parent.is_symlink():
        raise ValueError("expected a local build/astra-lab directory")
    for source, digest in SOURCES.items():
        checked(root / source, digest)
    checked(bundle / "vulkan-headers.tar.gz", SDK_PIN, 3416321)
    modules = {name: checked(bundle / name, digest) for name, digest in MODULES.items()}
    validator = shutil.which("spirv-val")
    if validator:
        for name, data in modules.items():
            flags = ["--target-env", "vulkan1.1"] if name in ("basic.spv", "subgroup.spv") else []
            subprocess.run([validator, *flags, "-"], input=data, check=True, timeout=15)
    if out is not None:
        # Write only the bytes just verified. Never load a mutable transfer path.
        out.mkdir(mode=0o700)
        for name, data in modules.items():
            with (out / name).open("xb") as f:
                f.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--stage", type=Path, metavar="NEW_DIRECTORY")
    args = parser.parse_args()
    try:
        stage(ROOT, args.stage)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"STOP: incomplete or invalid Vulkan fallback: {exc}")
    print("Verified four VM shaders, their sources and SDK header archive.", file=sys.stderr)
