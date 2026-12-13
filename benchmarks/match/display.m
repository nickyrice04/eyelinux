// SPDX-License-Identifier: MIT
// Per-process Core Animation callback timing on the internal panel.
// No windows, pixels, capture or screen configuration. No presentation claims.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#define MATCH_LINK 1
#include "tiles.c"

enum { CAPACITY=2048, WORDS=MAX_BYTES/4, PASSIVE=4 };
typedef struct {
    double stamp,target,begin,end;
} Tick;

@interface Recorder : NSObject {
@public
    unsigned kind,count;
    double start;
    Tick samples[CAPACITY];
    Device *gpu;
    uint32_t *reference[2][TILES], *mapped[TILES];
}
- (void)tick:(CADisplayLink *)link;
@end

@implementation Recorder
- (void)tick:(CADisplayLink *)link {
    if (count==CAPACITY) fail("unexpected callback count");
    Tick *sample=samples+count;
    sample->begin=CACurrentMediaTime();
    sample->stamp=link.timestamp;
    sample->target=link.targetTimestamp;
    if (kind!=PASSIVE) {
        const unsigned parity=count%2;
        if (kind!=3) {
            for (unsigned k=0;k<TILES;k++)
                memcpy(mapped[k]+GUARD,reference[parity][k]+GUARD,MAX_BYTES);
        }
        launch(gpu,kind==0 ? MANY : kind==1 ? FINAL : BATCH,WORDS,parity,TILES);
        for (unsigned k=0;k<TILES;k++) {
            for (unsigned j=1;j<=STEPS;j++) {
                const size_t offset=j*(WORDS+2*GUARD)+GUARD;
                const size_t pos=offset+(count*73u+j*191u+k)%WORDS;
                uint32_t *a=mapped[k],*b=reference[parity][k];
                if (a[pos]!=b[pos] || a[offset-1]!=b[offset-1] || a[offset+WORDS]!=b[offset+WORDS])
                    fail("bad stage");
            }
        }
    }
    sample->end=CACurrentMediaTime();
    count++;
}
@end

static int measure(int argc,char **argv) {
    if (argc==2 && !strcmp(argv[1],"--smoke")) return run_tiles(argc,argv);
    if (argc!=3) fail("display passive|serial|drain|packed|resident auto|60|120");
    unsigned rate=!strcmp(argv[2],"120") ? 120 : !strcmp(argv[2],"60") ? 60 : 0;
    if (!rate && strcmp(argv[2],"auto")) fail("invalid cadence");
    Recorder *r=[Recorder new];
    while (r->kind<PASSIVE && strcmp(variants[r->kind],argv[1])) r->kind++;
    if (r->kind==PASSIVE && strcmp(argv[1],"passive")) fail("variant");
    uint32_t active=0;
    const CGDirectDisplayID display=CGMainDisplayID();
    NSScreen *screen=NSScreen.screens.firstObject;
    if (CGGetActiveDisplayList(0,NULL,&active)!=kCGErrorSuccess || active!=1 ||
        !CGDisplayIsBuiltin(display) || CGDisplayIsAsleep(display) || !screen ||
        screen.maximumFramesPerSecond!=120) fail("expected one awake 120 Hz internal display");
    uint32_t hash=0;
    if (r->kind!=PASSIVE) {
        Info info={0};
        r->gpu=open_device(&info,false,false);
        size_t extent=allocation(WORDS)/sizeof(uint32_t);
        for (unsigned k=0;k<TILES;k++) {
            r->mapped[k]=info.mapping+k*extent;
            for(unsigned v=0;v<2;v++) {
                r->reference[v][k]=malloc(allocation(WORDS));
                if (!r->reference[v][k]) fail("allocation");
                hash=hash*16777619u ^ prepare(r->reference[v][k],WORDS,k,v);
            }
            oracle(r->mapped[k],WORDS,tile_params(WORDS,k,0),0);
        }
        launch(r->gpu,BATCH,WORDS,1,TILES);
        for (unsigned k=0;k<TILES;k++) verify(r->reference[1][k],r->mapped[k],WORDS);
    }
    CADisplayLink *link=[screen displayLinkWithTarget:r selector:@selector(tick:)];
    if (!link) fail("no link");
    if (rate) link.preferredFrameRateRange=CAFrameRateRangeMake(rate,rate,rate);
    printf("{\"event\":\"ready\",\"mode\":\"%s\",\"rate\":%u,\"check\":%u,"
           "\"fixture\":\"" FIXTURE_SHA256 "\"}\n",argv[1],rate,hash);
    fflush(stdout);
    gate("go\n");
    r->start=CACurrentMediaTime();
    puts("{\"event\":\"start\"}");fflush(stdout);
    [link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSDefaultRunLoopMode];
    while (CACurrentMediaTime()<r->start+12) {
        @autoreleasepool {
            if (![NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode
                    beforeDate:[NSDate dateWithTimeIntervalSinceNow:.02]]) fail("inactive run loop");
        }
    }
    [link invalidate];
    double elapsed=CACurrentMediaTime()-r->start;
    puts("{\"event\":\"end\"}");fflush(stdout);
    gate("done\n");
    if (r->count<120 || CGDisplayIsAsleep(display) || CGMainDisplayID()!=display) fail("link inactive");
    if (r->gpu) {
        for (unsigned k=0;k<TILES;k++) {
            verify(r->reference[(r->count-1)%2][k],r->mapped[k],WORDS);
            free(r->reference[0][k]);
            free(r->reference[1][k]);
        }
        close_device(r->gpu);
    }
    for (unsigned i=0;i<r->count;i++) {
        const Tick x=r->samples[i];
        printf("{\"stamp\":%.9f,\"target\":%.9f,\"begin\":%.9f,\"end\":%.9f}\n",
               x.stamp-r->start,x.target-r->start,x.begin-r->start,x.end-r->start);
    }
    printf("{\"event\":\"complete\",\"count\":%u,\"elapsed\":%.9f}\n",r->count,elapsed);
    return fflush(stdout) || ferror(stdout);
}

int main(int argc,char **argv) {
    @autoreleasepool { return measure(argc,argv); }
}
