// SPDX-License-Identifier: MIT
#include <metal_stdlib>
using namespace metal;
#include "step.inc"
kernel void chain(device uint *data [[buffer(0)]],
                  constant uint4 &p [[buffer(1)]],
                  uint i [[thread_position_in_grid]]) {
    uint base = p.y + p.x*p.z;
    data[base + p.x + i] = next_word(data[base + i], data[base + other_lane(i,p.z)], p.z,p.w);
}
