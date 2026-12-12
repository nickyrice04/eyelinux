# SPDX-License-Identifier: MIT
"""The first image for the trial copy of Aura Stage 2."""


def logo_record():
    """Match Focus frame zero, using Aura's optional first payload record.

    Aura draws these uncompressed RGBA squares at the panel center. The
    complete record precedes the first boot line, with no separator.
    """
    pixel = b'\x00\x00\x00\xff'
    return b'aura_logo_256128' + pixel * (256 * 256 + 128 * 128)
