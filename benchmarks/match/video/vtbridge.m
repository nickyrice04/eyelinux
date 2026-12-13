// SPDX-License-Identifier: MIT
// Strict, in-memory H.264 VideoToolbox control. No display, disk or audio.
#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#import <CommonCrypto/CommonDigest.h>
#import <os/lock.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { W = 1920, H = 1080, FPS = 30, PLANE = W * H, RAW = PLANE * 3 / 2,
       MAX_FRAMES = 1440, MAX_PACKET = 16 << 20, MAX_TOTAL = 384 << 20 };
enum { BAD_INPUT = -40001, BAD_FRAME, BAD_BUFFER, BAD_NALS, SW_FALLBACK,
       LIMIT, INCOMPLETE, BAD_TIMELINE, ALLOCATION };
typedef struct {
    uint8_t *packet;
    size_t length;
    uint8_t hash[CC_SHA256_DIGEST_LENGTH];
    int received;
} Sample;
typedef struct {
    VTCompressionSessionRef encoder;
    VTDecompressionSessionRef decoder;
    CMVideoFormatDescriptionRef format;
    int n, submitted, received, done;
    size_t bytes;
    _Atomic(int) error;
    os_unfair_lock lock;
    Sample samples[];
} Trial;

Trial *ey_create(int n) {
    if (n < 1 || n > MAX_FRAMES) return NULL;
    Trial *t = calloc(1, sizeof(*t) + n * sizeof(Sample));
    if (t) {
        t->n = n;
        atomic_init(&t->error, 0);
        t->lock = (os_unfair_lock)OS_UNFAIR_LOCK_INIT;
    }
    return t;
}

void ey_destroy(Trial *t) {
    if (!t) return;
    if (t->encoder) {
        VTCompressionSessionInvalidate(t->encoder);
        CFRelease(t->encoder);
    }
    if (t->decoder) {
        VTDecompressionSessionInvalidate(t->decoder);
        CFRelease(t->decoder);
    }
    if (t->format) CFRelease(t->format);
    for (int i = 0; i < t->n; ++i) free(t->samples[i].packet);
    free(t);
}

static int hardware(VTSessionRef session, CFStringRef key) {
    CFTypeRef value = NULL;
    OSStatus status = VTSessionCopyProperty(session, key, NULL, &value);
    if (status) return status;
    int result = value && CFEqual(value, kCFBooleanTrue) ? 0 : SW_FALLBACK;
    if (value) CFRelease(value);
    return result;
}

static void record(Trial *t, int i, uint8_t *bytes, size_t length, const uint8_t *hash) {
    os_unfair_lock_lock(&t->lock);
    if (i < 0 || i >= t->n || t->samples[i].received || length > MAX_TOTAL - t->bytes) {
        free(bytes);
        t->error = BAD_TIMELINE;
    } else {
        Sample *s = &t->samples[i];
        s->packet = bytes;
        s->length = length;
        if (hash) memcpy(s->hash, hash, sizeof(s->hash));
        s->received = 1;
        t->bytes += length;
        ++t->received;
    }
    os_unfair_lock_unlock(&t->lock);
}

// AVCC length-prefixed samples become one Annex B access unit per frame.
// Repeat the stream parameter sets on sync samples to match x264's raw output.
static int annex(CMSampleBufferRef sample, uint8_t **out, size_t *outSize) {
    CMVideoFormatDescriptionRef fmt = CMSampleBufferGetFormatDescription(sample);
    CMBlockBufferRef block = CMSampleBufferGetDataBuffer(sample);
    if (!block || !fmt) return BAD_BUFFER;
    CFArrayRef entries = CMSampleBufferGetSampleAttachmentsArray(sample, false);
    bool key = true;
    if (entries && CFArrayGetCount(entries)) {
        CFDictionaryRef flags = CFArrayGetValueAtIndex(entries, 0);
        key = CFDictionaryGetValue(flags, kCMSampleAttachmentKey_NotSync) != kCFBooleanTrue;
    }
    size_t size = CMBlockBufferGetDataLength(block);
    if (size < 5 || size > MAX_PACKET) return LIMIT;
    const uint8_t *sets[2] = {NULL, NULL};
    size_t lengths[2] = {0, 0}, extra = 0;
    if (key) {
        for (int k = 0; k < 2; ++k) {
            int header = 0;
            OSStatus rc = CMVideoFormatDescriptionGetH264ParameterSetAtIndex(
                fmt, k, &sets[k], &lengths[k], NULL, &header);
            if (rc || header != 4 || !sets[k] || lengths[k] < 1 || lengths[k] > 65535)
                return BAD_NALS;
            extra += 4 + lengths[k];
        }
    }
    uint8_t *data = malloc(extra + size);
    if (!data) return ALLOCATION;
    const uint8_t start[] = {0, 0, 0, 1};
    size_t offset = 0;
    if (key) {
        for (int k = 0; k < 2; ++k) {
            memcpy(data + offset, start, 4);
            memcpy(data + offset + 4, sets[k], lengths[k]);
            offset += 4 + lengths[k];
        }
    }
    OSStatus rc = CMBlockBufferCopyDataBytes(block, 0, size, data + offset);
    if (rc) { free(data); return rc; }
    size += extra;
    while (offset < size) {
        if (size - offset < 5) { free(data); return BAD_NALS; }
        uint32_t len = 0;
        memcpy(&len, data + offset, 4);
        len = CFSwapInt32BigToHost(len);
        if (!len || len > size - offset - 4) { free(data); return BAD_NALS; }
        memcpy(data + offset, start, 4);
        offset += 4 + len;
    }
    *out = data;
    *outSize = size;
    return 0;
}

static void encoded(void *ctx, void *ref, OSStatus status, VTEncodeInfoFlags flags,
                    CMSampleBufferRef sample) {
    Trial *t = ctx;
    int i = (int)(intptr_t)ref - 1;
    if (status) { t->error = status; return; }
    if (!sample || (flags & kVTEncodeInfo_FrameDropped) ||
        !CMSampleBufferDataIsReady(sample) || CMSampleBufferGetNumSamples(sample) != 1 ||
        CMTimeCompare(CMSampleBufferGetPresentationTimeStamp(sample), CMTimeMake(i, FPS))) {
        t->error = BAD_FRAME; return;
    }
    uint8_t *bytes = NULL;
    size_t length = 0;
    int error = annex(sample, &bytes, &length);
    if (error) { t->error = error; return; }
    record(t, i, bytes, length, NULL);
}

static NSDictionary *attributes(void) {
    return @{
        (__bridge NSString *)kCVPixelBufferWidthKey: @(W),
        (__bridge NSString *)kCVPixelBufferHeightKey: @(H),
        (__bridge NSString *)kCVPixelBufferPixelFormatTypeKey:
            @(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange),
        (__bridge NSString *)kCVPixelBufferIOSurfacePropertiesKey: @{}
    };
}

int ey_open_encoder(Trial *t) {
    if (!t || t->encoder || t->decoder) return BAD_INPUT;
    @autoreleasepool {
        NSDictionary *spec = @{
            (__bridge NSString *)kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder: @YES
        };
        int rc = VTCompressionSessionCreate(NULL, W, H, kCMVideoCodecType_H264,
            (__bridge CFDictionaryRef)spec, (__bridge CFDictionaryRef)attributes(),
            NULL, encoded, t, &t->encoder);
        if (rc) return rc;
        NSDictionary *settings = @{
            (__bridge NSString *)kVTCompressionPropertyKey_ProfileLevel:
                (__bridge NSString *)kVTProfileLevel_H264_High_AutoLevel,
            (__bridge NSString *)kVTCompressionPropertyKey_AllowFrameReordering: @NO,
            (__bridge NSString *)kVTCompressionPropertyKey_ExpectedFrameRate: @(FPS),
            (__bridge NSString *)kVTCompressionPropertyKey_MaxKeyFrameInterval: @(FPS),
            (__bridge NSString *)kVTCompressionPropertyKey_AverageBitRate: @10000000,
            (__bridge NSString *)kVTCompressionPropertyKey_RealTime: @NO
        };
        rc = VTSessionSetProperties(t->encoder, (__bridge CFDictionaryRef)settings);
        if (rc) return rc;
        return VTCompressionSessionPrepareToEncodeFrames(t->encoder);
    }
}

static int valid_planes(CVPixelBufferRef frame) {
    return CVPixelBufferGetPixelFormatType(frame) == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange &&
           CVPixelBufferGetPlaneCount(frame) == 2 && CVPixelBufferGetWidth(frame) == W &&
           CVPixelBufferGetHeight(frame) == H && CVPixelBufferGetBytesPerRowOfPlane(frame, 0) >= W &&
           CVPixelBufferGetBytesPerRowOfPlane(frame, 1) >= W &&
           CVPixelBufferGetBaseAddressOfPlane(frame, 0) && CVPixelBufferGetBaseAddressOfPlane(frame, 1);
}

int ey_encode(Trial *t, const uint8_t *data, size_t size) {
    if (!t || !t->encoder || !data || size != RAW || t->submitted >= t->n || t->done)
        return BAD_INPUT;
    if (t->error) return t->error;
    CVPixelBufferPoolRef pool = VTCompressionSessionGetPixelBufferPool(t->encoder);
    if (!pool) return BAD_BUFFER;
    CVPixelBufferRef frame = NULL;
    int rc = CVPixelBufferPoolCreatePixelBuffer(NULL, pool, &frame);
    if (rc) return rc;
    rc = CVPixelBufferLockBaseAddress(frame, 0);
    if (!rc) {
        if (!valid_planes(frame)) {
            rc = BAD_BUFFER;
        } else {
            uint8_t *y = CVPixelBufferGetBaseAddressOfPlane(frame, 0);
            uint8_t *uv = CVPixelBufferGetBaseAddressOfPlane(frame, 1);
            const size_t ys = CVPixelBufferGetBytesPerRowOfPlane(frame, 0);
            const size_t uvs = CVPixelBufferGetBytesPerRowOfPlane(frame, 1);
            const uint8_t *u = data + PLANE, *v = u + PLANE / 4;
            for (int row = 0; row < H; ++row) memcpy(y + row * ys, data + row * W, W);
            for (int row = 0; row < H / 2; ++row) {
                uint8_t *dst = uv + row * uvs;
                for (int col = 0; col < W / 2; ++col) {
                    dst[2 * col] = u[row * W / 2 + col];
                    dst[2 * col + 1] = v[row * W / 2 + col];
                }
            }
        }
        int unlock = CVPixelBufferUnlockBaseAddress(frame, 0);
        if (!rc) rc = unlock;
    }
    if (!rc) {
        int i = t->submitted++;
        VTEncodeInfoFlags flags = 0;
        rc = VTCompressionSessionEncodeFrame(t->encoder, frame, CMTimeMake(i, FPS),
            CMTimeMake(1, FPS), NULL, (void *)(intptr_t)(i + 1), &flags);
        if (!rc && (flags & kVTEncodeInfo_FrameDropped)) rc = BAD_FRAME;
    }
    CVPixelBufferRelease(frame);
    return rc;
}

static void decoded(void *ctx, void *ref, OSStatus status, VTDecodeInfoFlags flags,
                    CVImageBufferRef frame, CMTime pts, CMTime duration) {
    (void)duration;
    Trial *t = ctx;
    int i = (int)(intptr_t)ref - 1;
    if (status) { t->error = status; return; }
    if (!frame || (flags & kVTDecodeInfo_FrameDropped) || CMTimeCompare(pts, CMTimeMake(i, FPS))) {
        t->error = BAD_FRAME; return;
    }
    int rc = CVPixelBufferLockBaseAddress(frame, kCVPixelBufferLock_ReadOnly);
    if (rc) { t->error = rc; return; }
    uint8_t *raw = valid_planes(frame) ? malloc(RAW) : NULL;
    if (raw) {
        const uint8_t *y = CVPixelBufferGetBaseAddressOfPlane(frame, 0);
        const uint8_t *uv = CVPixelBufferGetBaseAddressOfPlane(frame, 1);
        const size_t ys = CVPixelBufferGetBytesPerRowOfPlane(frame, 0);
        const size_t uvs = CVPixelBufferGetBytesPerRowOfPlane(frame, 1);
        uint8_t *u = raw + PLANE, *v = u + PLANE / 4;
        for (int row = 0; row < H; ++row) memcpy(raw + row * W, y + row * ys, W);
        for (int row = 0; row < H / 2; ++row) {
            const uint8_t *src = uv + row * uvs;
            for (int col = 0; col < W / 2; ++col) {
                u[row * W / 2 + col] = src[2 * col];
                v[row * W / 2 + col] = src[2 * col + 1];
            }
        }
    }
    rc = CVPixelBufferUnlockBaseAddress(frame, kCVPixelBufferLock_ReadOnly);
    if (!raw || rc) { free(raw); t->error = rc ? rc : BAD_BUFFER; return; }
    uint8_t hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(raw, RAW, hash);
    free(raw);
    record(t, i, NULL, 0, hash);
}

int ey_open_decoder(Trial *t, const uint8_t *sps, size_t ns, const uint8_t *pps, size_t np) {
    if (!t || t->encoder || t->decoder || !sps || !pps || !ns || !np || ns > 65535 || np > 65535)
        return BAD_INPUT;
    const uint8_t *sets[] = {sps, pps};
    size_t sizes[] = {ns, np};
    int rc = CMVideoFormatDescriptionCreateFromH264ParameterSets(
        NULL, 2, sets, sizes, 4, &t->format);
    if (rc) return rc;
    CMVideoDimensions dims = CMVideoFormatDescriptionGetDimensions(t->format);
    if (dims.width != W || dims.height != H) return BAD_FRAME;
    @autoreleasepool {
        NSDictionary *spec = @{
            (__bridge NSString *)kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder: @YES
        };
        VTDecompressionOutputCallbackRecord callbacks = {decoded, t};
        return VTDecompressionSessionCreate(NULL, t->format, (__bridge CFDictionaryRef)spec,
            (__bridge CFDictionaryRef)attributes(), &callbacks, &t->decoder);
    }
}

int ey_decode(Trial *t, const uint8_t *data, size_t size) {
    if (!t || !t->decoder || !data || size < 5 || size > MAX_PACKET ||
        t->submitted >= t->n || t->done) return BAD_INPUT;
    if (t->error) return t->error;
    CMBlockBufferRef block = NULL;
    CMSampleBufferRef sample = NULL;
    int i = t->submitted++;
    CMSampleTimingInfo timing = { CMTimeMake(1, FPS), CMTimeMake(i, FPS), CMTimeMake(i, FPS) };
    int rc = CMBlockBufferCreateWithMemoryBlock(NULL, NULL, size, NULL, NULL, 0, size, kCMBlockBufferAssureMemoryNowFlag, &block);
    if (!rc) rc = CMBlockBufferReplaceDataBytes(data, block, 0, size);
    if (!rc) rc = CMSampleBufferCreateReady(NULL, block, t->format, 1, 1, &timing,
                                            1, &size, &sample);
    if (!rc) {
        VTDecodeInfoFlags flags = 0;
        rc = VTDecompressionSessionDecodeFrame(t->decoder, sample,
            kVTDecodeFrame_EnableAsynchronousDecompression, (void *)(intptr_t)(i + 1), &flags);
        if (!rc && (flags & kVTDecodeInfo_FrameDropped)) rc = BAD_FRAME;
    }
    if (sample) CFRelease(sample);
    if (block) CFRelease(block);
    if (!rc && (i + 1) % 16 == 0) rc = VTDecompressionSessionWaitForAsynchronousFrames(t->decoder);
    return rc;
}

int ey_finish(Trial *t) {
    if (!t || t->submitted != t->n || t->done) return INCOMPLETE;
    int rc = 0;
    if (t->encoder) {
        rc = VTCompressionSessionCompleteFrames(t->encoder, kCMTimeInvalid);
        if (!rc) rc = hardware(t->encoder, kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder);
    } else if (t->decoder) {
        rc = VTDecompressionSessionFinishDelayedFrames(t->decoder);
        if (!rc) rc = VTDecompressionSessionWaitForAsynchronousFrames(t->decoder);
        if (!rc) rc = hardware(t->decoder, kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder);
    } else {
        return BAD_INPUT;
    }
    if (rc) return rc;
    if (t->error) return t->error;
    if (t->received != t->n) return INCOMPLETE;
    t->done = 1;
    return 0;
}

const uint8_t *ey_result(const Trial *t, int i, size_t *length) {
    if (!t || !t->done || i < 0 || i >= t->n || !length) return NULL;
    const Sample *s = &t->samples[i];
    *length = t->encoder ? s->length : sizeof(s->hash);
    return t->encoder ? s->packet : s->hash;
}
