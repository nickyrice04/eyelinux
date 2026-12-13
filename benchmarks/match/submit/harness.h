// SPDX-License-Identifier: MIT
// Shared, bounded host protocol. A sample owns the whole allocation until retire.
#ifndef EYELINUX_SUBMIT_H
#define EYELINUX_SUBMIT_H

#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "fixture.h"

#define uint uint32_t
#include "step.inc"
#undef uint

enum { STEPS=5, LANES=128, GUARD=16, MAX_BYTES=4*1024*1024, POISON=0xda };
enum Mode { MANY, FINAL, BATCH };
static const char *const modes[] = { "many", "final", "batch" };
static const int sizes[] = {4096, 262144, MAX_BYTES};
static const enum Mode order[][3] = {
    {MANY, FINAL, BATCH}, {BATCH, FINAL, MANY},
    {FINAL, BATCH, MANY}, {MANY, BATCH, FINAL},
    {BATCH, MANY, FINAL}, {FINAL, MANY, BATCH}
};
static size_t allocation(unsigned words) {
    return (size_t)(STEPS+1) * (words + 2*GUARD) * sizeof(uint32_t);
}

typedef struct {
    uint32_t stride, offset, step, salt;
} Params;
_Static_assert(sizeof(Params)==16, "four shader uints");

typedef struct {
    const char *backend;
    const char *device;
    uint32_t *mapping;
    unsigned valid_bits;
    double ns_per_tick;
    unsigned memory_flags;
    bool timestamps;
} Info;

typedef struct {
    uint64_t poison, encode, submit, wait, host, thread, span, sum;
    bool gpu_valid;
} Timing;

typedef struct Device Device;
static Device *open_device(Info *info, bool software, bool queries);
static void close_device(Device *device);
static Timing dispatch_chain(Device *device, enum Mode mode, Params p, unsigned count);
static _Noreturn void fail(const char *why) {
    fprintf(stderr, "submit failed: %s\n", why);
    exit(2);
}
static uint64_t ns(clockid_t id) {
    struct timespec t;
    if (clock_gettime(id, &t) != 0) fail("clock_gettime");
    return (uint64_t)t.tv_sec*1000000000 + (uint64_t)t.tv_nsec;
}
#ifdef CLOCK_MONOTONIC_RAW
#define WALL_CLOCK CLOCK_MONOTONIC_RAW
#define WALL_NAME "monotonic_raw"
#else
#define WALL_CLOCK CLOCK_MONOTONIC
#define WALL_NAME "monotonic"
#endif
static uint64_t now(void) { return ns(WALL_CLOCK); }
static uint64_t thread_now(void) { return ns(CLOCK_THREAD_CPUTIME_ID); }

static Params make_params(unsigned words, unsigned trial) {
    return (Params){words+2*GUARD, GUARD, 0, 0x31415927u+trial*0x9e3779b9u};
}

// Distinct inputs every round. Every submitted stage must overwrite its poison.
// Short-prefix drains leave every later stage untouched, including its guards.
static uint32_t oracle(uint32_t *expected, unsigned words, Params p, unsigned count) {
    memset(expected, POISON, allocation(words));
    uint32_t *in = expected + p.offset;
    for (uint32_t i=0; i<words; ++i)
        in[i] = (i * 0x27d4eb2du) ^ (p.salt + (i >> 7u));
    uint32_t check = in[0] ^ in[words-1];
    for (unsigned step=0; step<count; ++step) {
        uint32_t *out = in + p.stride;
        for (unsigned i=0; i<words; ++i)
            out[i] = next_word(in[i], in[other_lane(i, step)], step, p.salt);
        check = check*0x1000193u ^ out[(step*191u)%words] ^ out[words-1];
        in = out;
    }
    return check;
}

static void verify(const uint32_t *expected, const uint32_t *mapping, unsigned words) {
    const size_t bytes = allocation(words);
    if (memcmp(expected, mapping, bytes) == 0) return;
    for (size_t i=0; i<bytes / sizeof(*expected); ++i)
        if (expected[i] != mapping[i]) {
            fprintf(stderr, "word %zu expected %08x received %08x\n", i, expected[i], mapping[i]);
            fail("materialized output, input or guard differs");
        }
    fail("mapping changed during verification");
}

static Timing replay(Device *device, uint32_t *mapping, const uint32_t *expected,
                     unsigned words, Params p, enum Mode mode, unsigned count,
                     uint64_t *write_ns, uint64_t *read_ns) {
    const uint64_t t = now();
    memset(mapping, POISON, allocation(words));
    const uint64_t written = now();
    memcpy(mapping + p.offset, expected + p.offset, words*sizeof(uint32_t));
    *write_ns = now() - written;
    Timing timing = dispatch_chain(device, mode, p, count);
    timing.poison = written - t;
    const uint64_t read = now();
    verify(expected, mapping, words);
    *read_ns = now() - read;
    return timing;
}

static void emit(unsigned bytes, unsigned round, unsigned pos, enum Mode mode, uint32_t check,
                 uint64_t write_ns, uint64_t read_ns, Timing t) {
    printf("{\"type\":\"sample\",\"bytes\":%u,\"round\":%u,\"pos\":%u,"
           "\"mode\":\"%s\",\"check\":%u,\"poison_ns\":%" PRIu64
           ",\"write_ns\":%" PRIu64 ",\"read_ns\":%" PRIu64
           ",\"encode_ns\":%" PRIu64 ",\"submit_ns\":%" PRIu64 ",\"wait_ns\":%" PRIu64
           ",\"host_ns\":%" PRIu64 ",\"thread_ns\":%" PRIu64,
           bytes, round, pos, modes[mode], check, t.poison, write_ns, read_ns,
           t.encode, t.submit, t.wait, t.host, t.thread);
    if (t.gpu_valid)
        printf(",\"gpu_span_ns\":%" PRIu64 ",\"gpu_sum_ns\":%" PRIu64, t.span, t.sum);
    puts("}");
}

static int execute(int argc, char **argv) {
    const bool smoke = argc>=2 && !strcmp(argv[1], "--smoke");
    if (argc<2 || (!smoke && strcmp(argv[1], "--run")))
        fail("usage: submit --smoke|--run [--queries] [--software]");
    bool software=false, queries=false;
    for (int i=2; i<argc; ++i) {
        if (!strcmp(argv[i], "--software") && smoke && !software) software=true;
        else if (!strcmp(argv[i], "--queries") && !queries) queries=true;
        else fail("invalid option (software only for smoke)");
    }
#if defined(__APPLE__) && defined(PORTABLE_VULKAN)
    if (!smoke) fail("translated Vulkan is smoke-only");
#endif
    const unsigned rounds = smoke ? 6 : 600;
    const unsigned warmups = smoke ? 1 : 12;
    Info info = {0};
    Device *device = open_device(&info, software, queries);
    uint32_t *expected = malloc(allocation(MAX_BYTES/4));
    if (!expected || !info.mapping) fail("allocation");
    printf("{\"type\":\"meta\",\"schema\":1,\"fixture_sha256\":\"" FIXTURE_SHA256 "\","
           "\"clock\":\"" WALL_NAME "\",\"backend\":\"%s\",\"device\":\"%s\","
           "\"rounds\":%u,\"warmups\":%u,\"steps\":%u,\"lanes\":%u,\"guard_words\":%u,"
           "\"queries\":%s,\"timestamps\":%s,\"memory_flags\":%u,"
           "\"valid_bits\":%u,\"ns_per_tick\":%.9g}\n",
           info.backend, info.device, rounds, warmups, STEPS, LANES, GUARD,
           queries ? "true" : "false", info.timestamps ? "true" : "false",
           info.memory_flags, info.valid_bits, info.ns_per_tick);

    uint64_t write_ns, read_ns;
    // Encode five separate buffers, stop enqueuing after k, drain exactly k,
    // compare the complete allocation, and reuse immediately. Untimed.
    for (unsigned k=0; k<=STEPS; ++k) {
        Params p=make_params(1024, k);
        oracle(expected, 1024, p, k);
        replay(device, info.mapping, expected, 1024, p, FINAL, k, &write_ns, &read_ns);
    }
    puts("{\"type\":\"drained\",\"prefixes\":[0,1,2,3,4,5]}");

    unsigned samples=0;
    for (unsigned s=0; s<sizeof(sizes)/sizeof(*sizes); ++s) {
        unsigned words = sizes[s]/4;
        if (sizes[s]>MAX_BYTES || sizes[s]%4 || words%LANES || words<1024 || (words & (words-1)))
            fail("invalid fixture geometry");
        for (unsigned i=0; i<warmups+rounds; ++i) {
            unsigned trial = i<warmups ? 1000+i : i-warmups;
            Params p=make_params(words, trial+10);
            uint32_t check=oracle(expected, words, p, STEPS);
            for (unsigned pos=0; pos<3; ++pos) {
                enum Mode mode=order[trial%6][pos];
                Timing timing=replay(device, info.mapping, expected, words, p, mode, STEPS,
                                     &write_ns, &read_ns);
                if (i>=warmups) {
                    emit(sizes[s], trial, pos, mode, check, write_ns, read_ns, timing);
                    ++samples;
                }
            }
        }
        fflush(stdout);
    }
    close_device(device);
    free(expected);
    printf("{\"type\":\"complete\",\"samples\":%u,\"mismatches\":0}\n", samples);
    if (fflush(stdout) || ferror(stdout)) fail("output");
    return 0;
}
#endif
