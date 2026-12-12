// SPDX-License-Identifier: MIT
// Streaming DFT at four bins. Only recurrence state and powers survive each callback.
#pragma once
#include <math.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

enum { RATE = 48000, WINDOW = RATE/4, BLOCK = RATE*5/2, FRAMES = 4*BLOCK, BINS = 4 };
enum { CENTER, BAND, HUM, METRICS };
static const int hz[BINS] = {5856, 5860, 5864, 60};

typedef struct {
    int count;
    double coeff[BINS], a[BINS], b[BINS];
    double powers[BINS][8], blocks[METRICS][4];
} Meter;

static double median(double *v, int n) {
    for (int i = 1; i < n; i++) {
        double x = v[i];
        int j = i;
        while (j && v[j-1] > x) { v[j] = v[j-1]; j--; }
        v[j] = x;
    }
    return (v[n/2-1] + v[n/2]) / 2;
}

static void begin_meter(Meter *m) {
    memset(m, 0, sizeof(*m));
    for (int k = 0; k < BINS; k++) m->coeff[k] = 2*cos(2*M_PI*hz[k]/RATE);
}

static bool sample(Meter *m, float value) {
    if (!isfinite(value) || fabsf(value) >= 1 || m->count >= FRAMES) return false;
    int n = m->count++, pos = n % BLOCK - RATE/2;
    if (pos < 0) return true; // Drop half a second from every block.
    int j = pos % WINDOW;
    double x = value * (0.5 - 0.5*cos(2*M_PI*j/(WINDOW-1))); // symmetric Hann
    for (int k = 0; k < BINS; k++) {
        double t = x + m->coeff[k]*m->a[k] - m->b[k];
        m->b[k] = m->a[k];
        m->a[k] = t;
    }
    if (j != WINDOW-1) return true;
    double sum_w = (WINDOW-1)/2.0;
    for (int k = 0; k < BINS; k++) {
        double a = m->a[k], b = m->b[k];
        double p = (a*a + b*b - m->coeff[k]*a*b)*2 / (sum_w*sum_w);
        m->powers[k][pos/WINDOW] = p;
        m->a[k] = m->b[k] = 0;
    }
    if (n % BLOCK == BLOCK-1) {
        double p[BINS];
        for (int k = 0; k < BINS; k++) {
            p[k] = median(m->powers[k], 8);
            if (!(p[k] > 0)) return false; // No synthetic floor for muted input.
        }
        m->blocks[CENTER][n/BLOCK] = 10*log10(p[1]);
        m->blocks[BAND][n/BLOCK] = 10*log10(p[0]+p[1]+p[2]);
        m->blocks[HUM][n/BLOCK] = 10*log10(p[3]);
    }
    return true;
}

static bool summarize(Meter *m, double db[METRICS]) {
    if (m->count != FRAMES) return false;
    for (int k = 0; k < METRICS; k++) db[k] = median(m->blocks[k], 4);
    return true;
}
