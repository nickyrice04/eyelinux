# SPDX-License-Identifier: MIT
"""One-machine, offline transfer. Never put a secret or a raw payload in command arguments."""
import argparse
import getpass
import hashlib
import io
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import unicodedata
import warnings
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_crypto as crypto

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build"
SOURCE = BUILD / "astra-transfer"
DEST = BUILD / "astra-lab"
NAME = "eyelinux-lab-v1.pack"
ESP = Path("/boot/efi")
SAMPLES = ("AGXG17X", "AGXMetalG17X", "AppleDCP", "AppleH16ANEInterface",
           "AppleMobileDispT605X-DCP", "ApplePMGR", "AppleT6050CLPC", "AppleT6050PMGR",
           "IOMobileGraphicsFamily-DCP", "IONVMeFamily", "aned", "libmlx", "powerd",
           "thermalmonitord")
CLI = "craft-anything-cli"
HEADERS = "vulkan-headers.tar.gz"
CRAFT_TAR = "6578e92a0749ddef28a97eac93f7a52d73e8599932b34c9c0a0b0c91a3d0c6a9"
PINS = {
    CLI: "0c9eff46297fa526bb7c7b9cb959fceca47b8605a28128dac91dad4a4938f616",
    HEADERS: "4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e",
    "basic.spv": "d46bfa6796f7463d5084a975aa30870b58929ad68b550186c3aecc40fe165efd",
    "routed.spv": "945a5b4658a6bb371c3f3d8f235b262f82962445a48e70b85f904976e0ee4649",
    "subgroup.spv": "206e298a76aa0485d4308c9de494eba0b2c627d38328de87bd681b4dc679ff9c",
    "vkcompute.spv": "9e128eb5eee803d0df5e86fb4f70dc566fc1374c3e2169d1729229a34cbe9314",
}
NAMES = tuple(name + ".macho" for name in SAMPLES) + tuple(PINS)
MAX_RAW = 96 << 20
MAX_FILE = 32 << 20


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def regular(path, limit=MAX_FILE):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, "Unexpected lab input")
    return path.read_bytes()


def validate(name, data):
    require(0 < len(data) <= MAX_FILE, "Unexpected research file size")
    if name in PINS:
        require(digest(data) == PINS[name], "Tool, headers or shader mismatch")
    else:
        require(name in NAMES and data[:8] == bytes.fromhex("cffaedfe0c000001"),
                "Expected thin ARM64 Mach-O")


def sources():
    inputs = {name+".macho": regular(SOURCE / "source" / (name+".macho")) for name in SAMPLES}
    archive = regular(BUILD / "eyelinux/craft/craft.tar.gz", 80 << 20)
    require(digest(archive) == CRAFT_TAR, "Unexpected Craft Anything archive")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        inputs[CLI] = tar.extractfile("craft-anything-0.7.0-linux-aarch64/bin/"+CLI).read(MAX_FILE+1)
    inputs[HEADERS] = regular(BUILD / "eyelinux" / HEADERS)
    for name in PINS:
        if name.endswith(".spv"):
            inputs[name] = regular(SOURCE / "shaders" / name)
    return inputs


def pack(inputs):
    # Fixed order, no paths, permissions, symlinks, timestamps or arbitrary archive extraction.
    require(inputs.keys() == set(NAMES), "Incorrect file set")
    stream = io.BytesIO()
    for name in NAMES:
        data = inputs[name]
        validate(name, data)
        stream.write(struct.pack(">I", len(data)))
        stream.write(hashlib.sha256(name.encode()+b"\0"+data).digest())
        stream.write(data)
    require(stream.tell() <= MAX_RAW, "Uncompressed payload too large")
    return zlib.compress(stream.getvalue(), level=6)


def unpack(compressed):
    dec = zlib.decompressobj()
    data = dec.decompress(compressed, MAX_RAW+1)
    require(dec.eof and not dec.unused_data and len(data) <= MAX_RAW, "Invalid compressed payload")
    stream = io.BytesIO(data)
    result = {}
    for name in NAMES:
        size = int.from_bytes(stream.read(4), "big")
        expected = stream.read(32)
        require(0 < size <= MAX_FILE, "Invalid record size")
        part = stream.read(size)
        require(len(part) == size and hashlib.sha256(name.encode()+b"\0"+part).digest() == expected,
                "Invalid research record")
        validate(name, part)
        result[name] = part
    require(not stream.read(1), "Extra records")
    return result


def read_phrase(tty, confirm):
    def hidden(label):
        # The two operating systems can compose accented characters differently.
        return unicodedata.normalize("NFC", getpass.getpass(label, stream=tty))

    while True:
        password = hidden("Private transfer passphrase: ")
        if not password.strip() or any(unicodedata.category(c) in ("Cc", "Cs") for c in password):
            print("Enter a nonempty phrase without control characters. Try again.", file=tty, flush=True)
            continue
        if confirm:
            if len(password) < 16:
                print("A longer phrase is recommended. To choose another, press Return at the repeat prompt.",
                      file=tty, flush=True)
            if password != hidden("Repeat transfer passphrase: "):
                print("The entries differ. Start again or press Control+C to stop.", file=tty, flush=True)
                continue
        return password.encode("utf-8")


def prompt(confirm=False):
    require(sys.stdin.isatty() and sys.stderr.isatty(), "Use a local interactive Terminal")
    with open("/dev/tty", "w") as tty, warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return read_phrase(tty, confirm)
        except getpass.GetPassWarning:
            raise ValueError("Hidden input unavailable. Use a local Terminal.") from None


def package():
    target = SOURCE / NAME
    compressed = pack(sources())
    if os.path.lexists(target):
        print("Verify the existing private archive with its transfer passphrase.")
        blob = regular(target, crypto.LIMIT)
        require(unpack(crypto.unseal(blob, prompt())) == unpack(compressed), "Different lab already exists")
    else:
        print("Choose a NEW, unrelated transfer phrase. Several random words totaling 16+ characters are recommended.")
        print("Use it again in Linux. Do not use your login password or send either secret to chat.")
        secret = prompt(confirm=True)
        blob = crypto.seal(compressed, secret)
        require(crypto.unseal(blob, secret) == compressed, "Archive verification failed")
        unpack(compressed)
        with target.open("xb") as output:
            output.write(blob)
        require(regular(target, crypto.LIMIT) == blob, "Archive readback failed")
    print(f"Verified {len(SAMPLES)} research samples and {len(PINS)} support files, {len(blob):,} bytes encrypted.")
    return blob


def install(blob, secret, dest):
    inputs = unpack(crypto.unseal(blob, secret))
    require(not os.path.lexists(dest), "Private workspace already exists")
    require(shutil.disk_usage(dest.parent).free > MAX_RAW + (256 << 20), "Check free space")
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".astra-") as tmp:
        for name, data in inputs.items():
            path = Path(tmp) / name
            with path.open("xb") as f:
                f.write(data)
            path.chmod(0o500 if name == CLI else 0o400)
            require(regular(path) == data, "Local readback failed")
        require(not os.path.lexists(dest), "Destination changed")
        os.rename(tmp, dest)


def receive():
    require(sys.platform == "linux" and os.getuid() != 0 and os.uname().machine == "aarch64",
            "Use the regular Linux desktop account")
    require(os.path.ismount(ESP) and subprocess.check_output(
            ["/usr/bin/findmnt", "-no", "FSTYPE", "--mountpoint", ESP]).strip() == b"vfat",
            "Expected mounted Linux EFI volume")
    require(not BUILD.is_symlink() and not os.path.lexists(DEST), "Check private workspace")
    BUILD.mkdir(mode=0o700, exist_ok=True)
    print("Reading only the encrypted lab file from the existing EFI mount.")
    # Only the fixed file read needs elevation. No paths or secret supplied by the user.
    with subprocess.Popen(["/usr/bin/sudo", "-n", "/usr/bin/head", "-c", str(crypto.LIMIT+1),
                           str(ESP / NAME)], stdout=subprocess.PIPE) as proc:
        blob = proc.stdout.read()
        require(proc.wait() == 0 and 0 < len(blob) <= crypto.LIMIT, "Cannot read private archive")
    install(blob, prompt(), DEST)
    print("Private research files verified under build/astra-lab. EFI unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("receive",))
    parser.parse_args()
    os.umask(0o077)
    try:
        receive()
    except (ValueError, EOFError, OSError, zlib.error, subprocess.SubprocessError) as exc:
        sys.exit(str(exc) if isinstance(exc, ValueError) else "Stopped. Check prerequisites locally.")
