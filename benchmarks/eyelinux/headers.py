#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract only plain C headers from the Vulkan-Headers archive pinned by the project."""
import hashlib
import io
from pathlib import Path
import re
import sys
import tarfile

PIN = "4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e"
BASE = "Vulkan-Headers-vulkan-sdk-1.4.363.0/include/"


def unpack(archive, out):
    with archive.open("rb") as f:
        data = f.read(3416322)
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("wrong SDK archive")
    out.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as files:
        for member in files:
            path = member.name.removeprefix(BASE)
            if not member.name.startswith(BASE) or not member.isfile():
                continue
            if not re.fullmatch(r"(?:vulkan/(?:vulkan|vulkan_core|vk_platform)|vk_video/[a-z0-9_]+)\.h", path):
                continue
            target = out / path
            target.parent.mkdir(exist_ok=True)
            with target.open("xb") as f:
                f.write(files.extractfile(member).read())
    if not (out / "vulkan/vulkan.h").is_file():
        raise ValueError("missing header")


if __name__ == "__main__":
    unpack(Path(sys.argv[1]), Path(sys.argv[2]))
