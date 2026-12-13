// SPDX-License-Identifier: MIT
// Reuse the exact host, shader and correctness code of the submission test.
// A 120 Hz scheduled service loop, not a claim about scanout or input latency.
// Usage: pace SECONDS CPU_WORKERS default|background|interactive GPU_CHAINS [--software]
#define _GNU_SOURCE
#define main submission_tool_main
#if defined(__APPLE__)
#include "submit/metal.m"
#include <mach/mach_time.h>
#include <pthread/qos.h>
#elif defined(PACE_CPU_ONLY)
#include "submit/mock.c"
#else
#include "submit/vulkan.c"
#endif
#undef main
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <sys/resource.h>
#include <unistd.h>

#define SECOND 1000000000ULL
enum { HZ=120, MAX_WORKERS=12, ROW=8192, ROUNDS=32, VARIANTS=8 };
enum Policy { NORMAL, BACKGROUND, INTERACTIVE };
typedef struct {
    _Alignas(128) _Atomic uint64_t blocks;
    unsigned lane;
    enum Policy policy;
    uint32_t result;
} Worker;
static _Atomic bool halt;
static _Atomic uint64_t begin_ns;
static _Atomic unsigned ready_count;
static uint32_t expect[VARIANTS], small[VARIANTS];
static volatile uint32_t inputs[VARIANTS];

static uint64_t monotonic(void) { return ns(CLOCK_MONOTONIC); }
#ifdef __APPLE__
static mach_timebase_info_data_t timebase;
#endif
static void until(uint64_t goal) {
#ifdef __APPLE__
    uint64_t t=monotonic();
    if (goal>t) {
        uint64_t ticks=(goal-t)*timebase.denom/timebase.numer;
        kern_return_t k=mach_wait_until(mach_absolute_time()+ticks);
        if (k!=KERN_SUCCESS && k!=KERN_ABORTED) fail("mach wait");
    }
#else
    struct timespec t={(time_t)(goal/SECOND), (long)(goal%SECOND)};
    int r;
    do r=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,NULL); while (r==EINTR);
    if (r) fail("timer");
#endif
}

// Fixed integer work, unsigned modulo arithmetic. Multiple salts, no input data.
__attribute__((noinline))
static uint32_t block(uint32_t seed, unsigned n) {
    _Alignas(64) uint32_t data[ROW];
    for (unsigned i=0; i<n; ++i) data[i]=seed+0x7f4a7c15u*i;
    for (uint32_t j=1; j<=ROUNDS; ++j) {
        for (unsigned i=0; i<n; ++i) {
            uint32_t x=data[i];
            x=(x^(x>>16))*0x7feb352du;
            x=(x^(x>>15))*0x846ca68bu;
            data[i]=x+j;
        }
    }
    uint32_t result=0;
    for (unsigned i=0; i<n; ++i) result+=data[i];
    return result;
}
static void *cpu_work(void *arg) {
    Worker *w=arg;
    if (w->policy!=NORMAL) {
#ifdef __APPLE__
        if (pthread_set_qos_class_self_np(QOS_CLASS_BACKGROUND,0)) fail("worker QoS");
#else
        if (setpriority(PRIO_PROCESS,0,10)) fail("worker nice");
#endif
    }
    atomic_fetch_add(&ready_count,1);
    while (!atomic_load(&begin_ns)) until(monotonic()+1000000);
    until(atomic_load(&begin_ns));
    uint64_t done=0;
    uint32_t digest=0;
    while (!atomic_load_explicit(&halt,memory_order_relaxed)) {
        unsigned k=(done+w->lane)%VARIANTS;
        uint32_t word=block(inputs[k],ROW);
        if (word!=expect[k]) fail("CPU block mismatch");
        digest=digest*16777619u ^ word;
        ++done;
        atomic_store_explicit(&w->blocks,done,memory_order_relaxed);
    }
    w->result=digest;
    return NULL;
}
static int ascending(const void *a,const void *b) {
    uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;
    return (x>y)-(x<y);
}
static void percentiles(const char *name, uint64_t *x, unsigned n) {
    qsort(x,n,sizeof(*x),ascending);
    printf(",\"%s_us\":[%.3f,%.3f,%.3f,%.3f]",name,x[(n-1)/2]/1e3,
           x[(n*95+99)/100-1]/1e3,x[(n*99+99)/100-1]/1e3,x[n-1]/1e3);
}
static unsigned arg_count(const char *s,unsigned max) {
    char *end=NULL;
    unsigned long v=strtoul(s,&end,10);
    if (!s[0] || !end || *end || v>max) fail("out-of-range argument");
    return (unsigned)v;
}

// Short and long milestones on the same worker. The supervisor lets the
// process rest before the first block and keeps a separate post-work tail.
static int fixed_cost(const char *mode) {
    bool background=!strcmp(mode,"background");
#ifdef __APPLE__
    qos_class_t qos=QOS_CLASS_UNSPECIFIED;
    if (background) qos=QOS_CLASS_BACKGROUND;
    else if (!strcmp(mode,"interactive")) qos=QOS_CLASS_USER_INTERACTIVE;
    else if (!strcmp(mode,"utility")) qos=QOS_CLASS_UTILITY;
    else if (strcmp(mode,"default")) fail("fixed policy");
    if (qos!=QOS_CLASS_UNSPECIFIED && pthread_set_qos_class_self_np(qos,0)) fail("fixed QoS");
#else
    if (background) {
        if (setpriority(PRIO_PROCESS,0,10) || getpriority(PRIO_PROCESS,0)!=10) fail("fixed nice");
    } else if (strcmp(mode,"default")) fail("fixed Linux policy");
#endif
    const uint32_t check[]={2494026416u,2328116563u,2176839755u,516670331u,
                             4113660931u,493763133u,3109234379u,3328982043u};
    for (unsigned k=0;k<VARIANTS;++k) inputs[k]=0x7b627939u+0x9e3779b9u*k;
    const unsigned checkpoints[]={8,64,512,4096,32768,131072};
    enum { N=sizeof(checkpoints)/sizeof(checkpoints[0]) };
    uint64_t elapsed[N],consumed[N];
    printf("{\"event\":\"ready\",\"mode\":\"%s\",\"version\":1}\n",mode);
    fflush(stdout);
    char gate[16];
    if (!fgets(gate,sizeof(gate),stdin) || strcmp(gate,"go\n")) fail("fixed gate");
    puts("{\"event\":\"start\"}");fflush(stdout);
    uint32_t checksum=0;
    unsigned done=0;
    uint64_t cpu=thread_now(),start=now();
    for (unsigned i=0;i<N;i++) {
        while (done<checkpoints[i]) {
            unsigned k=done%VARIANTS;
            uint32_t out=block(inputs[k],ROW);
            if (out!=check[k]) fail("fixed block");
            checksum=checksum*16777619u^out;
            done++;
        }
        elapsed[i]=now()-start;
        consumed[i]=thread_now()-cpu;
    }
    puts("{\"event\":\"end\"}");fflush(stdout);
    if (!fgets(gate,sizeof(gate),stdin) || strcmp(gate,"done\n")) fail("fixed drain");
    for (unsigned i=0;i<N;i++)
        printf("{\"blocks\":%u,\"elapsed_ns\":%" PRIu64 ",\"thread_ns\":%" PRIu64 "}\n",
               checkpoints[i],elapsed[i],consumed[i]);
    printf("{\"event\":\"complete\",\"checksum\":%u}\n",checksum);
    return fflush(stdout) || ferror(stdout);
}

static int run_paced(int argc, char **argv) {
    if (argc==3 && !strcmp(argv[1],"--fixed")) return fixed_cost(argv[2]);
    if (argc!=5 && argc!=6) fail("pace seconds workers default|background|interactive chains [--software]");
    const unsigned seconds=arg_count(argv[1],60), ncpu=arg_count(argv[2],MAX_WORKERS);
    enum Policy policy=NORMAL;
    if (!strcmp(argv[3],"interactive")) policy=INTERACTIVE;
    else if (!strcmp(argv[3],"background")) policy=BACKGROUND;
    else if (strcmp(argv[3],"default")) fail("unknown policy");
    const unsigned chains=arg_count(argv[4],8);
    const bool software=argc==6 && !strcmp(argv[5],"--software");
    if (!seconds || (argc==6 && !software) || (software && (!chains || seconds>2))) fail("duration/backend");
#ifdef PACE_CPU_ONLY
    if (chains) fail("CPU build, no GPU");
#endif
#ifdef __APPLE__
    if (software || mach_timebase_info(&timebase)!=KERN_SUCCESS) fail("unavailable backend");
    if (policy==INTERACTIVE && pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE,0))
        fail("foreground QoS");
#endif
    const unsigned words=(software ? 4096 : MAX_BYTES)/4;
    Info info={0};
    Device *dev=NULL;
    uint32_t *reference[2]={NULL,NULL}, checkwords[2]={0};
    if (chains) {
        dev=open_device(&info,software,false);
        if (!dev || !info.mapping) fail("no GPU");
        for (int k=0;k<2;++k) {
            reference[k]=malloc(allocation(words));
            if (!reference[k]) fail("oracle allocation");
            Params p=make_params(words,100+k);
            checkwords[k]=oracle(reference[k],words,p,STEPS);
            uint64_t w,r;
            replay(dev,info.mapping,reference[k],words,p,BATCH,STEPS,&w,&r);
        }
    }
    for (unsigned k=0;k<VARIANTS;k++) {
        inputs[k]=0x7b627939u+0x9e3779b9u*k;
        expect[k]=block(inputs[k],ROW);
        small[k]=block(inputs[k],ROW/8);
    }
    Worker workers[MAX_WORKERS]={0};
    pthread_t threads[MAX_WORKERS];
    for (unsigned c=0;c<ncpu;c++) {
        workers[c].lane=c;
        workers[c].policy=policy;
        if (pthread_create(&threads[c],NULL,cpu_work,&workers[c])) fail("worker start");
    }
    uint64_t limit=monotonic()+2*SECOND;
    while (atomic_load(&ready_count)!=ncpu) {
        if (monotonic()>limit) fail("worker readiness");
        until(monotonic()+1000000);
    }
    uint64_t start=monotonic()+50000000, last=start, prior_blocks=0;
    atomic_store(&begin_ns,start);
    unsigned submitted=0, serviced=0, misses=0, missed_slots=0;
    uint64_t jitter[HZ*60], response[HZ*60], gpu[HZ*60];
    printf("{\"type\":\"pace\",\"version\":1,\"seconds\":%u,\"workers\":%u,\"policy\":\"%s\","
           "\"chains\":%u,\"backend\":\"%s\",\"bytes\":%u,\"hz\":%u,\"begin_ns\":%" PRIu64
           ",\"cpu_checks\":[",seconds,ncpu,argv[3],chains,chains?info.backend:"cpu",chains?words*4:0,HZ,start);
    for (int i=0;i<VARIANTS;i++) printf("%s%u",i?",":"",expect[i]);
    printf("],\"gpu_checks\":[%u,%u]}\n",checkwords[0],checkwords[1]);
    fflush(stdout);
    for (unsigned sec=0;sec<seconds;sec++) {
        unsigned count=0,miss=0,skipped=0;
        for (unsigned tick=sec*HZ; tick<(sec+1)*HZ; tick++) {
            uint64_t target=start+(uint64_t)tick*SECOND/HZ, due=start+(uint64_t)(tick+1)*SECOND/HZ;
            until(target);
            uint64_t awake=monotonic();
            if (awake>=due) {skipped++;continue;}
            jitter[serviced]=awake>=target ? awake-target:0;
            unsigned k=tick%VARIANTS;
            if (block(inputs[k],ROW/8)!=small[k]) fail("foreground work mismatch");
            uint64_t elapsed=0;
            for (unsigned i=0;i<chains;++i) {
                unsigned v=submitted%2;
                Params p=make_params(words,100+v);
                memcpy(info.mapping+p.offset,reference[v]+p.offset,words*sizeof(uint32_t));
                Timing t=dispatch_chain(dev,BATCH,p,STEPS);
                elapsed+=t.host;
                // Alternate two references. Check every stage after completion and
                // do a full array and guard check at each second boundary.
                for (unsigned j=1;j<=STEPS;++j) {
                    unsigned at=p.offset+j*p.stride+(tick*73u+j*191u+i)%words;
                    if (info.mapping[at]!=reference[v][at]) fail("stage mismatch");
                }
                ++submitted;
            }
            gpu[serviced]=elapsed;
            uint64_t done=monotonic();
            response[serviced]=done-target;
            if (done>due) miss++;
            serviced++;
            count++;
        }
        until(start+(uint64_t)(sec+1)*SECOND);
        uint64_t t=monotonic(),total=0;
        if (sec+1==seconds) atomic_store(&halt,true);
        for (unsigned c=0;c<ncpu;c++) total+=atomic_load(&workers[c].blocks);
        if (chains && submitted) verify(reference[(submitted-1)%2],info.mapping,words);
        if (!count) fail("no serviced ticks");
        printf("{\"type\":\"rate\",\"s\":%u,\"t_ns\":%" PRIu64 ",\"dt_ns\":%" PRIu64
               ",\"blocks\":%" PRIu64 ",\"ticks\":%u,\"miss\":%u,\"skipped\":%u}\n",
               sec+1,t,t-last,total-prior_blocks,count,miss,skipped);
        fflush(stdout);
        prior_blocks=total;last=t;misses+=miss;missed_slots+=skipped;
    }
    for (unsigned c=0;c<ncpu;c++) {
        if (pthread_join(threads[c],NULL)) fail("worker join");
        uint32_t digest=0;
        uint64_t runs=atomic_load(&workers[c].blocks);
        for (uint64_t j=0;j<runs;j++) digest=digest*16777619u ^ expect[(j+c)%VARIANTS];
        if (!runs || workers[c].result!=digest) fail("worker checksum");
    }
    if (dev) close_device(dev);
    free(reference[0]);free(reference[1]);
    printf("{\"type\":\"complete\",\"serviced\":%u,\"skipped\":%u,\"miss\":%u,\"chains\":%u,"
           "\"elapsed_ns\":%" PRIu64 ",\"blocks\":%" PRIu64,serviced,missed_slots,misses,
           submitted,last-start,prior_blocks);
    percentiles("wakeup",jitter,serviced);
    percentiles("response",response,serviced);
    if (chains) percentiles("gpu_host",gpu,serviced);
    puts("}");
    return fflush(stdout) || ferror(stdout);
}
int main(int argc, char **argv) {
#ifdef __APPLE__
    @autoreleasepool { return run_paced(argc,argv); }
#else
    return run_paced(argc,argv);
#endif
}
