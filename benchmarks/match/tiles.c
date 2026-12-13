// SPDX-License-Identifier: MIT
// Four independent five-stage chains at a 120 Hz service deadline.
// This is scheduled compute, not a rendered frame or a display measurement.
// Same shader, salts, buffers and lifetime rules on both backends. All
// replays drain before host access, cancellation, pool reset or reuse.
#define _GNU_SOURCE
#define MATCH_TILES 4
#define main submission_tool_main
#ifdef __APPLE__
#include "submit/metal.m"
#include <mach/mach_time.h>
#else
#include "submit/vulkan.c"
#endif
#undef main
#include <errno.h>

enum { TILES=MATCH_TILES, SECONDS=10, FPS=120, TICKS=SECONDS*FPS };
_Static_assert((unsigned)TILES<=(unsigned)STEPS,"one fence and command buffer available per tile");
static const uint64_t second=1000000000ull;
static const char *const variants[]={"serial","drain","packed","resident"};
typedef struct {
    uint64_t wake, response, stage, host, thread, enqueue, wait, encode;
    bool skipped;
} Frame;

static void until(uint64_t target) {
#ifdef __APPLE__
    static mach_timebase_info_data_t tb;
    if (!tb.denom && mach_timebase_info(&tb)!=KERN_SUCCESS) fail("timebase");
    for (;;) {
        uint64_t t=ns(CLOCK_MONOTONIC);
        if (t>=target) return;
        uint64_t ticks=(target-t)*tb.denom/tb.numer;
        kern_return_t r=mach_wait_until(mach_absolute_time()+ticks);
        if (r!=KERN_SUCCESS && r!=KERN_ABORTED) fail("mach wait");
    }
#else
    struct timespec time={(time_t)(target/second),(long)(target%second)};
    int error;
    do error=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&time,NULL); while(error==EINTR);
    if (error) fail("timer");
#endif
}

static Params tile_params(unsigned words,unsigned tile,unsigned parity) {
    Params p=make_params(words,100+tile);
    if (parity) p.salt^=0x3a7fe1d3u;
    return p;
}

// The same immutable input on each trial. Alternating salts make stale
// intermediate results detectable, even when the input copy is removed.
static uint32_t prepare(uint32_t *ref,unsigned words,unsigned tile,unsigned parity) {
    Params p=tile_params(words,tile,parity);
    oracle(ref,words,tile_params(words,tile,0),0);
    uint32_t *in=ref+p.offset;
    uint32_t fingerprint=0;
    for (unsigned step=0;step<STEPS;++step) {
        uint32_t *out=in+p.stride;
        for (unsigned i=0;i<words;++i)
            out[i]=next_word(in[i],in[other_lane(i,step)],step,p.salt);
        fingerprint=(fingerprint*16777619u)^out[step*137u]^out[words-1];
        in=out;
    }
    return fingerprint;
}

static Timing launch(Device *d,enum Mode mode, unsigned words,unsigned parity,unsigned count) {
    if (count>TILES || (mode==BATCH && count!=TILES)) fail("invalid drain prefix");
    const unsigned ncmd=mode==BATCH ? 1 : count;
    const uint32_t extent=(uint32_t)(allocation(words)/sizeof(uint32_t));
    Timing t={0};
#ifdef __APPLE__
    @autoreleasepool {
        id<MTLCommandBuffer> buffers[TILES]={nil};
        uint64_t cpu=thread_now(),begin=now();
        for (unsigned tile=0;tile<TILES;tile++) {
            const unsigned index=mode==BATCH ? 0 : tile;
            if (!buffers[index]) buffers[index]=[d->queue commandBuffer];
            Params p=tile_params(words,tile,parity);
            p.offset+=tile*extent;
            for (unsigned step=0;step<STEPS;++step) {
                p.step=step;
                id<MTLComputeCommandEncoder> e=[buffers[index] computeCommandEncoder];
                if (!e) fail("tile encoder");
                [e setComputePipelineState:d->pipeline];
                [e setBuffer:d->buffer offset:0 atIndex:0];
                [e setBytes:&p length:sizeof(p) atIndex:1];
                [e dispatchThreadgroups:MTLSizeMake(words/LANES,1,1)
                   threadsPerThreadgroup:MTLSizeMake(LANES,1,1)];
                [e endEncoding];
            }
        }
        t.encode=now()-begin;
        for (unsigned i=0;i<ncmd;++i) {
            uint64_t submit=now();
            [buffers[i] commit];
            t.submit+=now()-submit;
            if (mode==MANY || i+1==ncmd) {
                uint64_t wait=now();
                [buffers[i] waitUntilCompleted];
                t.wait+=now()-wait;
            }
        }
        t.host=now()-begin;
        t.thread=thread_now()-cpu;
        for (unsigned i=0;i<ncmd;++i)
            if (buffers[i].status!=MTLCommandBufferStatusCompleted) fail("incomplete command");
    }
#else
    uint64_t cpu=thread_now(),begin=now();
    VK(vkResetCommandPool(d->logical,d->pool,0));
    if (ncmd) VK(vkResetFences(d->logical,ncmd,d->fence));
    const VkCommandBufferBeginInfo fresh={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    for (unsigned tile=0;tile<TILES;tile++) {
        const unsigned index=mode==BATCH ? 0 : tile;
        VkCommandBuffer cb=d->cmd[index];
        if (mode!=BATCH || tile==0) VK(vkBeginCommandBuffer(cb,&fresh));
        Params p=tile_params(words,tile,parity);
        p.offset+=tile*extent;
        vkCmdBindPipeline(cb,VK_PIPELINE_BIND_POINT_COMPUTE,d->kernel);
        vkCmdBindDescriptorSets(cb,VK_PIPELINE_BIND_POINT_COMPUTE,d->layout,0,1,&d->set,0,NULL);
        for (unsigned step=0;step<STEPS;++step) {
            p.step=step;
            vkCmdPushConstants(cb,d->layout,VK_SHADER_STAGE_COMPUTE_BIT,0,sizeof(p),&p);
            vkCmdDispatch(cb,words/LANES,1,1);
            // Exact output span. No data dependency between separate tiles.
            const VkBufferMemoryBarrier writes={
                .sType=VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
                .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,
                .dstAccessMask=VK_ACCESS_HOST_READ_BIT | VK_ACCESS_SHADER_READ_BIT,
                .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.buffer=d->buffer,
                .offset=(p.offset+(step+1)*p.stride)*sizeof(uint32_t),.size=words*sizeof(uint32_t)};
            vkCmdPipelineBarrier(cb,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                 VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_HOST_BIT,
                 0,0,NULL,1,&writes,0,NULL);
        }
        if (mode!=BATCH || tile+1==TILES) VK(vkEndCommandBuffer(cb));
    }
    t.encode=now()-begin;
    for (unsigned i=0;i<ncmd;++i) {
        const VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
            .commandBufferCount=1,.pCommandBuffers=d->cmd+i};
        uint64_t started=now();
        VkResult r=vkQueueSubmit(d->queue,1,&submit,d->fence[i]);
        t.submit+=now()-started;
        if (r!=VK_SUCCESS) {
            if (r!=VK_ERROR_DEVICE_LOST) drain(d,0,i);
            fail("tile submission");
        }
        if (mode==MANY || i+1==ncmd) {
            started=now();
            if (mode==MANY) drain(d,i,1);
            else drain(d,0,ncmd);
            t.wait+=now()-started;
        }
    }
    t.host=now()-begin;
    t.thread=thread_now()-cpu;
    for (unsigned i=0;i<ncmd;++i) VK(vkGetFenceStatus(d->logical,d->fence[i]));
#endif
    return t;
}

static void gate(const char *command) {
    char buf[32];
    if (!fgets(buf,sizeof buf,stdin) || strcmp(buf,command)) fail("gate");
}

static int run_tiles(int argc,char **argv) {
    bool software=argc==2 && !strcmp(argv[1],"--software");
    bool smoke=software || (argc==2 && !strcmp(argv[1],"--smoke"));
    unsigned variant=0;
    if (!smoke) {
        if (argc!=3 || strcmp(argv[2],"--gate")) fail("tiles serial|drain|packed|resident --gate");
        while (variant<4 && strcmp(argv[1],variants[variant])) variant++;
        if (variant>=4) fail("variant");
    }
    const enum Mode mode=variant==0 ? MANY : variant==1 ? FINAL : BATCH;
    const unsigned words=software ? 1024 : MAX_BYTES/4;
    const size_t extent=allocation(words)/sizeof(uint32_t);
    Info info={0};
    Device *d=open_device(&info,software,false);
    uint32_t *ref[2][TILES], *map[TILES];
    uint32_t check=0;
    for (unsigned tile=0;tile<TILES;tile++) {
        map[tile]=info.mapping+tile*extent;
        for(unsigned v=0;v<2;v++) {
            ref[v][tile]=malloc(allocation(words));
            if (!ref[v][tile]) fail("oracle allocation");
            check=check*16777619u ^ prepare(ref[v][tile],words,tile,v);
        }
    }
    uint32_t *empty=malloc(allocation(words));
    if (!empty) fail("empty tile allocation");
    // Submit only a prefix of the recorded commands. After draining, unused
    // ranges must still be poisoned. Then reuse all four ranges immediately.
    for (unsigned n=0;n<=TILES;++n) {
        for (unsigned k=0;k<TILES;k++)
            oracle(map[k],words,tile_params(words,k,0),0);
        launch(d,FINAL,words,0,n);
        for (unsigned k=0;k<TILES;k++) {
            if (k>=n) oracle(empty,words,tile_params(words,k,0),0);
            verify(k<n ? ref[0][k] : empty,map[k],words);
        }
    }
    free(empty);
    for (unsigned i=0;i<3;++i) {
        const unsigned v=(i+1)%2;
        launch(d,(enum Mode)i,words,v,TILES);
        for (unsigned k=0;k<TILES;k++) verify(ref[v][k],map[k],words);
    }
    printf("{\"event\":\"%s\",\"version\":1,\"backend\":\"%s\",\"software\":%s,"
           "\"fixture\":\"" FIXTURE_SHA256 "\",\"tile_bytes\":%u,\"check\":%u,"
           "\"prefixes\":5,\"variant\":\"%s\"}\n",smoke?"smoke":"ready",info.backend,
           software?"true":"false",words*4,check,smoke?"all":variants[variant]);
    fflush(stdout);
    if (!smoke) {
        Frame stats[TICKS]={0};
        gate("go\n");
        const uint64_t start=ns(CLOCK_MONOTONIC);
        puts("{\"event\":\"start\"}");fflush(stdout);
        unsigned served=0,late=0;
        for (unsigned i=0;i<TICKS;++i) {
            uint64_t target=start+i*second/FPS, due=start+(i+1)*second/FPS;
            until(target);
            uint64_t awake=ns(CLOCK_MONOTONIC);
            Frame *f=stats+i;
            f->wake=awake-target;
            if (awake>=due) { f->skipped=true;continue; }
            uint64_t cpu=thread_now();
            unsigned v=served%2;
            if (variant!=3) {
                for (unsigned k=0;k<TILES;++k)
                    memcpy(map[k]+GUARD,ref[v][k]+GUARD,words*sizeof(uint32_t));
            }
            f->stage=ns(CLOCK_MONOTONIC)-awake;
            Timing t=launch(d,mode,words,v,TILES);
            f->host=t.host; f->enqueue=t.submit; f->encode=t.encode; f->wait=t.wait;
            for (unsigned k=0;k<TILES;k++)
                for(unsigned j=1;j<=STEPS;++j) {
                    size_t base=j*(words+2*GUARD)+GUARD;
                    size_t at=base+(i*73u+j*191u+k)%words;
                    if (map[k][at]!=ref[v][k][at] || map[k][base-1]!=ref[v][k][base-1] ||
                        map[k][base+words]!=ref[v][k][base+words]) fail("stale tile or guard");
                }
            f->thread=thread_now()-cpu;
            uint64_t done=ns(CLOCK_MONOTONIC);
            f->response=done-target;
            if (done>due) late++;
            served++;
        }
        until(start+SECONDS*second);
        uint64_t elapsed=ns(CLOCK_MONOTONIC)-start;
        puts("{\"event\":\"end\"}");fflush(stdout);
        gate("done\n");
        if (!served) fail("empty run");
        for (unsigned k=0;k<TILES;k++) verify(ref[(served-1)%2][k],map[k],words);
        for (unsigned i=0;i<TICKS;++i) {
            Frame *f=stats+i;
            printf("{\"i\":%u,\"skipped\":%s,\"wake\":%" PRIu64 ",\"response\":%" PRIu64
                   ",\"stage\":%" PRIu64 ",\"gpu_host\":%" PRIu64 ",\"thread\":%" PRIu64
                   ",\"encode\":%" PRIu64 ",\"submit\":%" PRIu64 ",\"wait\":%" PRIu64 "}\n",
                   i,f->skipped?"true":"false",f->wake,f->response,f->stage,f->host,
                   f->thread,f->encode,f->enqueue,f->wait);
        }
        printf("{\"event\":\"complete\",\"serviced\":%u,\"late\":%u,\"elapsed_ns\":%" PRIu64 "}\n",
               served,late,elapsed);
        fflush(stdout);
    }
    close_device(d);
    for (unsigned k=0;k<TILES;k++) for(unsigned v=0;v<2;v++) free(ref[v][k]);
    return ferror(stdout)!=0;
}

#ifndef MATCH_LINK
int main(int argc,char **argv) {
#ifdef __APPLE__
    @autoreleasepool { return run_tiles(argc,argv); }
#else
    return run_tiles(argc,argv);
#endif
}
#endif
