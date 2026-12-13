# SPDX-License-Identifier: MIT
"""Verify the locally staged Vulkan module before embedding it in the harness."""
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

SOURCE = Path(__file__).resolve().parent
LAB = SOURCE.parents[2] / "build" / "astra-lab"
PINS = {
    "step.inc": "69aae27ac4499aa9073c95c56a24903d058f311ec077fd71c455af1b6212b77c",
    "chain.comp": "d5a0d670b1b95596c11a1e6ed18662515e2a090c6180dba97561c024aebaf61b",
    "chain.spv": "d65f28d5e41c8c825b0d3671f145cc3045f9816a71bf3393ef305d7867b97374",
}


def checked(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("expected a regular file")
        data = src.read(65537)
    if len(data) > 65536 or hashlib.sha256(data).hexdigest() != PINS[path.name]:
        raise ValueError("wrong hash for " + path.name)
    return data


def stage(src, lab, out):
    if lab.is_symlink() or lab.parent.is_symlink():
        raise ValueError("expected local build/astra-lab")
    checked(src / "chain.comp")
    checked(src / "step.inc")
    data = checked(lab / "chain.spv")
    validator = shutil.which("spirv-val")
    if validator:
        subprocess.run([validator, "--target-env", "vulkan1.1", "-"],
                       timeout=15, input=data, check=True)
    target = out / "chain.spv"
    if target.exists():
        checked(target)
    else:
        with target.open("xb") as dst:
            dst.write(data)


if __name__ == "__main__":
    try:
        stage(SOURCE, LAB, Path(sys.argv[1]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Offline shader unavailable: {error}")
