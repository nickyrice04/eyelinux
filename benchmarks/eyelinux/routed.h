// SPDX-License-Identifier: MIT
// Exact integer-valued half scales, biases and inputs make every sum exactly representable.
// A different reference traversal from GLSL catches endianness, stride and route errors.
enum { K = 2048, EXPERTS = 16, ACTIVE = 8, ROWS = 768 };
struct pc { uint32_t bits, rows, lanes; };
#define WORDS (ACTIVE * ROWS + ACTIVE + K + EXPERTS * ROWS * (K / 64 + K / 4))

static void fill_projection(uint32_t *d, uint32_t bits, int *expected)
{
    uint32_t *routes = d + ACTIVE * ROWS;
    uint32_t *x = routes + ACTIVE;
    uint32_t *sb = x + K;
    uint32_t *weights = sb + EXPERTS * ROWS * (K / 64);
    for (unsigned i = 0; i < ACTIVE; i++) routes[i] = (i * 7 + 13) % EXPERTS;
    for (unsigned i = 0; i < K; i++) {
        float value = (int)(i % 5) - 2;
        memcpy(x+i, &value, 4);
    }
    for (unsigned i = 0; i < EXPERTS * ROWS * (K / 64); i++) {
        // Two fp16 words, IEEE half 1 or -2 and 3 or -4.
        sb[i] = (i % 3 ? 0x3c00u : 0xc000u) | (i % 7 ? 0x42000000u : 0xc4000000u);
    }
    uint32_t state = 12345;
    for (unsigned i = 0; i < EXPERTS * ROWS * K / (32 / bits); i++) {
        state ^= state << 13; state ^= state >> 17; state ^= state << 5;
        weights[i] = state;
    }
    for (unsigned i = 0; i < ACTIVE * ROWS; i++) {
        int sum = 0;
        for (unsigned j = 0; j < K; j++) {
            unsigned idx = ((routes[i / ROWS] * ROWS + i % ROWS) * K + j);
            unsigned pos = idx * bits;
            int q = (weights[pos / 32] >> (pos % 32)) & ((1u << bits)-1);
            int a = idx / 64 % 3 ? 1 : -2, b = idx / 64 % 7 ? 3 : -4;
            sum += (a * q + b) * ((int)(j % 5) - 2);
        }
        expected[i] = sum;
    }
}

static int check_projection(const uint32_t *d, const int *expected)
{
    for (unsigned i = 0; i < ACTIVE * ROWS; i++) {
        float actual;
        memcpy(&actual, d+i, 4);
        if (actual != (float)expected[i]) {
            fprintf(stderr, "mismatch at %u: %f vs %d\n", i, actual, expected[i]);
            return 0;
        }
    }
    return 1;
}
