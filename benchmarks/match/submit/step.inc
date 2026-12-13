// SPDX-License-Identifier: MIT
// Shared by C, Metal and GLSL. All math wraps at 32 bits.
uint other_lane(uint i, uint step) {
    return i ^ (32u << step);
}

uint next_word(uint a, uint b, uint step, uint salt) {
    uint t = (a + salt + step) ^ ((b << 11u) | (b >> 21u));
    uint v = t * 0x85ebca6bu;
    return (v >> 13u) ^ v;
}
