// SPDX-License-Identifier: MIT
// A CPU-only fault injector for host correctness and parser tests.
#define _POSIX_C_SOURCE 200809L
#include "harness.h"

struct Device { uint32_t *data; unsigned calls; };

static Device *open_device(Info *info, bool software, bool queries) {
    static Device d;
    (void)thread_now();
    if (software || queries) fail("mock accepts --smoke only");
    d.data=malloc(allocation(MAX_BYTES/4));
    *info=(Info){.backend="mock", .device="software", .mapping=d.data};
    return &d;
}

static Timing dispatch_chain(Device *d, enum Mode mode, Params p, unsigned count) {
    if (d->calls<=STEPS && (mode!=FINAL || d->calls!=count)) fail("missing prefix");
    if (d->calls>STEPS && count!=STEPS) fail("unexpected short submission");
    unsigned words=p.stride-2*GUARD;
    uint32_t *src=d->data+p.offset;
    for (unsigned step=0; step<count; ++step) {
        uint32_t *dst=src+p.stride;
        for (unsigned i=0; i<words; ++i)
            dst[i]=next_word(src[i],src[other_lane(i,step)],step,p.salt);
        src=dst;
    }
    const char *fault=getenv("SUBMIT_FAULT");
    if (fault && count==3 && !strcmp(fault,"prefix")) src[p.stride]^=1u;
    if (fault && count==STEPS) {
        if (!strcmp(fault,"guard")) src[words]^=1u;
        if (!strcmp(fault,"input")) d->data[p.offset]^=1u;
        if (!strcmp(fault,"stage")) d->data[p.offset+p.stride]^=1u;
        if (!strcmp(fault,"output")) src[0]^=1u;
    }
    d->calls++;
    return (Timing){.encode=1, .submit=1, .wait=1, .host=4, .thread=3};
}

static void close_device(Device *d) {
    if (d->calls!=6+3*7*3) fail("unexpected number of replays");
    free(d->data);
}

int main(int argc, char **argv) {
    if (argc!=2 || strcmp(argv[1],"--smoke")) fail("mock accepts --smoke only");
    return execute(argc,argv);
}
