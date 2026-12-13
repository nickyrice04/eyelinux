#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build one local CPython extension with the caller's interpreter. No install."""
from pathlib import Path
import os
import subprocess
import sys
import sysconfig
import tempfile

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.implementation.name != "cpython":
        raise SystemExit("usage: python3 -I -B build.py PRIVATE_BUILD_DIR (CPython)")
    root = Path(sys.argv[1]).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = root / ("eye_gather" + sysconfig.get_config_var("EXT_SUFFIX"))
    linker = ["-bundle", "-undefined", "dynamic_lookup"] if sys.platform == "darwin" else ["-shared"]
    with tempfile.TemporaryDirectory(dir=root) as temp:
        subprocess.run(["cc", "-std=c11", "-O3", "-fPIC", "-pthread", "-Wall", "-Wextra", "-Werror",
                        "-I" + sysconfig.get_path("include"), *linker,
                        str(Path(__file__).with_name("eye_gather.c")), "-o", temp + "/module"],
                       check=True, env={**os.environ, "TMPDIR": temp, "CLANG_MODULE_CACHE_PATH": temp})
        os.replace(temp + "/module", target)
