// SPDX-License-Identifier: MIT
// Read public display-link times on the main screen. No window or drawing.
// One deliberate wait affects this probe's own run loop only.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

enum { Limit=180, StallAfter=24 };
static double presented[Limit], target[Limit], received[Limit];
static int count;
@interface Observer : NSObject
- (void)sample:(CADisplayLink *)sender;
@end
@implementation Observer
- (void)sample:(CADisplayLink *)sender {
    if (count>=Limit) return;
    received[count]=CACurrentMediaTime();
    presented[count]=sender.timestamp;
    target[count]=sender.targetTimestamp;
    count++;
    if (count==StallAfter) [NSThread sleepForTimeInterval:0.150];
}
@end

static int compare(const void *a, const void *b) {
    double x=*(const double *)a, y=*(const double *)b;
    return (x>y)-(x<y);
}

int main(void) {
    @autoreleasepool {
        if (@available(macOS 14.0,*)) {
            NSScreen *screen=[NSScreen mainScreen];
            if (!screen) { fprintf(stderr,"no main screen\n"); return 2; }
            Observer *observer=[Observer new];
            CADisplayLink *link=[screen displayLinkWithTarget:observer selector:@selector(sample:)];
            [link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSDefaultRunLoopMode];
            NSDate *deadline=[NSDate dateWithTimeIntervalSinceNow:2.5];
            while (count<Limit && [deadline timeIntervalSinceNow]>0)
                [NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode beforeDate:deadline];
            [link invalidate];
            if (count<StallAfter+3) { fprintf(stderr,"insufficient callbacks\n"); return 2; }
            double periods[Limit], gaps[Limit];
            unsigned positive=0;
            for (int i=0;i<count;i++) {
                periods[i]=target[i]-presented[i];
                if (i) gaps[i-1]=presented[i]-presented[i-1];
                if (periods[i]>0) positive++;
            }
            qsort(periods,count,sizeof(double),compare);
            qsort(gaps,count-1,sizeof(double),compare);
            printf("{\"bench\":\"display-link\",\"scope\":\"macos\",\"callbacks\":%d,"
                   "\"positive_periods\":%u,\"median_target_delta_ms\":%.3f,"
                   "\"median_timestamp_step_ms\":%.3f,\"max_timestamp_step_ms\":%.3f,"
                   "\"injected_ms\":150,\"observed_gap_ms\":%.3f}\n",
                   count,positive,1000*periods[count/2],1000*gaps[(count-1)/2],
                   1000*gaps[count-2],1000*(received[StallAfter]-received[StallAfter-1]));
            return 0;
        }
        return 2;
    }
}
