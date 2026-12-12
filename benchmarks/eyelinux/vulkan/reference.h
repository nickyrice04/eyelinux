// SPDX-License-Identifier: MIT
// Independent row-major oracle. Expand the bytes in the same order as the
// on-disk MLX matrices. Down projections consume the FP64 SiLU product.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "layout.h"

static void fail(const char *reason) {
    fprintf(stderr, "expert replay: %s\n", reason);
    exit(2);
}

static float fp(uint32_t bits) {
    float x;
    memcpy(&x, &bits, 4);
    return x;
}

static uint32_t bits(float x) {
    uint32_t n;
    memcpy(&n, &x, 4);
    return n;
}

static uint32_t random_word(void) {
    static uint32_t s = 12345;
    s ^= s << 13;
    s ^= s >> 17;
    s ^= s << 5;
    return s;
}

static void weights(uint32_t *d, int real) {
    if (real) {
        if (fread(d, 4, ROUTE, stdin) != ROUTE || fgetc(stdin) != EOF || ferror(stdin))
            fail("incomplete or unexpected expert data");
        return;
    }
    for (unsigned op = 0; op < 3; ++op) {
        for (unsigned i = 0; i < PACKED; ++i) d[i] = random_word();
        for (unsigned i = 0; i < PLANE; ++i) {
            // Signed fractional BF16 scales and independent adjacent groups.
            uint32_t s = 0, b = 0;
            for (int side = 0; side < 2; ++side) {
                float scale = ((int)(random_word() % 9) + 4) / 32768.f;
                if (random_word() & 1) scale = -scale;
                float bias = -scale * ((int)(random_word() % 33) + 112);
                s |= (bits(scale) >> 16) << (16 * side);
                b |= (bits(bias) >> 16) << (16 * side);
            }
            d[PACKED+i] = s;
            d[PACKED+PLANE+i] = b;
        }
        d += STRIDE;
    }
}

static void set_input(uint32_t *d, unsigned trial) {
    for (unsigned i = 0; i < ACTIVE; ++i) {
        d[ROUTE+i] = (i*5 + trial + 7) % ACTIVE;
        d[MIX+i] = bits((i+1.f)/36.f);
    }
    for (unsigned j = 0; j < WIDTH; ++j)
        d[INPUT+j] = bits(((int)(random_word() % 257) - 128) / 128.f);
}

static double coeff(const uint32_t *plane, unsigned group) {
    uint16_t bf;
    memcpy(&bf, (const uint8_t *)plane + 2*group, 2);
    return fp((uint32_t)bf << 16);
}

static double project(const uint32_t *matrix, unsigned row, unsigned cols, const double *x) {
    const uint8_t *data = (const uint8_t *)matrix + row*cols;
    double acc = 0;
    for (unsigned k = 0; k < cols; k += GROUP) {
        unsigned g = (row*cols + k)/GROUP;
        double scale = coeff(matrix+PACKED, g);
        double bias = coeff(matrix+PACKED+PLANE, g);
        for (unsigned j = k; j < k + GROUP; ++j)
            acc += (data[j] * scale + bias) * x[j];
    }
    return acc;
}

struct Reference {
    double u[HIDDEN*ACTIVE], g[HIDDEN*ACTIVE], mid[HIDDEN*ACTIVE];
    double down[WIDTH*ACTIVE], result[WIDTH];
};

static void reference(const uint32_t *d, struct Reference *ref) {
    double x[WIDTH];
    memset(ref, 0, sizeof(*ref));
    for (unsigned i = 0; i < WIDTH; ++i) x[i] = fp(d[INPUT+i]);
    for (unsigned r = 0; r < ACTIVE; ++r) {
        unsigned expert = d[ROUTE+r];
        for (unsigned j = 0; j < HIDDEN; ++j) {
            unsigned k = r*HIDDEN + j;
            double u = project(d+UP, expert*HIDDEN+j, WIDTH, x);
            double g = project(d+GATE, expert*HIDDEN+j, WIDTH, x);
            ref->u[k] = u;
            ref->g[k] = g;
            ref->mid[k] = u * (g/(1.0 + exp(-g)));
        }
        for (unsigned j = 0; j < WIDTH; ++j) {
            double y = project(d+DOWN, expert*WIDTH+j, HIDDEN, ref->mid+r*HIDDEN);
            ref->down[r*WIDTH+j] = y;
            ref->result[j] += fp(d[MIX+r]) * y;
        }
    }
}

struct Error { double rel_l2, peak; };

static void compare(const uint32_t *v, const double *expected, size_t n, struct Error *error) {
    double delta2 = 0, sum2 = 0, peak = 0, maximum = 0;
    for (size_t i = 0; i < n; ++i) {
        double delta = fp(v[i]) - expected[i];
        if (!isfinite(delta)) fail("nonfinite or missing output");
        delta2 += delta*delta;
        sum2 += expected[i]*expected[i];
        peak = fmax(peak, fabs(delta));
        maximum = fmax(maximum, fabs(expected[i]));
    }
    if (!(sum2 > 0) || !isfinite(sum2)) fail("invalid CPU reference");
    error->rel_l2 = fmax(error->rel_l2, sqrt(delta2/sum2));
    error->peak = fmax(error->peak, peak/maximum);
    if (error->rel_l2 > 5e-5 || error->peak > 2e-4)
        fail("GPU result diverged from CPU reference");
}

static void untouched(const uint32_t *v, size_t n) {
    for (size_t i = 0; i < n; ++i)
        if (v[i] != UINT32_MAX) fail("unexpected write to omitted intermediate");
}

static void verify(const uint32_t *v, const struct Reference *ref,
                   int fused, int down_mix, struct Error *err) {
    if (fused) {
        untouched(v+TMP_U, HIDDEN*ACTIVE);
        untouched(v+TMP_G, HIDDEN*ACTIVE);
    } else {
        compare(v+TMP_U, ref->u, HIDDEN*ACTIVE, err);
        compare(v+TMP_G, ref->g, HIDDEN*ACTIVE, err);
    }
    compare(v+MID, ref->mid, HIDDEN*ACTIVE, err);
    if (down_mix) untouched(v+TMP_D, WIDTH*ACTIVE);
    else compare(v+TMP_D, ref->down, WIDTH*ACTIVE, err);
    compare(v+RESULT, ref->result, WIDTH, err);
}
