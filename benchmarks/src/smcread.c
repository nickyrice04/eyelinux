// SPDX-License-Identifier: MIT
// smcread.c - read-only sampler of Apple SMC keys on macOS (no root needed for reads).
// Prints one JSON line per sample with the requested keys decoded to numbers.
//
//   clang -O2 smcread.c -o smcread -framework IOKit
//   smcread [-i ms] [-n samples] [-l label] KEY [KEY ...]      e.g. smcread -n 1 TCMb F0Ac F1Ac PSTR
//   smcread -L PREFIX      list every key that starts with PREFIX, with its type and value
//
// Keys of type flt (float), sp78/sp87 (signed fixed point), fpe2 (unsigned 14.2), ui8/ui16/ui32
// and si8/si16 are decoded; others print null. Writes nothing to the SMC.
#include <IOKit/IOKitLib.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

enum { SELECTOR = 2, CMD_READ = 5, CMD_INDEX = 8, CMD_INFO = 9 };

typedef struct {
    uint32_t key;
    struct { uint8_t major, minor, build, reserved; uint16_t release; } version;
    struct { uint16_t version, length; uint32_t cpu, gpu, mem; } limits;
    struct { uint32_t size, type; uint8_t attributes; } info;
    uint8_t result, status, command;
    uint32_t data32;
    uint8_t bytes[32];
} smc_message;

static uint32_t fourcc(const char *s) {
    return (uint32_t)s[0] << 24 | (uint32_t)s[1] << 16 | (uint32_t)s[2] << 8 | (uint32_t)s[3];
}

static int call(io_connect_t c, smc_message *in, smc_message *out) {
    size_t size = sizeof *out;
    memset(out, 0, sizeof *out);
    kern_return_t r = IOConnectCallStructMethod(c, SELECTOR, in, sizeof *in, out, &size);
    return r == KERN_SUCCESS && out->result == 0 ? 0 : -1;
}

// Decoded value of one key, or NAN-like failure (returns 0 on success).
static int read_key(io_connect_t c, const char *name, double *value) {
    smc_message in = {0}, out;
    if (strlen(name) != 4) return -1;
    in.key = fourcc(name);
    in.command = CMD_INFO;
    if (call(c, &in, &out)) return -1;
    uint32_t size = out.info.size, type = out.info.type;
    if (size == 0 || size > 32) return -1;
    in.info.size = size;
    in.command = CMD_READ;
    if (call(c, &in, &out)) return -1;
    const uint8_t *b = out.bytes;
    if (type == fourcc("flt ") && size == 4) { float f; memcpy(&f, b, 4); *value = f; }
    else if (type == fourcc("sp78") && size == 2) *value = (int16_t)(b[0] << 8 | b[1]) / 256.0;
    else if (type == fourcc("sp87") && size == 2) *value = (int16_t)(b[0] << 8 | b[1]) / 128.0;
    else if (type == fourcc("fpe2") && size == 2) *value = (b[0] << 8 | b[1]) / 4.0;
    else if (type == fourcc("ui8 ") && size == 1) *value = b[0];
    else if (type == fourcc("si8 ") && size == 1) *value = (int8_t)b[0];
    else if (type == fourcc("ui16") && size == 2) *value = b[0] << 8 | b[1];
    else if (type == fourcc("si16") && size == 2) *value = (int16_t)(b[0] << 8 | b[1]);
    else if (type == fourcc("ui32") && size == 4) *value = (uint32_t)b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3];
    else return -1;
    return 0;
}

// The four-character name of the key at `index` (0 on success).
static int key_at(io_connect_t c, uint32_t index, char name[5]) {
    smc_message in = {0}, out;
    in.command = CMD_INDEX;
    in.data32 = index;
    if (call(c, &in, &out)) return -1;
    for (int i = 0; i < 4; i++) name[i] = (char)(out.key >> (24 - 8 * i));
    name[4] = 0;
    return 0;
}

// Every key that starts with `prefix`: name, type and decoded value (null if not decoded).
static int list_keys(io_connect_t c, const char *prefix) {
    double count;
    if (read_key(c, "#KEY", &count) || count <= 0 || count > 100000) return -1;
    size_t n = strlen(prefix);
    for (uint32_t i = 0; i < (uint32_t)count; i++) {
        char name[5];
        if (key_at(c, i, name) || strncmp(name, prefix, n)) continue;
        smc_message in = {0}, out;
        in.key = fourcc(name);
        in.command = CMD_INFO;
        char type[5] = "????";
        if (!call(c, &in, &out))
            for (int b = 0; b < 4; b++) type[b] = (char)(out.info.type >> (24 - 8 * b));
        double v;
        if (read_key(c, name, &v) == 0) printf("{\"key\":\"%s\",\"type\":\"%s\",\"value\":%.3f}\n", name, type, v);
        else printf("{\"key\":\"%s\",\"type\":\"%s\",\"value\":null}\n", name, type);
    }
    return 0;
}

int main(int argc, char **argv) {
    int interval = 1000, samples = 1, first = 1;
    const char *label = "";
    const char *list = NULL;
    while (first < argc && argv[first][0] == '-') {
        if (!strcmp(argv[first], "-L") && first + 1 < argc) list = argv[++first];
        else if (!strcmp(argv[first], "-i") && first + 1 < argc) interval = atoi(argv[++first]);
        else if (!strcmp(argv[first], "-n") && first + 1 < argc) samples = atoi(argv[++first]);
        else if (!strcmp(argv[first], "-l") && first + 1 < argc) label = argv[++first];
        else { fprintf(stderr, "usage: smcread [-i ms] [-n samples] [-l label] KEY... | smcread -L PREFIX\n"); return 2; }
        first++;
    }
    if (first >= argc && !list) { fprintf(stderr, "smcread: no keys\n"); return 2; }
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("AppleSMC"));
    io_connect_t c;
    if (!service || IOServiceOpen(service, mach_task_self(), 0, &c) != KERN_SUCCESS) {
        fprintf(stderr, "smcread: cannot open AppleSMC\n");
        return 1;
    }
    if (list) {
        int rc = list_keys(c, list);
        IOServiceClose(c);
        IOObjectRelease(service);
        return rc ? 1 : 0;
    }
    for (int n = 0; samples <= 0 || n < samples; n++) {
        struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
        printf("{\"label\":\"%s\",\"t\":%.1f", label, ts.tv_sec + ts.tv_nsec / 1e9);
        for (int k = first; k < argc; k++) {
            double v;
            if (read_key(c, argv[k], &v) == 0) printf(",\"%s\":%.3f", argv[k], v);
            else printf(",\"%s\":null", argv[k]);
        }
        printf("}\n");
        fflush(stdout);
        if (samples <= 0 || n + 1 < samples) usleep(interval * 1000);
    }
    IOServiceClose(c);
    IOObjectRelease(service);
    return 0;
}
