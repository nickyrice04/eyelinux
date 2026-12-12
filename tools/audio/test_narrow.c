// SPDX-License-Identifier: MIT
#include "narrow.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    Meter m;
    double db[METRICS];
    begin_meter(&m);
    assert(!summarize(&m,db));
    assert(!sample(&m,NAN));
    assert(!sample(&m,-1));
    assert(!sample(&m,1));
    for (int n=0; n<FRAMES; n++) {
        int block = n/BLOCK;
        double w = 2*M_PI*(n%WINDOW)/RATE;
        // The large lead-in, first window and first block are outliers.
        double level = n%BLOCK < RATE/2 + WINDOW || !block ? 0.5 : 1e-5;
        assert(sample(&m,level*cos(5860*w) + 1e-4*sin(60*w)));
    }
    assert(!sample(&m,0));
    assert(summarize(&m,db));
    assert(fabs(db[CENTER] + 103.0103) < .002);
    assert(fabs(db[BAND] + 101.2494) < .002);
    assert(fabs(db[HUM] + 83.0103) < .002);
    begin_meter(&m);
    for (int i=0; i<BLOCK-1; i++) assert(sample(&m,0));
    assert(!sample(&m,0));
    puts("Passed synthetic tone, median, clipping and silence checks.");
}
