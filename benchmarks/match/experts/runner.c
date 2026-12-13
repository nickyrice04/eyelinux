// SPDX-License-Identifier: MIT
// Fresh command recording on both APIs. A single ordinary process owns all buffers.
#ifdef __APPLE__
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "../../eyelinux/vulkan/reference.h"
#include "source.h"
#else
// Reuse the existing Linux device selection, shader specialization and FP64 oracle.
#define main existing_replay_main
#include "../../eyelinux/vulkan/replay.c"
#undef main
#endif
#include <time.h>
#include <inttypes.h>
#include <unistd.h>
#include <sys/stat.h>
enum { NPLAN=8, SAMPLES=32, TIMED_QUERIES=8 };
typedef struct {
    const char *name;
    unsigned count,commands,waits,reductions;
    unsigned ops[5];
} Work;
#define FIVE  {OP_UP,OP_GATE,OP_SILU,OP_DOWN,OP_WEIGHTED}
#define THREE {OP_FUSED,OP_DOWN,OP_WEIGHTED}
#define TWO   {OP_FUSED,OP_DOWN_MIX}
#define SG_UP (1u<<OP_FUSED)
#define SG_ALL (SG_UP|(1u<<OP_DOWN)|(1u<<OP_DOWN_MIX))
static const Work plans[NPLAN]={
    {"separate",5,5,5,0,FIVE},
    {"drain",5,5,1,0,FIVE},
    {"recorded",5,1,1,0,FIVE},
    {"fused",3,1,1,0,THREE},
    {"down-mix",2,1,1,0,TWO},
    {"up-simd",3,1,1,SG_UP,THREE},
    {"fused-simd",3,1,1,SG_ALL,THREE},
    {"down-mix-simd",2,1,1,SG_ALL,TWO},
};
static const unsigned grid[OPERATIONS]={
    [OP_UP]=ACTIVE*HIDDEN,[OP_GATE]=ACTIVE*HIDDEN,[OP_SILU]=ACTIVE*HIDDEN/GROUP,
    [OP_DOWN]=ACTIVE*WIDTH,[OP_WEIGHTED]=WIDTH/GROUP,[OP_FUSED]=ACTIVE*HIDDEN,
    [OP_DOWN_MIX]=WIDTH
};
static uint64_t stamp(void) {
    struct timespec value;
#ifdef __APPLE__
    if (clock_gettime(CLOCK_UPTIME_RAW,&value)) fail("uptime");
#else
    if (clock_gettime(CLOCK_MONOTONIC,&value)) fail("clock");
#endif
    return (uint64_t)value.tv_sec*1000000000ull+(uint64_t)value.tv_nsec;
}

typedef struct { uint64_t encode,submit,wait,wall,span,sum; } Sample;
static uint32_t *data;
#ifdef __APPLE__
#include "metal.h"
#else
#include "vulkan.h"
#endif

static int run(int argc,char **argv) {
    const int check=argc>=2 && !strcmp(argv[1],"--check");
    const int real=argc>=3 && !strcmp(argv[2],"oq8e");
    if (getuid()==0 || argc<3 || (!check && strcmp(argv[1],"--run")) ||
        (!real && strcmp(argv[2],"fixture"))) fail("expected ordinary user --check|--run fixture|oq8e");
    if (real) {
        struct stat st;
        if (fstat(STDIN_FILENO,&st) || !S_ISFIFO(st.st_mode)) fail("model weights require a private pipe");
    }
    if (sizeof(float)!=4 || !(*(uint8_t *)&(uint32_t){1})) fail("little endian FP32 required");
    initialize(argc,argv,check,real);
    weights(data,real);
    // All variants must pass both inputs. Compare the five-stage control bits
    // within the same API. Fusion may change rounding so keep the FP64 gate.
    struct Reference *ref=malloc(sizeof(*ref));
    if (!ref) fail("reference allocation");
    uint32_t baseline[WIDTH];
    struct Error error[NPLAN]={0};
    Sample observations[SAMPLES+TIMED_QUERIES][NPLAN]={0};
    const unsigned rotation[NPLAN]={0,1,7,2,6,3,5,4};
    unsigned rounds=check ? 2 : 2+SAMPLES+TIMED_QUERIES;
    for (unsigned r=0;r<rounds;r++) {
        if (r<2) {
            set_input(data,r);
            reference(data,ref);
        }
        for (unsigned pos=0;pos<NPLAN;pos++) {
            unsigned i=r<2 ? pos : (rotation[pos]+r-2)%NPLAN;
            const Work *p=plans+i;
            memset(data+TMP_U,0xff,4*(WORDS-TMP_U));
            int profile=check ? r==1 : r>=2+SAMPLES;
            Sample result=execute(p,profile);
            verify(data,ref,p->count!=5,p->count==2,error+i);
            if (r<2 && !i) memcpy(baseline,data+RESULT,sizeof(baseline));
            if (p->count==5 && memcmp(baseline,data+RESULT,sizeof(baseline)))
                fail("control bytes changed");
            if (r>=2) observations[r-2][i]=result;
        }
    }
    free(ref);
    shutdown_backend();
    puts("{\"type\":\"expert\",\"protocol\":1,\"backend\":\"" BACKEND "\","
         "\"fixture\":\"" EXPERT_FIXTURE "\"}");
    for (unsigned i=0;i<NPLAN;i++) {
        const Work *p=plans+i;
        printf("{\"type\":\"correct\",\"name\":\"%s\",\"dispatches\":%u,"
               "\"submits\":%u,\"waits\":%u,\"rel_l2\":%.10g,\"peak\":%.10g}\n",
               p->name,p->count,p->commands,p->waits,error[i].rel_l2,error[i].peak);
    }
    if (!check) for (unsigned r=0;r<SAMPLES+TIMED_QUERIES;r++) {
        for (unsigned pos=0;pos<NPLAN;pos++) {
            unsigned i=(rotation[pos]+r)%NPLAN;
            Sample s=observations[r][i];
            printf("{\"type\":\"timing\",\"name\":\"%s\",\"round\":%u,\"encode\":%" PRIu64
                   ",\"submit\":%" PRIu64 ",\"wait\":%" PRIu64 ",\"wall\":%" PRIu64
                   ",\"span\":%" PRIu64 ",\"sum\":%" PRIu64 "}\n",
                   plans[i].name,r,s.encode,s.submit,s.wait,s.wall,s.span,s.sum);
        }
    }
    printf("{\"type\":\"complete\",\"source\":\"%s\",\"inputs\":2,\"measured\":%u,\"profiled\":%u}\n",
           real?"oq8e":"fixture",check?0:NPLAN*SAMPLES,check?0:NPLAN*TIMED_QUERIES);
    return fflush(stdout) || ferror(stdout);
}

int main(int argc,char **argv) {
#ifdef __APPLE__
    @autoreleasepool { return run(argc,argv); }
#else
    return run(argc,argv);
#endif
}
