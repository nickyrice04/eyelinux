# SPDX-License-Identifier: MIT
"""A bounded local envelope for the Linux performance files. Uses system OpenSSL EVP."""
import ctypes as c
import hashlib
import os
import sys

MAGIC = b'EYELAB01'
LIMIT = 64 << 20
HEADER = len(MAGIC) + 16 + 12
TAG = 16


def check(condition):
    if not condition:
        raise ValueError("Cannot authenticate the research archive. Check the passphrase and file.")


def cipher(payload, key, nonce, tag=None):
    """AES-256-GCM. OpenSSL authenticates before this function releases plaintext."""
    check(len(key) == 32 and len(nonce) == 12 and len(payload) <= LIMIT)
    check(tag is None or len(tag) == TAG)
    lib = c.CDLL('/opt/homebrew/opt/openssl@3/lib/libcrypto.3.dylib' if sys.platform == 'darwin'
                 else '/usr/lib/libcrypto.so.3')
    ptr, integer = c.c_void_p, c.c_int

    def bind(name, result, *args):
        func = getattr(lib, name)
        func.argtypes, func.restype = args, result
        return func

    new = bind('EVP_CIPHER_CTX_new', ptr)
    free = bind('EVP_CIPHER_CTX_free', None, ptr)
    aes = bind('EVP_aes_256_gcm', ptr)
    init = bind('EVP_CipherInit_ex', integer, ptr, ptr, ptr, ptr, ptr, integer)
    update = bind('EVP_CipherUpdate', integer, ptr, ptr, ptr, ptr, integer)
    final = bind('EVP_CipherFinal_ex', integer, ptr, ptr, ptr)
    ctrl = bind('EVP_CIPHER_CTX_ctrl', integer, ptr, integer, integer, ptr)
    ctx = new()
    check(ctx)
    try:
        check(init(ctx, aes(), None, key, nonce, int(tag is None)) == 1)
        n = integer()
        out = c.create_string_buffer(len(payload) + 16)
        check(update(ctx, out, c.byref(n), payload, len(payload)) == 1 and n.value == len(payload))
        if tag is not None:
            check(ctrl(ctx, 0x11, TAG, tag) == 1)  # EVP_CTRL_AEAD_SET_TAG
        check(final(ctx, c.byref(out, len(payload)), c.byref(n)) == 1 and n.value == 0)
        if tag is None:
            result = c.create_string_buffer(TAG)
            check(ctrl(ctx, 0x10, TAG, result) == 1)  # EVP_CTRL_AEAD_GET_TAG
            return out[:len(payload)] + result.raw
        return out[:len(payload)]
    finally:
        free(ctx)


def derive(secret, salt):
    # Domain-separate the file version. Fresh salt and nonce for each archive.
    return hashlib.scrypt(secret, salt=MAGIC+salt, n=131072, r=8, p=1,
                          maxmem=256 << 20, dklen=32)


def seal(data, secret):
    check(len(data) + HEADER + TAG <= LIMIT and secret)
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + cipher(data, derive(secret, salt), nonce)


def unseal(blob, secret):
    check(HEADER+TAG < len(blob) <= LIMIT and blob.startswith(MAGIC) and secret)
    return cipher(blob[HEADER:-TAG], derive(secret, blob[len(MAGIC):HEADER-12]),
                  blob[HEADER-12:HEADER], blob[-TAG:])
