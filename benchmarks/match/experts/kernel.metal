// SPDX-License-Identifier: MIT
// The same layout and routing as benchmarks/eyelinux/vulkan/expert.comp.
#include <metal_stdlib>
using namespace metal;
#include "layout.h"
constant uint operation [[function_constant(0)]];
constant bool lanes [[function_constant(1)]];

inline float coeff(device const uint *v, uint base, uint index) {
    uint which=v[base+index/2u];
    return as_type<float>(((index&1u) ? which : (which<<16u)) & 0xffff0000u);
}

inline float4 decode4(device const uint *v, uint plane, uint i) {
    uint key=(4u*i)/GROUP;
    float scale=coeff(v,plane+PACKED,key);
    float bias=coeff(v,plane+PACKED+PLANE,key);
    uint4 q=(uint4(v[plane+i])>>uint4(0,8,16,24)) & 255u;
    return float4(q)*scale+bias;
}

inline float4 load4(device const uint *v, uint idx) {
    return as_type<float4>(uint4(v[idx],v[idx+1],v[idx+2],v[idx+3]));
}

inline float2 reduce2(float2 x, threadgroup float2 *temp, uint t,
                      uint lane, uint subgroup, uint groups) {
    if (lanes) {
        float2 subtotal=simd_sum(x);
        if (lane==0) temp[subgroup]=subtotal;
        threadgroup_barrier(mem_flags::mem_threadgroup);
        float2 result=0;
        if (!t) for (uint i=0;i<groups;i++) result+=temp[i];
        return result;
    }
    temp[t]=x;
    for (uint width=GROUP/2u;width;width>>=1u) {
        threadgroup_barrier(mem_flags::mem_threadgroup);
        if (t<width) temp[t]+=temp[t+width];
    }
    if (!t) return temp[0];
    return float2(0);
}

inline float activate(float u, float g) {
    return u*(g/(1.0f+exp(-g)));
}

kernel void expert(device uint *v [[buffer(0)]],
                   uint row [[threadgroup_position_in_grid]],
                   uint index [[thread_position_in_grid]],
                   uint t [[thread_index_in_threadgroup]],
                   uint lane [[thread_index_in_simdgroup]],
                   uint subgroup [[simdgroup_index_in_threadgroup]],
                   uint groups [[simdgroups_per_threadgroup]]) {
    threadgroup float2 temp[GROUP];
    if (operation==OP_WEIGHTED) {
        float value=0;
        for (uint r=0;r<ACTIVE;r++)
            value+=as_type<float>(v[MIX+r])*as_type<float>(v[TMP_D+r*WIDTH+index]);
        v[RESULT+index]=as_type<uint>(value);
        return;
    }
    if (operation==OP_SILU) {
        v[MID+index]=as_type<uint>(activate(as_type<float>(v[TMP_U+index]),
                                            as_type<float>(v[TMP_G+index])));
        return;
    }
    if (operation==OP_DOWN_MIX) {
        float mix=0;
        for (uint r=0;r<ACTIVE;r++) {
            uint start=(v[ROUTE+r]*WIDTH+row)*(HIDDEN/4u);
            float part=0;
            for (uint i=t;i<HIDDEN/4u;i+=GROUP)
                part+=dot(load4(v,MID+r*HIDDEN+4u*i),decode4(v,DOWN,start+i));
            mix+=as_type<float>(v[MIX+r])*part;
        }
        float2 result=reduce2(float2(mix,0),temp,t,lane,subgroup,groups);
        if (!t) v[RESULT+row]=as_type<uint>(result.x);
        return;
    }
    uint cols=operation==OP_DOWN ? HIDDEN : WIDTH;
    uint rows=operation==OP_DOWN ? WIDTH : HIDDEN;
    uint r=row/rows;
    uint start=(v[ROUTE+r]*rows+row%rows)*(cols/4u);
    uint input=operation==OP_DOWN ? MID+r*HIDDEN : INPUT;
    uint plane=operation==OP_DOWN ? DOWN : operation==OP_GATE ? GATE : UP;
    float2 accum=0;
    for (uint i=t;i<cols/4u;i+=GROUP) {
        float4 x=load4(v,input+4u*i);
        accum.x+=dot(x,decode4(v,plane,start+i));
        if (operation==OP_FUSED) accum.y+=dot(x,decode4(v,GATE,start+i));
    }
    float2 result=reduce2(accum,temp,t,lane,subgroup,groups);
    if (!t) {
        if (operation==OP_FUSED) v[MID+row]=as_type<uint>(activate(result.x,result.y));
        else {
            uint dest=operation==OP_DOWN ? TMP_D : operation==OP_GATE ? TMP_G : TMP_U;
            v[dest+row]=as_type<uint>(result.x);
        }
    }
}
