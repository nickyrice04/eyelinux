#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Sample point-in-time OS residency of pages intersecting the n-gram table."""
import argparse
import ctypes
import json
import mmap
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checkpoint import MANIFEST, SHARDS, inspect


def ranges(table, page):
    # The three fields can share page boundaries. Query each page only once.
    spans = sorted((v["file"], v["start"]//page,
                    (v["start"] + v["data_offsets"][1] - v["data_offsets"][0] + page-1)//page)
                   for k, v in table.items() if k.startswith(SHARDS))
    combined = []
    for name, start, end in spans:
        if combined and name == combined[-1][0] and start <= combined[-1][2]:
            combined[-1][2] = max(combined[-1][2], end)
        else:
            combined.append([name, start, end])
    return combined


def sample(folder):
    if sys.platform not in ("darwin", "linux"):
        raise ValueError("requires macOS or Linux")
    page = mmap.PAGESIZE
    table = inspect(folder)
    mincore = ctypes.CDLL(None, use_errno=True).mincore
    mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_ubyte)]
    mincore.restype = ctypes.c_int
    resident = total = 0
    for name, start, end in ranges(table, page):
        with (folder/name).open("rb") as stream:
            # A private view gives ctypes an address without modifying or faulting in data.
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_COPY) as view:
                offset = page * start
                length = min(len(view), page * end) - offset
                if length <= 0 or (length+page-1)//page != end-start:
                    raise ValueError("invalid lexical extent")
                dest = (ctypes.c_ubyte * (end-start))()
                addr = ctypes.addressof(ctypes.c_ubyte.from_buffer(view, offset))
                if mincore(addr, length, dest) != 0:
                    err = ctypes.get_errno()
                    raise OSError(err, os.strerror(err))
                resident += sum(b & 1 for b in dest)
                total += end-start
    return dict(bench="qwen4-mincore", platform=sys.platform, revision=MANIFEST["revision"],
                page_bytes=page, resident_pages=resident, table_pages=total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(sample(parser.parse_args().folder)))
