// SPDX-License-Identifier: MIT
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "harness.h"
#include "source.h"
#ifndef MATCH_TILES
#define MATCH_TILES 1
#endif

struct Device {
    id<MTLCommandQueue> queue;
    id<MTLComputePipelineState> pipeline;
    id<MTLBuffer> buffer;
};

static Device *open_device(Info *info, bool software, bool queries) {
    if (software || queries) fail("Metal supplies command timestamps automatically");
    static Device d;
    id<MTLDevice> gpu=MTLCreateSystemDefaultDevice();
    if (!gpu || !gpu.hasUnifiedMemory) fail("expected a unified-memory Metal device");
    d.queue=[gpu newCommandQueue];
    NSError *error=nil;
    id<MTLLibrary> lib=[gpu newLibraryWithSource:SHADER_SOURCE options:nil error:&error];
    if (!lib) fail(error.localizedDescription.UTF8String);
    id<MTLFunction> kernel=[lib newFunctionWithName:@"chain"];
    if (!kernel) fail("missing Metal kernel");
    d.pipeline=[gpu newComputePipelineStateWithFunction:kernel error:&error];
    if (!d.pipeline) fail(error.localizedDescription.UTF8String);
    if (d.pipeline.maxTotalThreadsPerThreadgroup<LANES) fail("threadgroup size");
    d.buffer=[gpu newBufferWithLength:MATCH_TILES*allocation(MAX_BYTES/4)
                            options:MTLResourceStorageModeShared | MTLResourceHazardTrackingModeTracked];
    if (!d.queue || !d.buffer) fail("Metal queue or buffer");
    *info=(Info){.backend="metal", .device="unified", .mapping=d.buffer.contents,
                 .timestamps=true};
    return &d;
}

static void close_device(Device *d) {
    d->buffer=nil;
    d->pipeline=nil;
    d->queue=nil;
}

static Timing dispatch_chain(Device *d, enum Mode mode, Params p, unsigned count) {
    @autoreleasepool {
        id<MTLCommandBuffer> buffers[STEPS]={nil};
        const unsigned ncmd=mode==BATCH ? 1 : count;
        const MTLSize groups=MTLSizeMake((p.stride-2*GUARD)/LANES, 1, 1);
        const MTLSize lanes=MTLSizeMake(LANES,1,1);
        Timing t={0};
        const uint64_t cpu=thread_now(), start=now();
        for (unsigned step=0; step<STEPS; ++step) {
            const unsigned index=mode==BATCH ? 0 : step;
            if (!buffers[index]) buffers[index]=[d->queue commandBuffer];
            id<MTLComputeCommandEncoder> e=[buffers[index] computeCommandEncoder];
            if (!e) fail("compute encoder");
            p.step=step;
            [e setComputePipelineState:d->pipeline];
            [e setBuffer:d->buffer offset:0 atIndex:0];
            [e setBytes:&p length:sizeof(p) atIndex:1];
            [e dispatchThreadgroups:groups threadsPerThreadgroup:lanes];
            [e endEncoding];
        }
        t.encode=now()-start;
        for (unsigned i=0; i<ncmd; ++i) {
            uint64_t begin=now();
            [buffers[i] commit];
            t.submit+=now()-begin;
            if (mode==MANY || i+1==ncmd) {
                begin=now();
                [buffers[i] waitUntilCompleted];
                t.wait+=now()-begin;
            }
        }
        t.host=now()-start;
        t.thread=thread_now()-cpu;

        // One serial queue, one hazard-tracked buffer. Check *each* completion
        // before CPU inspection. Retain all command buffers through this loop.
        t.gpu_valid=ncmd!=0;
        for (unsigned i=0; i<ncmd; ++i) {
            if (buffers[i].status!=MTLCommandBufferStatusCompleted)
                fail("incomplete Metal command buffer after drain");
            double first=buffers[i].GPUStartTime, last=buffers[i].GPUEndTime;
            if (!(first>0 && last>=first)) t.gpu_valid=false;
            else t.sum+=(uint64_t)((last-first)*1e9+0.5);
        }
        if (t.gpu_valid) {
            double span=buffers[ncmd-1].GPUEndTime-buffers[0].GPUStartTime;
            if (span>0) t.span=(uint64_t)(span*1e9+0.5);
            else t.gpu_valid=false;
        }
        return t;
    }
}

int main(int argc, char **argv) {
    @autoreleasepool { return execute(argc,argv); }
}
