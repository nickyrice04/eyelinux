// SPDX-License-Identifier: MIT
// Exercise the native sample reader without creating an input, session or device.
#define main compare_main
#include "compare.m"
#undef main
#include <assert.h>

static void inject(Reader *r, int rate, int offset, int frames) {
    AudioStreamBasicDescription fmt = {
        .mSampleRate=rate, .mFormatID=kAudioFormatLinearPCM,
        .mFormatFlags=kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked,
        .mBytesPerPacket=4, .mFramesPerPacket=1, .mBytesPerFrame=4,
        .mChannelsPerFrame=1, .mBitsPerChannel=32
    };
    CMAudioFormatDescriptionRef format = NULL;
    assert(!CMAudioFormatDescriptionCreate(NULL,&fmt,0,NULL,0,NULL,NULL,&format));
    float data[1536];
    assert(frames<=1536);
    for (int j=0; j<frames; j++) {
        double w = 2*M_PI*((j+offset)%WINDOW)/RATE;
        data[j]=1e-5*cos(5860*w)+1e-4*sin(60*w);
    }
    size_t length=frames*sizeof(float);
    CMBlockBufferRef block = NULL;
    assert(!CMBlockBufferCreateWithMemoryBlock(NULL,data,length,kCFAllocatorNull,
                                               NULL,0,length,0,&block));
    CMSampleBufferRef buffer = NULL;
    assert(!CMAudioSampleBufferCreateReadyWithPacketDescriptions(NULL,block,format,frames,
        CMTimeMake(offset,rate),NULL,&buffer));
    id unused = [NSObject new];
    [r captureOutput:unused didOutputSampleBuffer:buffer fromConnection:unused];
    CFRelease(buffer);
    CFRelease(block);
    CFRelease(format);
}

int main(void) {
    @autoreleasepool {
        Reader *r = [Reader new];
        for (int n=0; n<FRAMES; n+=1536) inject(r,RATE,n,1536);
        double db[METRICS];
        assert(!r->failed && summarize(&r->meter,db));
        assert(fabs(db[CENTER]+103.0103)<.002);
        assert(!dispatch_semaphore_wait(r->done,DISPATCH_TIME_NOW));
        r = [Reader new];
        inject(r,44100,0,512);
        assert(r->failed);
        r = [Reader new];
        inject(r,RATE,0,512);
        inject(r,RATE,540,512);
        assert(r->failed);
        puts("Native synthetic buffers passed. Wrong rate and dropped samples rejected.");
    }
}
