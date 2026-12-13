// SPDX-License-Identifier: MIT
#define BACKEND "metal"
static id<MTLCommandQueue> queue;
static id<MTLBuffer> storage;
static id<MTLComputePipelineState> pipelines[2][OPERATIONS];

static void initialize(int argc,char **argv,int check,int real) {
    (void)argv;(void)check;(void)real;
    if (argc!=3) fail("unexpected Metal arguments");
    id<MTLDevice> device=MTLCreateSystemDefaultDevice();
    if (!device.hasUnifiedMemory || ![device.name containsString:@"Apple M5 Max"])
        fail("expected M5 Max");
    queue=[device newCommandQueue];
    storage=[device newBufferWithLength:4*WORDS options:MTLResourceStorageModeShared];
    data=(uint32_t *)storage.contents;
    if (!data || !queue) fail("Metal allocation");
    MTLCompileOptions *opts=[MTLCompileOptions new];
    opts.mathMode=MTLMathModeSafe;
    NSError *error=nil;
    id<MTLLibrary> library=[device newLibraryWithSource:EXPERT_SOURCE options:opts error:&error];
    if (!library) fail(error.description.UTF8String);
    for (unsigned op=0;op<OPERATIONS;op++) for (unsigned sg=0;sg<=1;sg++) {
        if (sg && !(SG_ALL&(1u<<op))) continue;
        bool lanes=sg!=0;
        MTLFunctionConstantValues *v=[MTLFunctionConstantValues new];
        [v setConstantValue:&op type:MTLDataTypeUInt atIndex:0];
        [v setConstantValue:&lanes type:MTLDataTypeBool atIndex:1];
        id<MTLFunction> f=[library newFunctionWithName:@"expert" constantValues:v error:&error];
        if (!f) fail(error.description.UTF8String);
        id<MTLComputePipelineState> p=[device newComputePipelineStateWithFunction:f error:&error];
        if (!p) fail(error.description.UTF8String);
        if (p.maxTotalThreadsPerThreadgroup<GROUP || GROUP%p.threadExecutionWidth)
            fail("unsupported pipeline width");
        pipelines[sg][op]=p;
    }
}

static Sample execute(const Work *p,int profile) {
    Sample t={0};
    @autoreleasepool {
        id<MTLCommandBuffer> cmds[5]={nil};
        const uint64_t begin=stamp();
        for (unsigned i=0;i<p->count;i++) {
            unsigned k=p->commands==1 ? 0 : i,op=p->ops[i];
            if (!cmds[k]) cmds[k]=[queue commandBuffer];
            id<MTLComputeCommandEncoder> e=[cmds[k] computeCommandEncoder];
            if (!e) fail("Metal encoder");
            [e setComputePipelineState:pipelines[(p->reductions>>op)&1][op]];
            [e setBuffer:storage offset:0 atIndex:0];
            [e dispatchThreadgroups:MTLSizeMake(grid[op],1,1)
               threadsPerThreadgroup:MTLSizeMake(GROUP,1,1)];
            [e endEncoding];
        }
        t.encode=stamp()-begin;
        for (unsigned k=0;k<p->commands;k++) {
            uint64_t a=stamp();
            [cmds[k] commit];
            t.submit+=stamp()-a;
            if (p->waits>1 || k+1==p->commands) {
                a=stamp();
                [cmds[k] waitUntilCompleted];
                t.wait+=stamp()-a;
            }
        }
        t.wall=stamp()-begin;
        double first=INFINITY,last=0;
        for (unsigned k=0;k<p->commands;k++) {
            if (cmds[k].status!=MTLCommandBufferStatusCompleted) fail("incomplete buffer");
            if (!profile) continue;
            double left=cmds[k].GPUStartTime,right=cmds[k].GPUEndTime;
            if (!(right>left && left>0)) fail("timestamps");
            t.sum+=llround((right-left)*1e9);
            first=fmin(first,left);
            last=fmax(last,right);
        }
        if (profile) t.span=llround((last-first)*1e9);
    }
    return t;
}

static void shutdown_backend(void) {
    queue=nil;
    storage=nil;
    for (unsigned i=0;i<OPERATIONS;i++) pipelines[0][i]=pipelines[1][i]=nil;
}
