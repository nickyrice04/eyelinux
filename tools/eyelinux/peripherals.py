#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Assemble private J716c inputs under an ignored project directory. Never install or transfer."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tarfile
import tempfile

AVD = "avd-fw-v5-t2.bin"
ALS = "aop-als-cal.bin"
ARCHIVE = "avd-fw-0.1.aurora4-2-aarch64.pkg.tar.xz"
URL = "https://github.com/aurora-silicon/alarm-aurora/releases/download/testing-20261210.1/" + ARCHIVE
PACKAGE_HASH = "d8adeca4c120764611d4b12a62239fec26bb04e30c5d362f3c81d1d6cfb7eba8"
FW_HASH = "585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f"


def calibration(roots):
    items, records = list(roots), []
    while items:
        node = items.pop()
        items.extend(node.get("IORegistryEntryChildren", []))
        if "CalibrationData" in node:
            records.append(node["CalibrationData"])
    if len(records) != 1 or not isinstance(records[0], bytes) or len(records[0]) != 193:
        raise ValueError("expected one J716c calibration of the observed size")
    if len(set(records[0])) == 1:
        raise ValueError("blank calibration")
    return records[0]


def firmware(data):
    if sha256(data).hexdigest() != PACKAGE_HASH:
        raise ValueError("archive differs from the v10 release pin")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as archive:
        item = archive.getmember("usr/lib/firmware/apple/" + AVD)
        if not item.isfile() or item.size != 73728:
            raise ValueError("unexpected archive member")
        blob = archive.extractfile(item).read()
        if sha256(blob).hexdigest() != FW_HASH:
            raise ValueError("wrong firmware")
        return blob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="local copy of " + URL)
    parser.add_argument("--sensor", action="store_true", help="read only this Mac's ALS record")
    parser.add_argument("--stage", action="store_true", help="save private files in build/, never on EFI")
    args = parser.parse_args()
    inputs = {}
    if args.archive:
        with args.archive.open("rb") as stream:
            inputs[AVD] = firmware(stream.read(2**21))
    if args.sensor:
        if sys.platform != "darwin":
            parser.error("collect calibration on the original Mac")
        tree = subprocess.check_output(["/usr/sbin/ioreg", "-r", "-a", "-n", "als", "-l"], timeout=10)
        inputs[ALS] = calibration(plistlib.loads(tree))
    if not inputs:
        parser.error("select --archive or --sensor")
    if args.stage:
        os.umask(0o077)
        root = Path(__file__).resolve().parents[2]
        dest = root / "build" / "eyelinux"
        if dest.resolve() != dest or subprocess.run(
                ["git", "-C", str(root), "check-ignore", "-q", "build/eyelinux/private/" + ALS]
        ).returncode:
            parser.error("need a real ignored project build directory")
        dest.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="private-", dir=dest))
        for name, data in inputs.items():
            with (directory / name).open("xb") as out:
                out.write(data)
        print("Local only:", directory.relative_to(root), file=sys.stderr)
    print(json.dumps({"bytes": {k: len(v) for k, v in inputs.items()}, "staged": args.stage}))


if __name__ == "__main__":
    main()
