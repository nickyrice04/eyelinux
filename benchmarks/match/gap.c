// SPDX-License-Identifier: MIT
// Reference: three consecutive chains of equal size after a specified idle period.
// No CPU oracle work between calls. Every stage and guard checked after draining.
#define _GNU_SOURCE
#define main submission_tool_main
#ifdef __APPLE__
#include "submit/metal.m"
#include <mach/mach_time.h>
#else
#include "submit/vulkan.c"
#endif
#undef main
#include <errno.h>
#include <unistd.h>

static const unsigned pause_us[]={0,250,1000,4000,8333,16667,50000};
enum { NPAUSE=sizeof(pause_us)/sizeof(pause_us[0]), METHODS=2, BURST=3 };
static void pause_for(unsigned us) {
    if (!us) return;
    struct timespec delay={0,(long)us*1000};
    while (nanosleep(&delay,&delay)) if (errno!=EINTR) fail("delay failed");
}

static int gaps(int argc,char **argv) {
    bool smoke=argc==2 && !strcmp(argv[1],"--smoke");
    bool software=argc==2 && !strcmp(argv[1],"--software");
    if (!smoke && !software && (argc!=2 || strcmp(argv[1],"--run"))) fail("gap --smoke|--software|--run");
    const unsigned words=software?1024:MAX_BYTES/4;
    const unsigned runs=(smoke||software)?2:36;
    Info info={0}; Device *device=open_device(&info,software,false);
    uint32_t *ref=malloc(allocation(words));
    if (!ref || !info.mapping) fail("no buffer");
    const Params p=make_params(words,67);
    uint32_t check=oracle(ref,words,p,STEPS);
    // Keep input bytes constant but alternate a salt at dispatch. Each stage
    // has to write a new value even within the three-call burst.
    uint32_t *altref=malloc(allocation(words));
    if (!altref) fail("reference allocation");
    memcpy(altref,ref,allocation(words));
    Params other=p;
    other.salt^=0x3a7fe1d3u;
    for (unsigned step=0;step<STEPS;step++) {
        uint32_t *in=altref+p.offset+step*p.stride,*out=in+p.stride;
        for(unsigned j=0;j<words;j++)
            out[j]=next_word(in[j],in[other_lane(j,step)],step,other.salt);
    }
    uint64_t w,r;
    replay(device,info.mapping,ref,words,p,BATCH,STEPS,&w,&r);
    printf("{\"type\":\"meta\",\"backend\":\"%s\",\"fixture\":\"" FIXTURE_SHA256
           "\",\"bytes\":%u,\"check\":%u,\"runs\":%u,\"software\":%s}\n",
           info.backend,words*4,check,runs,software?"true":"false");
    uint64_t previous=now();
    for (unsigned round=0;round<runs;round++) {
        for (unsigned pos=0;pos<NPAUSE;pos++) {
            unsigned idx=(round+(round%2?NPAUSE-1-pos:pos))%NPAUSE;
            for(unsigned alt=0;alt<METHODS;alt++){
                enum Mode mode=(alt+round+pos)%2 ? FINAL:BATCH;
                // One preconditioning chain gives a uniform last operation.
                Timing warm=dispatch_chain(device,BATCH,p,STEPS);
                if (!warm.host) fail("bad precondition");
                previous=now();
                pause_for(pause_us[idx]);
                Timing timings[BURST]; uint64_t gap[BURST];
                for (int i=0;i<BURST;i++) {
                    gap[i]=now()-previous;
                    timings[i]=dispatch_chain(device,mode,i%2?p:other,STEPS);
                    previous=now();
                    // Observe one word per stage without a full CPU memory walk
                    // during the burst. Correctness is covered independently by
                    // submit, which poisons and checks every new allocation.
                    for (unsigned step=1;step<=STEPS;++step) {
                        unsigned j=p.offset+step*p.stride+(i*53u+round*71u+step)%words;
                        if (info.mapping[j]!=(i%2?ref:altref)[j]) fail("stage mismatch");
                    }
                }
                verify(altref,info.mapping,words);
                for(int i=0;i<BURST;i++){
                    const Timing *t=&timings[i];
                    printf("{\"type\":\"chain\",\"round\":%u,\"position\":%u,\"mode\":\"%s\","
                           "\"requested_us\":%u,\"gap_ns\":%" PRIu64 ",\"index\":%d,"
                           "\"host_ns\":%" PRIu64 ",\"thread_ns\":%" PRIu64
                           ",\"encode_ns\":%" PRIu64 ",\"submit_ns\":%" PRIu64
                           ",\"wait_ns\":%" PRIu64,round,pos,modes[mode],pause_us[idx],gap[i],i,
                           t->host,t->thread,t->encode,t->submit,t->wait);
                    if (t->gpu_valid) printf(",\"gpu_sum_ns\":%" PRIu64,t->sum);
                    puts("}");
                }
            }
        }
        fflush(stdout);
    }
    close_device(device); free(ref); free(altref);
    printf("{\"type\":\"complete\",\"chains\":%u}\n",runs*NPAUSE*METHODS*BURST);
    return fflush(stdout) || ferror(stdout);
}
int main(int argc,char **argv){
#ifdef __APPLE__
    @autoreleasepool {return gaps(argc,argv);}
#else
    return gaps(argc,argv);
#endif
}
