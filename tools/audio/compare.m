// SPDX-License-Identifier: MIT
// Attended comparison. No playback or files containing audio.
#import <AVFoundation/AVFoundation.h>
#import <CoreAudio/CoreAudio.h>
#import <IOKit/ps/IOPowerSources.h>
#import <unistd.h>
#include "narrow.h"

static bool power_ok(bool ac) {
    CFTypeRef snapshot = IOPSCopyPowerSourcesInfo();
    if (!snapshot) return false;
    CFStringRef source = IOPSGetProvidingPowerSourceType(snapshot);
    bool ok = source && CFEqual(source, ac ? CFSTR(kIOPMACPowerKey) : CFSTR(kIOPMBatteryPowerKey));
    CFRelease(snapshot);
    return ok;
}

static bool permission(void) {
    AVAuthorizationStatus status = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
    if (status == AVAuthorizationStatusAuthorized) return true;
    if (status != AVAuthorizationStatusNotDetermined) return false;
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    __block BOOL granted = NO;
    [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio completionHandler:^(BOOL allowed) {
        granted = allowed;
        dispatch_semaphore_signal(done);
    }];
    return !dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 60*NSEC_PER_SEC)) && granted;
}

@interface Reader : NSObject <AVCaptureAudioDataOutputSampleBufferDelegate> {
@public
    Meter meter;
    dispatch_semaphore_t done;
    bool failed;
    CMTime last;
}
@end

@implementation Reader
- (id)init {
    if ((self = [super init])) {
        begin_meter(&meter);
        done = dispatch_semaphore_create(0);
        last = kCMTimeInvalid;
    }
    return self;
}

- (void)captureOutput:(AVCaptureOutput *)unused didOutputSampleBuffer:(CMSampleBufferRef)buffer
       fromConnection:(AVCaptureConnection *)connection {
    if (failed || meter.count == FRAMES) return;
    const AudioStreamBasicDescription *fmt = CMAudioFormatDescriptionGetStreamBasicDescription(
        CMSampleBufferGetFormatDescription(buffer));
    CMTime time = CMSampleBufferGetPresentationTimeStamp(buffer);
    CMBlockBufferRef bytes = CMSampleBufferGetDataBuffer(buffer);
    CMItemCount count = CMSampleBufferGetNumSamples(buffer);
    if (!fmt || !bytes || fmt->mSampleRate != RATE || fmt->mChannelsPerFrame != 1 ||
        fmt->mFormatID != kAudioFormatLinearPCM || !(fmt->mFormatFlags & kAudioFormatFlagIsFloat) ||
        (fmt->mFormatFlags & kAudioFormatFlagIsBigEndian) || fmt->mBytesPerFrame != 4 ||
        fmt->mBitsPerChannel != 32 || count < 1 || count > RATE ||
        CMBlockBufferGetDataLength(bytes) != (size_t)count*sizeof(float) || !CMTIME_IS_NUMERIC(time) ||
        (CMTIME_IS_VALID(last) && fabs(CMTimeGetSeconds(CMTimeSubtract(time,last))) > 3.0/RATE)) {
        failed = true;
    } else {
        // Allow timestamp rounding of up to three samples at buffer boundaries.
        last = CMTimeAdd(time, CMTimeMake(count,RATE));
        float chunk[1024];
        for (int i=0; i<count && !failed && meter.count<FRAMES; i+=1024) {
            int n = (int)MIN(count-i,1024);
            if (CMBlockBufferCopyDataBytes(bytes,i*sizeof(float),n*sizeof(float),chunk)) {
                failed = true;
                break;
            }
            for (int j=0; j<n && meter.count<FRAMES; j++) {
                if (!sample(&meter,chunk[j])) { failed=true; break; }
            }
            memset_s(chunk,sizeof(chunk),0,sizeof(chunk));
        }
    }
    if (failed || meter.count == FRAMES) dispatch_semaphore_signal(done);
}
@end

static bool measure(bool ac, double db[METRICS]) {
    if (!permission()) { puts("No microphone permission."); return false; }
    AVCaptureDeviceDiscoverySession *scan = [AVCaptureDeviceDiscoverySession
        discoverySessionWithDeviceTypes:@[AVCaptureDeviceTypeMicrophone]
        mediaType:AVMediaTypeAudio position:AVCaptureDevicePositionUnspecified];
    AVCaptureDevice *mic = nil;
    for (AVCaptureDevice *device in scan.devices) {
        if (device.transportType != kAudioDeviceTransportTypeBuiltIn || !device.connected) continue;
        if (mic) { puts("Multiple internal microphones found."); return false; }
        mic = device;
    }
    if (!mic) { puts("No built-in microphone detected."); return false; }
    AVCaptureDeviceInput *input = [AVCaptureDeviceInput deviceInputWithDevice:mic error:nil];
    AVCaptureSession *session = [AVCaptureSession new];
    AVCaptureAudioDataOutput *output = [AVCaptureAudioDataOutput new];
    output.audioSettings = @{AVFormatIDKey:@(kAudioFormatLinearPCM), AVSampleRateKey:@(RATE),
        AVNumberOfChannelsKey:@1, AVLinearPCMBitDepthKey:@32, AVLinearPCMIsFloatKey:@YES,
        AVLinearPCMIsBigEndianKey:@NO, AVLinearPCMIsNonInterleaved:@NO};
    if (!input || ![session canAddInput:input]) return false;
    [session addInput:input];
    if (![session canAddOutput:output]) return false;
    [session addOutput:output];
    dispatch_queue_t queue = dispatch_queue_create("eyelinux.narrow", DISPATCH_QUEUE_SERIAL);
    Reader *reader = [Reader new];
    [output setSampleBufferDelegate:reader queue:queue];
    puts("Please stay quiet. Starting in three seconds.");
    sleep(3);
    if (!power_ok(ac)) return false;
    puts("Measuring for ten seconds.");
    [session startRunning];
    bool complete = false;
    for (int i=0; i<30 && session.running && power_ok(ac); i++) {
        if (!dispatch_semaphore_wait(reader->done,dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC/2))) {
            complete=true;
            break;
        }
    }
    [session stopRunning];
    [output setSampleBufferDelegate:nil queue:NULL];
    dispatch_sync(queue, ^{});
    puts("Microphone stopped.");
    return complete && power_ok(ac) && mic.connected && !reader->failed && summarize(&reader->meter,db);
}

static int choose(const char *prompt, const char *options) {
    char text[16];
    for (;;) {
        puts(prompt);
        if (!fgets(text,sizeof(text),stdin) || text[0]=='q' || !strchr(text,'\n')) exit(1);
        if (strlen(text)==2 && strchr(options,text[0])) return text[0];
    }
}

static void proceed(const char *instruction) {
    puts(instruction);
    puts("Press Return when ready, or type q then Return to stop.");
    char line[16];
    while (fgets(line, sizeof(line), stdin)) {
        if (line[0]=='\n') return;
        if (line[0]=='q' || !strchr(line,'\n')) break;
        puts("Press Return without typing anything to continue.");
    }
    exit(1);
}

static int compare(bool guided) {
    if (!isatty(STDIN_FILENO) || !isatty(STDOUT_FILENO) || geteuid()==0) return 1;
    setbuf(stdout,NULL);
    puts("\nEyelinux idle sound check. No speaker playback. Use q or Ctrl-C to stop.");
    puts("Leave brightness, charger placement, displays and idle conditions unchanged.");
    if (guided) {
        puts("Does the buzz fade on battery and return with the charger?");
        puts("Three short checks. Listen by the keyboard. No talking needed.");
        puts("At each step Return authorizes 10 seconds of built-in mic use after a pause.");
        puts("Only sound levels and your ratings are saved. No audio is stored.");
        puts("Allow microphone access if macOS asks.");
    }
    int mode = guided ? '1' : choose("1  AC, battery, AC (first check)\n2  Original AC, alternate AC, original AC", "12");
    bool mic = guided || choose("l  Listen only\nm  Listen first, then measure with the built-in mic for 10 seconds per step. No audio saved.", "lm")=='m';
    double values[3][METRICS] = {0};
    int scores[3];
    for (int i=0; i<3; i++) {
        bool ac = i!=1 || mode== '2';
        if (guided) {
            const char *action[] = {"1 of 3   Keep your charger plugged in.",
                "2 of 3   Unplug your charger from the laptop now.",
                "3 of 3   Plug the same charger back into the same port now."};
            for (;;) {
                puts("");
                proceed(action[i]);
                for (int j=0; j<5 && !power_ok(ac); j++) sleep(1);
                if (power_ok(ac)) break;
                puts("The Mac has not detected the expected power source yet.");
            }
            puts("Listen for the buzz now. Keep still, I will time the rest.");
            for (int j=15; j>0; j-=5) {
                printf("Settling for %d more seconds...\n",j);
                sleep(5);
            }
            @autoreleasepool {
                if (!measure(ac,values[i])) {
                    puts("Measurement stopped. Check permission, input and power. No audio saved.");
                    return 1;
                }
            }
            scores[i] = choose("What did you hear? Type 0 for nothing, 1 for faint, 2 for clear or 3 for loud. Press Return.", "0123")-'0';
            continue;
        }
        const char *label = i!=1 ? "original AC" : ac ? "alternate AC" : "battery (unplug power)";
        printf("\nStep %d of 3. Use %s. Let it settle for 15 seconds.\n",i+1,label);
        puts("Listen near the keyboard from the same position. The microphone is off.");
        for (;;) {
            scores[i] = choose("How loud is the buzz? 0 absent, 1 barely audible, 2 clear, 3 strong.", "0123")-'0';
            if (power_ok(ac)) break;
            puts("Power source mismatch. Check the connection and let it settle.");
        }
        if (mic) {
            choose("Press y then Return to use the built-in mic now, or q to stop.", "y");
            @autoreleasepool {
                if (!measure(ac,values[i])) {
                    puts("Stopped. Check permission, input format, continuity, clipping and power.");
                    return 1;
                }
            }
        }
    }
    FILE *out = fopen("result.json","wx");
    if (!out) return 1;
    fprintf(out,"{\"protocol\":\"%s\",\"ratings\":[%d,%d,%d]", mode=='1' ? "AC-battery-AC" :
            "AC-alt-AC",scores[0],scores[1],scores[2]);
    printf("\nListening scores in order    %d  %d  %d\n",scores[0],scores[1],scores[2]);
    if (mic) {
        const char *labels[] = {"5860", "5856_5864", "60"};
        puts("Frequency      A1     B      A2    mean(A) minus B   (dB)");
        for (int k=0; k<METRICS; k++) {
            double x=values[0][k], y=values[1][k], z=values[2][k];
            printf("%-10s %6.1f %6.1f %6.1f   %+.1f\n",labels[k],x,y,z,(x+z)/2-y);
            fprintf(out,",\"dBFS_%s\":[%.3f,%.3f,%.3f]",labels[k],x,y,z);
        }
        puts("Compare differences within this OS. The microphone cannot locate the source.");
    }
    fputs("}\n",out);
    return fclose(out) != 0;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 2 || (strcmp(argv[1],"--attended") && strcmp(argv[1],"--guided"))) return 1;
        return compare(!strcmp(argv[1],"--guided"));
    }
}
