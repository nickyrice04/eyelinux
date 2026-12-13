// SPDX-License-Identifier: MIT
// Selected display and thermal state only. No window content or process list.
#import <AppKit/AppKit.h>
#include <CoreGraphics/CoreGraphics.h>
#include <stdio.h>
#include <sys/sysctl.h>
int main(void) {
    @autoreleasepool {
        CGDirectDisplayID d=CGMainDisplayID();
        CGDisplayModeRef mode=CGDisplayCopyDisplayMode(d);
        NSScreen *screen=NSScreen.screens.firstObject;
        if (!screen || !mode) return 1;
        uint32_t count=0;
        if (CGGetActiveDisplayList(0,NULL,&count)!=kCGErrorSuccess) return 1;
        printf("{\"screens\":%u,\"builtin\":%d,\"asleep\":%d,\"logical\":[%zu,%zu],"
               "\"pixels\":[%zu,%zu],\"display_mode_hz\":%.3f,\"maximum_fps\":%ld,"
               "\"refresh_min_s\":%.9f,\"refresh_max_s\":%.9f,"
               "\"scale\":%.3f,\"thermal\":%ld,\"low_power\":%d",
               count,CGDisplayIsBuiltin(d),CGDisplayIsAsleep(d),
               CGDisplayModeGetWidth(mode),CGDisplayModeGetHeight(mode),
               CGDisplayModeGetPixelWidth(mode),CGDisplayModeGetPixelHeight(mode),
               CGDisplayModeGetRefreshRate(mode),(long)screen.maximumFramesPerSecond,
               screen.minimumRefreshInterval,screen.maximumRefreshInterval,
               screen.backingScaleFactor,(long)[NSProcessInfo processInfo].thermalState,
               (int)[NSProcessInfo processInfo].isLowPowerModeEnabled);
        CGDisplayModeRelease(mode);
        for(int i=0; i<2; i++) {
            const char *keys[]={"physicalcpu","l1icachesize","l1dcachesize","l2cachesize","cpusperl2",NULL};
            for(int j=0;keys[j];j++) {
                char name[80]; snprintf(name,sizeof name,"hw.perflevel%d.%s",i,keys[j]);
                uint64_t value=0; size_t size=sizeof value;
                if (!sysctlbyname(name,&value,&size,NULL,0))
                    printf(",\"tier%d_%s\":%llu",i,keys[j],value);
            }
        }
        puts("}");
    }
}
