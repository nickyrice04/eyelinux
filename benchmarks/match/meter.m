// SPDX-License-Identifier: MIT
// M5 Max read-only sampler. Uses the project's SMC reader and the IOReport
// bindings from iLinux/benchmarks/src/powermon.c. Never enumerates users or apps.
// Sample times are in the same CLOCK_MONOTONIC domain as the C test programs.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <IOKit/ps/IOPowerSources.h>
#include <mach/mach.h>
#include <math.h>
#include <signal.h>
#include <dlfcn.h>
#define main smc_tool_main
#include "../src/smcread.c"
#undef main

typedef struct IOReportSubscription *IOReportSubscriptionRef;
typedef CFDictionaryRef (*CopyChannelsInGroup_t)(CFStringRef, CFStringRef, uint64_t, uint64_t, uint64_t);
typedef void (*MergeChannels_t)(CFDictionaryRef, CFDictionaryRef, CFTypeRef);
typedef IOReportSubscriptionRef (*CreateSubscription_t)(void *, CFMutableDictionaryRef, CFMutableDictionaryRef *, uint64_t, CFTypeRef);
typedef CFDictionaryRef (*CreateSamples_t)(IOReportSubscriptionRef, CFMutableDictionaryRef, CFTypeRef);
typedef CFDictionaryRef (*CreateSamplesDelta_t)(CFDictionaryRef, CFDictionaryRef, CFTypeRef);
typedef int64_t (*SimpleGetIntegerValue_t)(CFDictionaryRef, int32_t);
typedef CFStringRef (*ChannelGetStr_t)(CFDictionaryRef);
typedef int32_t (*StateGetCount_t)(CFDictionaryRef);
typedef CFStringRef (*StateGetNameForIndex_t)(CFDictionaryRef, int32_t);
typedef int64_t (*StateGetResidency_t)(CFDictionaryRef, int32_t);

static CopyChannelsInGroup_t pCopyChannelsInGroup;
static MergeChannels_t pMergeChannels;
static CreateSubscription_t pCreateSubscription;
static CreateSamples_t pCreateSamples;
static CreateSamplesDelta_t pCreateSamplesDelta;
static SimpleGetIntegerValue_t pSimpleGetIntegerValue;
static ChannelGetStr_t pGetGroup, pGetSubGroup, pGetName, pGetUnit;
static StateGetCount_t pStateGetCount;
static StateGetNameForIndex_t pStateGetName;
static StateGetResidency_t pStateGetResidency;

static int load(void) {
    void *h = dlopen("/usr/lib/libIOReport.dylib", RTLD_NOW);
    if (!h) { fprintf(stderr, "powermon: cannot load libIOReport: %s\n", dlerror()); return -1; }
#define L(var, sym) if (!(var = dlsym(h, sym))) { fprintf(stderr, "powermon: missing %s\n", sym); return -1; }
    L(pCopyChannelsInGroup, "IOReportCopyChannelsInGroup")
    L(pMergeChannels, "IOReportMergeChannels")
    L(pCreateSubscription, "IOReportCreateSubscription")
    L(pCreateSamples, "IOReportCreateSamples")
    L(pCreateSamplesDelta, "IOReportCreateSamplesDelta")
    L(pSimpleGetIntegerValue, "IOReportSimpleGetIntegerValue")
    L(pGetGroup, "IOReportChannelGetGroup")
    L(pGetSubGroup, "IOReportChannelGetSubGroup")
    L(pGetName, "IOReportChannelGetChannelName")
    L(pGetUnit, "IOReportChannelGetUnitLabel")
    L(pStateGetCount, "IOReportStateGetCount")
    L(pStateGetName, "IOReportStateGetNameForIndex")
    L(pStateGetResidency, "IOReportStateGetResidency")
#undef L
    return 0;
}

static void cfstr(CFStringRef s, char *buf, size_t n) {
    buf[0] = 0;
    if (s) CFStringGetCString(s, buf, (CFIndex)n, kCFStringEncodingUTF8);
}

static double now(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

typedef struct {
    const char *label, *prefix;
    double mhz[32], active, total, weighted, unresolved, peak, off;
    int n, cores;
} zone;
static zone zones[] = {{"m0","MCPU0"},{"m1","MCPU1"},{"p","PCPU"},{"gpu","GPUPH"}};
static const char *energy[] = {"CPU Energy","GPU Energy","DRAM","AMCC","DCS",
                               "DISP","DISPEXT","ANE","AVE","AVD","FAB","AFR"};
static const char *label[] = {"cpu_W","gpu_W","dram_W","amcc_W","dcs_W",
                              "disp_W","ext_W","ane_W","ave_W","avd_W","fab_W","afr_W"};
enum { NE = sizeof(energy)/sizeof(*energy) };
static const char *keys[] = {"PSTR","PDBR","PHPC","PDTR","PTHS","PPSM","P3F2","PPSC",
                             "TCMb","TCDX","TCHP","F0Ac","F1Ac","F0Tg","F1Tg",NULL};
static volatile sig_atomic_t stopped;
static void stop(int sig) { (void)sig; stopped = 1; }
static void number(const char *name, double x) {
    printf(",\"%s\":",name);
    if (isfinite(x)) printf("%.6f", x); else printf("null");
}
static void states(void) {
    // M5 Max only. Read frequencies only, never store the voltage entries.
    io_registry_entry_t r = IORegistryEntryFromPath(kIOMainPortDefault,"IODeviceTree:/arm-io/pmgr");
    if (!r) return;
    CFStringRef props[] = {CFSTR("voltage-states22-sram"), CFSTR("voltage-states23-sram"),
                           CFSTR("voltage-states5-sram"), CFSTR("voltage-states9-sram")};
    int expected[] = {15,15,20,14};
    for (int z=0; z<4; z++) {
        CFDataRef d = IORegistryEntryCreateCFProperty(r,props[z],NULL,0);
        if (!d) continue;
        if (CFGetTypeID(d)==CFDataGetTypeID() && CFDataGetLength(d)==8*expected[z]) {
            const uint8_t *p = CFDataGetBytePtr(d);
            zone *q = &zones[z];
            for (int i=0; i<expected[z]; i++) {
                uint32_t f;
                memcpy(&f,p+i*8,4);
                double mhz = f/(z==3 ? 1e6 : 1e3);
                if (mhz > 6000 || (i && mhz <= q->mhz[i-1])) break;
                q->mhz[i] = mhz;
                if (i+1==expected[z]) q->n=expected[z];
            }
        }
        CFRelease(d);
    }
    IOObjectRelease(r);
}
static void channels(CFDictionaryRef delta, double dt) {
    double joules[NE]={0};
    int count[NE]={0};
    for (int z=0; z<4; z++) {
        zone *q=&zones[z];
        q->active=q->total=q->weighted=q->unresolved=q->peak=q->off=q->cores=0;
    }
    CFArrayRef list=CFDictionaryGetValue(delta,CFSTR("IOReportChannels"));
    if (!list) return;
    for (CFIndex i=0; i<CFArrayGetCount(list); i++) {
        CFDictionaryRef c=CFArrayGetValueAtIndex(list,i);
        char name[96], g[64], st[64];
        cfstr(pGetName(c),name,sizeof(name));
        cfstr(pGetGroup(c),g,sizeof(g));
        if (!strcmp(g,"Energy Model")) {
            for (int k=0; k<NE; k++) if (!strcmp(name,energy[k])) {
                char unit[12]; cfstr(pGetUnit(c),unit,sizeof(unit));
                double scale=!strcmp(unit,"mJ")?1e-3:!strcmp(unit,"uJ")?1e-6:
                             !strcmp(unit,"nJ")?1e-9:NAN;
                int64_t v=pSimpleGetIntegerValue(c,0);
                joules[k] += v<0 ? NAN : v*scale;
                count[k]++;
            }
            continue;
        }
        for (int z=0; z<4; z++) {
            zone *q=&zones[z];
            if (strncmp(name,q->prefix,strlen(q->prefix))) continue;
            q->cores++;
            for (int s=0; s<pStateGetCount(c); s++) {
                double t=pStateGetResidency(c,s);
                if (t<=0) continue;
                cfstr(pStateGetName(c,s),st,sizeof(st));
                q->total+=t;
                if (!strcmp(st,"OFF") || !strcmp(st,"DOWN")) { q->off+=t; continue; }
                if (!strcmp(st,"IDLE")) continue;
                int v=-1,p=-1;
                if (z==3) {
                    if (sscanf(st,"P%d",&v)!=1 || v<=0) v=-1;
                } else if (sscanf(st,"V%dP%d",&v,&p)!=2 || p+v+1!=q->n) v=-1;
                if (v<0 || v>=q->n) { q->unresolved+=t; continue; }
                q->active+=t;
                q->weighted+=t*q->mhz[v];
                q->peak=fmax(q->peak,q->mhz[v]);
            }
        }
    }
    for (int k=0; k<NE; k++) number(label[k],count[k]==1 ? joules[k]/dt : NAN);
    for (int z=0; z<4; z++) {
        zone *q=&zones[z];
        int ok=q->total>0 && q->cores==(z==3 ? 1:6) && !q->unresolved && q->n;
        char name[40];
#define OUT(suffix,x) snprintf(name,sizeof(name),"%s_" suffix,q->label); number(name,ok?(x):NAN)
        OUT("busy",q->active/q->total);
        OUT("off",q->off/q->total);
        OUT("mhz",q->active ? q->weighted/q->active : NAN);
        OUT("top",q->active ? q->peak : NAN);
#undef OUT
    }
}
static int ac_power(void) {
    CFTypeRef i=IOPSCopyPowerSourcesInfo();
    if (!i) return -1;
    CFStringRef s=IOPSGetProvidingPowerSourceType(i);
    int ac=-1;
    if (s && CFEqual(s,CFSTR("AC Power"))) ac=1;
    if (s && CFEqual(s,CFSTR("Battery Power"))) ac=0;
    CFRelease(i);
    return ac;
}

// Optional desktop comparison only. Read numeric properties individually.
// Never copy the whole battery registry or emit strings from its properties.
static double scalar(io_service_t supply, CFStringRef key) {
    CFTypeRef x=IORegistryEntryCreateCFProperty(supply,key,kCFAllocatorDefault,0);
    if (!x) return NAN;
    double v=NAN;
    if (CFGetTypeID(x)==CFNumberGetTypeID())
        CFNumberGetValue((CFNumberRef)x,kCFNumberDoubleType,&v);
    else if (CFGetTypeID(x)==CFBooleanGetTypeID())
        v=CFBooleanGetValue((CFBooleanRef)x)?1:0;
    CFRelease(x);
    return v;
}
static void battery_stats(io_service_t supply) {
    double mv=scalar(supply,CFSTR("Voltage"));
    double ma=scalar(supply,CFSTR("Amperage"));
    number("capacity_pct",scalar(supply,CFSTR("CurrentCapacity")));
    // Gauge counters are a cross-check only. Do not interpret a raw count
    // as a percentage, or instantaneous current as a whole interval.
    number("raw_charge",scalar(supply,CFSTR("AppleRawCurrentCapacity")));
    number("raw_full",scalar(supply,CFSTR("AppleRawMaxCapacity")));
    double instant=scalar(supply,CFSTR("InstantAmperage"));
    number("instant_A",fabs(instant)<30000 ? instant/1000:NAN);
    number("charging",scalar(supply,CFSTR("IsCharging")));
    number("external",scalar(supply,CFSTR("ExternalConnected")));
    // Current can be smoothed or unavailable. Keep it separate from PSTR.
    number("pack_V",mv>=5000 && mv<30000 ? mv/1000:NAN);
    number("pack_A",fabs(ma)<30000 ? ma/1000:NAN);
}
static void host_load(void) {
    host_cpu_load_info_data_t c; mach_msg_type_number_t n=HOST_CPU_LOAD_INFO_COUNT;
    vm_statistics64_data_t v; mach_msg_type_number_t m=HOST_VM_INFO64_COUNT;
    static mach_port_t host;
    if (!host) host=mach_host_self();
    if (host_statistics(host,HOST_CPU_LOAD_INFO,(host_info_t)&c,&n)==KERN_SUCCESS) {
        printf(",\"ticks\":[%u,%u,%u,%u]", c.cpu_ticks[CPU_STATE_USER],
               c.cpu_ticks[CPU_STATE_SYSTEM],c.cpu_ticks[CPU_STATE_IDLE],c.cpu_ticks[CPU_STATE_NICE]);
    }
    if (host_statistics64(host,HOST_VM_INFO64,(host_info64_t)&v,&m)==KERN_SUCCESS) {
        printf(",\"faults\":%llu,\"pageins\":%llu,\"swapins\":%llu,\"swapouts\":%llu,"
               "\"compressions\":%llu,\"decompressions\":%llu,\"compressed_pages\":%u,"
               "\"free_pages\":%u",v.faults,v.pageins,v.swapins,v.swapouts,
               v.compressions,v.decompressions,v.compressor_page_count,v.free_count);
    }
}
int main(int argc, char **argv) {
    int desktop=argc==4 && !strcmp(argv[3],"--desktop");
    if (argc!=3 && !desktop) {fprintf(stderr,"usage: meter interval_ms samples (0 for stream) [--desktop]\n");return 2;}
    int ms=atoi(argv[1]), limit=atoi(argv[2]);
    if (ms<100 || ms>10000 || limit<0) return 2;
    signal(SIGTERM,stop); signal(SIGINT,stop);
    @autoreleasepool {
        if (load()) return 1;
        io_service_t supply=desktop?IOServiceGetMatchingService(kIOMainPortDefault,
                                                               IOServiceMatching("AppleSmartBattery")):0;
        if (desktop && !supply) return 1;
        states();
        io_service_t smc=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("AppleSMC"));
        io_connect_t conn;
        if (!smc || IOServiceOpen(smc,mach_task_self(),0,&conn)!=KERN_SUCCESS) return 1;
        CFDictionaryRef e=pCopyChannelsInGroup(CFSTR("Energy Model"),NULL,0,0,0);
        CFDictionaryRef c=pCopyChannelsInGroup(CFSTR("CPU Stats"),CFSTR("CPU Core Performance States"),0,0,0);
        CFDictionaryRef g=pCopyChannelsInGroup(CFSTR("GPU Stats"),CFSTR("GPU Performance States"),0,0,0);
        if (!e || !c || !g) return 1;
        CFMutableDictionaryRef want=CFDictionaryCreateMutableCopy(NULL,0,e), subbed=NULL;
        pMergeChannels(want,c,NULL); pMergeChannels(want,g,NULL);
        IOReportSubscriptionRef sub=pCreateSubscription(NULL,want,&subbed,0,NULL);
        if (!sub || !subbed) return 1;
        CFDictionaryRef prev=pCreateSamples(sub,subbed,NULL);
        if (!prev) return 1;
        double t0=now(), next=t0;
        void *ds=dlopen("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices",RTLD_LAZY);
        int (*brightness)(CGDirectDisplayID,float*)=ds?dlsym(ds,"DisplayServicesGetBrightness"):NULL;
        CGDirectDisplayID display=CGMainDisplayID();
        for(int i=0;!stopped && (!limit || i<limit);i++) @autoreleasepool {
            next+=ms*1e-3;
            double wait=next-now();
            if (wait>0) usleep((useconds_t)(wait*1e6));
            if (stopped) break;
            CFDictionaryRef cur=pCreateSamples(sub,subbed,NULL);
            double t=now(), dt=t-t0;
            if (!cur || dt<=0) return 1;
            if (t-next>ms*1e-3) next=t;
            CFDictionaryRef d=pCreateSamplesDelta(prev,cur,NULL);
            if (!d) return 1;
            printf("{\"t\":%.9f,\"dt\":%.6f,\"thermal\":%ld,\"ac\":%d",t,dt,
                   (long)[NSProcessInfo processInfo].thermalState,ac_power());
            for (int k=0;keys[k];k++) {
                double x;
                number(keys[k],read_key(conn,keys[k],&x)==0 ? x:NAN);
            }
            float b;
            number("brightness",brightness && brightness(display,&b)==0 ? b:NAN);
            number("screen_asleep",CGDisplayIsAsleep(display));
            if (supply) battery_stats(supply);
            host_load();
            channels(d,dt);
            number("sample_ms",(now()-t)*1000);
            puts("}"); fflush(stdout);
            CFRelease(prev); CFRelease(d); prev=cur; t0=t;
        }
        IOServiceClose(conn); IOObjectRelease(smc);
        if (supply) IOObjectRelease(supply);
        CFRelease(prev); CFRelease(want); CFRelease(e); CFRelease(c); CFRelease(g);
    }
    return 0;
}
