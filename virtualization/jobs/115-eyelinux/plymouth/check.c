/* SPDX-License-Identifier: MIT
 * A headless unit test for Plymouth's installed Script plugin, not a boot.
 * The test executable supplies the pixel-display boundary. Script evaluation,
 * PNG loading, the event loop, drawing and the pixel buffer are Plymouth's.
 */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <ply-boot-splash-plugin.h>
#include <ply-image.h>

enum { FW=960, FH=540, MAX_FRAMES=216, LAP=65 };
static int W=1600, H=900, frames=126;
static bool interrupt, delayed, paced, outlined, focus;
static double started, arrived;
static unsigned skipped, pauses;

static double now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) exit(2);
    return t.tv_sec+t.tv_nsec*1e-9;
}
static unsigned detached;
typedef ply_boot_splash_plugin_interface_t *(*plugin_entry)(void);
static ply_boot_splash_plugin_interface_t *api;
static ply_boot_splash_plugin_t *splash;
static ply_pixel_buffer_t *canvas;
static ply_pixel_display_draw_handler_t paint;
static void *paint_data;
static uint64_t expected[MAX_FRAMES];
static unsigned matched, count, draws, phase, polls;
static uint32_t title[FW*FH];

/* This opaque handle is only passed back to our display functions. */
static struct _ply_pixel_display { int unused; } display;

unsigned long ply_pixel_display_get_width(ply_pixel_display_t *d) { (void)d; return W; }
unsigned long ply_pixel_display_get_height(ply_pixel_display_t *d) { (void)d; return H; }
int ply_pixel_display_get_device_scale(ply_pixel_display_t *d) { (void)d; return 1; }
void ply_pixel_display_pause_updates(ply_pixel_display_t *d) { (void)d; }
void ply_pixel_display_unpause_updates(ply_pixel_display_t *d) { (void)d; }

void ply_pixel_display_set_draw_handler(ply_pixel_display_t *d,
                                        ply_pixel_display_draw_handler_t fn, void *data) {
    (void)d;
    paint = fn;
    paint_data = data;
}

/* Compare the entire centred rectangle, ignoring the destination alpha. */
static uint64_t fingerprint(const uint32_t *p, int stride) {
    uint64_t v = UINT64_C(14695981039346656037);
    for (int y=0; y<FH; ++y) {
        for (int x=0; x<FW; ++x)
            v = (v ^ (p[y*stride+x] & 0xffffff)) * UINT64_C(1099511628211);
    }
    return v;
}

static uint64_t current(void) {
    return fingerprint(ply_pixel_buffer_get_argb32_data(canvas) + W*((H-FH)/2)+(W-FW)/2, W);
}

void ply_pixel_display_draw_area(ply_pixel_display_t *d, int x, int y, int w, int h) {
    if (!paint || w <= 0 || h <= 0) return;
    paint(paint_data,canvas,x,y,w,h,d);
    draws++;
    if (matched>=count) return;
    uint64_t frame=current();
    unsigned next=matched;
    /* The timed trial can skip late poses. The full checks require every
     * reference pose in order and are deliberately independent of this. */
    if (paced && !focus && (!outlined || matched>LAP))
        while (next<count && expected[next]!=frame) next++;
    if (next<count && expected[next]==frame) {
        skipped+=next-matched;
        matched=next+1;
        if (matched==count) arrived=now();
    }
}

static ply_image_t *load_frame(const char *dir, const char *prefix, int i) {
    char path[4096];
    int size=snprintf(path,sizeof path,"%s/%s-%d.png",dir,prefix,i);
    if (size<=0 || size >= (int)sizeof path) exit(2);
    ply_image_t *image=ply_image_new(path);
    if (!image || !ply_image_load(image) || ply_image_get_width(image)!=FW ||
        ply_image_get_height(image)!=FH) {
        fprintf(stderr,"cannot decode %s at %d x %d\n",path,FW,FH);
        exit(2);
    }
    return image;
}

static void reference(const char *theme) {
    for (int i=0;i<frames;i++) {
        ply_image_t *image=load_frame(theme,"frame",i);
        uint64_t value = fingerprint(ply_image_get_data(image),FW);
        if (focus && i==frames-1) memcpy(title,ply_image_get_data(image),sizeof title);
        if (!count || value!=expected[count-1]) expected[count++] = value;
        ply_image_free(image);
        /* All outline films end in six identical frames. Every earlier
         * transition has to move, including the two blinks in Iris. */
        if (outlined && count!=(unsigned)(i<frames-6 ? i+1 : frames-5)) {
            fprintf(stderr,"unexpected outline film hold at frame %d, distinct poses %u\n",i,count);
            exit(2);
        }
    }
    /* The initial black canvas can be drawn before the first script refresh. */
    if (count+10<(unsigned)frames || current()!=expected[0]) exit(2);
    matched = 1;
}

/* The session images live outside the boot theme. Decode these without
 * drawing them through Plymouth or requiring an active compositor. */
static void check_zoom(const char *dir, bool focus) {
    for (int i=0;i<=40;i++) {
        ply_image_t *image=load_frame(dir,"zoom",i);
        const uint32_t *pixels=ply_image_get_data(image);
        if (!i && fingerprint(pixels,FW)!=expected[count-1]) {
            fprintf(stderr,"the first zoom frame differs from the Plymouth hold\n");
            exit(2);
        }
        /* Focus pushes all the way into a black pupil. Only Iris lets
         * the desktop show through the final session image. */
        if (focus || i==0 || i==40) {
            unsigned alpha=(focus || i==0) ? 255 : 0;
            for (int j=0;j<FW*FH;j++) {
                if ((pixels[j]>>24)!=alpha) {
                    fprintf(stderr,"wrong opacity at zoom frame %d, pixel %d\n",i,j);
                    exit(2);
                }
                if (focus && i==40 && (pixels[j] & 0xffffff)) {
                    fprintf(stderr,"nonblack Focus exit at pixel %d\n",j);
                    exit(2);
                }
            }
        }
        ply_image_free(image);
    }
    puts(focus ? "Focus session images passed: 41 opaque PNGs, matching hold, black exit"
               : "Iris session images passed: 41 PNGs, opaque matching hold, clear exit");
}

static bool has_prompt(void) {
    const uint32_t *pixels = ply_pixel_buffer_get_argb32_data(canvas);
    for (int i=W*((H+FH)/2); i<W*H; ++i)
        if (pixels[i] & 0xffffff) return true;
    return false;
}

/* A late boot must leave all pixels outside the three glints untouched.
 * Check two consecutive turns to catch a one-shot or sticky animation. */
static bool constellation(double elapsed, bool prompt, bool *complete) {
    static const int positions[3][2]={{544,106},{476,222},{416,158}};
    static unsigned bright[2], dim[2];
    unsigned lit=0;
    const uint32_t *data = ply_pixel_buffer_get_argb32_data(canvas) + W*((H-FH)/2)+(W-FW)/2;
    for (int y=0; y<FH; y++) {
        for (int x=0; x<FW; x++) {
            if (((data[y*W+x]^title[y*FW+x]) & 0xffffff)==0) continue;
            int k=0;
            for (;k<3;k++)
                if (abs(x-positions[k][0])<=16 && abs(y-positions[k][1])<=16) break;
            if (k==3 || prompt) return false;
            lit |= 1u<<k;
        }
    }
    if (phase==0) {
        int cycle=elapsed<3.2?0:1;
        bright[cycle]|=lit;
        dim[cycle]|=(~lit)&7u;
        *complete = bright[0]==7 && bright[1]==7 && dim[0]==7 && dim[1]==7;
    }
    return true;
}

/* Synthetic progress notifications to this process only. Stall the event
 * loop for the same two 320 ms intervals in both arms of the comparison. */
static void sample_clock(void *unused, ply_event_loop_t *loop) {
    (void)unused;
    if (arrived) return;
    double elapsed=now()-started;
    if ((pauses==0 && elapsed>=1.2) || (pauses==1 && elapsed>=(outlined?4.0:2.8))) {
        struct timespec delay={.tv_nsec=320000000};
        if (nanosleep(&delay,NULL)) exit(2);
        pauses++;
        elapsed=now()-started;
    }
    /* Jump to 98% mid-film and stall. Focus must still show every pose. */
    if (paced) {
        double fraction=outlined ? (elapsed<6.5 ? elapsed/6.5 : 1.0) : 0.51;
        if (focus) fraction=elapsed<1.5 ? elapsed/6.5 : 0.98;
        api->on_boot_progress(splash,71.0+elapsed,fraction);
    }
    ply_event_loop_watch_for_timeout(loop,0.04,sample_clock,NULL);
}

/* Observe rendered pixels, independent of the theme's script variables. */
static void sample_fraction(void *unused, ply_event_loop_t *loop) {
    (void)unused;
    static double changed;
    double elapsed=now()-started;
    unsigned pose=matched-1;
    double fraction=0.081;
    if (current()!=expected[pose]) goto fail;
    if (focus) {
        if (phase==0 && pose>=13) {
            phase=1;
            changed=elapsed;
        }
        if (phase==1) {
            fraction=0.01;
            if (elapsed-changed>=0.72) {
                if (pose<=18 || pose>=53) goto fail;
                phase=2;
            }
        }
        if (phase==2) {
            fraction=0.98;
            if (pose>LAP) {
                puts("Focus trace passed: retreat and 98% jump, all poses in order through outline closure");
                ply_event_loop_exit(loop,0);
                return;
            }
        }
        api->on_boot_progress(splash,71.0+elapsed,fraction);
        ply_event_loop_watch_for_timeout(loop,0.04,sample_fraction,NULL);
        return;
    }
    switch (phase) {
        case 0:
            if (pose>13) goto fail;
            if (pose==13) {
                changed=elapsed;
                phase++;
            }
            break;
        case 1: /* Regression must neither unwind nor advance the trace. */
            if (pose!=13) goto fail;
            fraction=0.01;
            if (elapsed-changed>=0.32) {
                fraction=0.201;
                changed=elapsed;
                phase++;
            }
            break;
        case 2:
            if (pose>32) goto fail;
            fraction=0.201;
            if (pose==32) phase++;
            break;
        case 3: /* Repeated estimates must allow the one-second fallback. */
            fraction=0.201;
            if (pose<32 || (pose>32 && elapsed-changed<0.90)) goto fail;
            if (pose>=35) {
                if (elapsed-changed>2.0) goto fail;
                fraction=0.95;
                phase++;
            }
            break;
        case 4:
            /* matched advances only on consecutive fingerprints, so the
             * high estimate must paint the closed outline before the fill. */
            fraction=0.01;
            if (pose>LAP) {
                printf("Plymouth trace passed: 8.1%% -> 13, regression held, "
                       "20.1%% -> 32, stale fallback, 95%% -> closed pose %d before fill\n",LAP);
                ply_event_loop_exit(loop,0);
                return;
            }
            break;
    }
    /* Isolate the older films' fraction controller here. Injecting wall
     * time as well lets the elapsed-time recovery skip the first fill
     * pose after a late guest callback. sample_clock tests that path. */
    api->on_boot_progress(splash,71.0,fraction);
    ply_event_loop_watch_for_timeout(loop,0.04,sample_fraction,NULL);
    return;
fail:
    fprintf(stderr,"Plymouth trace failed phase=%u pose=%u elapsed=%.3f\n",phase,pose,elapsed);
    ply_event_loop_exit(loop,1);
}

static void inspect_canvas(void *unused, ply_event_loop_t *loop) {
    (void)unused;
    bool final = current()==expected[count-1];
    bool prompt = has_prompt();
    if (++polls > 120) goto fail;
    if (focus && arrived) {
        bool complete=false;
        if (!constellation(now()-arrived,prompt,&complete)) goto fail;
        final=true;
        if (!delayed && phase==0) {
            api->on_boot_progress(splash,71.0+now()-started,0.98);
            if (!complete) {
                ply_event_loop_watch_for_timeout(loop,0.2,inspect_canvas,NULL);
                return;
            }
            puts("Focus 98% hold passed: three stars lit and dimmed twice, all other pixels unchanged");
        }
    }
    if (delayed && arrived) {
        if (pauses!=2 || !final || prompt || skipped>=count/2) goto fail;
        printf("{\"bench\":\"plymouth-cadence\",\"scope\":\"arm-vm\","
               "\"timing\":\"%s\",\"hold_ms\":%.3f,\"target_ms\":%u,"
               "\"skipped\":%u,\"draws\":%u,\"stall_ms\":640}\n",
               paced?"elapsed":"refresh",1000*(arrived-started),40*(count-1),skipped,draws);
        ply_event_loop_exit(loop,0);
        return;
    }
    if (interrupt && matched>=10) {
        if (final || !api->remove_pixel_display) goto fail;
        if (!detached) {
            api->remove_pixel_display(splash,&display);
            detached=draws;
        } else {
            if (draws!=detached) goto fail;
            printf("Plymouth interruption passed: output detached at pose %u, no further draws\n",matched);
            ply_event_loop_exit(loop,0);
            return;
        }
        ply_event_loop_watch_for_timeout(loop,0.2,inspect_canvas,NULL);
        return;
    }
    if (phase && !final) goto fail;
    switch (phase) {
        case 0:
            if (matched==count && final && !prompt) phase++;
            break;
        case 1: /* The last frame survived another 200 ms of real callbacks. */
            if (!api->display_password || !api->display_question || !api->display_normal) goto fail;
            api->display_password(splash,"Test",3);
            phase++;
            break;
        case 2:
            if (!prompt) goto fail;
            api->display_normal(splash);
            phase++;
            break;
        case 3:
            if (prompt) goto fail;
            api->display_question(splash,"Test","OK");
            phase++;
            break;
        case 4:
            if (!prompt) goto fail;
            api->display_normal(splash);
            phase++;
            break;
        case 5:
            if (prompt) goto fail;
            printf("Plymouth script passed: %u/%u ordered poses from %d PNGs, %u draws, hold, password, question, clear\n",
                   matched,count,frames,draws);
            ply_event_loop_exit(loop,0);
            return;
    }
    ply_event_loop_watch_for_timeout(loop,0.2,inspect_canvas,NULL);
    return;
fail:
    fprintf(stderr,"Plymouth script failed phase=%u matched=%u/%u draws=%u final=%d prompt=%d\n",
            phase,matched,count,draws,final,prompt);
    ply_event_loop_exit(loop,1);
}

int main(int argc, char **argv) {
    if (argc!=5 && argc!=6) return 2;
    focus=!strcmp(argv[3],"focus");
    bool iris=!strcmp(argv[3],"iris");
    bool full=!strcmp(argv[4],"full");
    if (argc!=((focus || iris) && full ? 6 : 5)) return 2;
    outlined=focus || iris || !strcmp(argv[3],"firstlight");
    if (outlined) {
        frames=iris ? 181 : 201;
        W=1920;
        H=1200;
    } else if (!strcmp(argv[3],"waddle")) {
        frames=216;
        W=1536;
        H=864;
    } else if (!strcmp(argv[3],"stargazer")) {
        frames=156;
        W=1920;
        H=1080;
    } else if (!strcmp(argv[3],"nocturne")) {
        frames=126;
        W=1920;
        H=1200;
    } else if (strcmp(argv[3],"parallax")) return 2;
    interrupt=!strcmp(argv[4],"interrupt");
    paced=!strcmp(argv[4],"elapsed");
    bool trace=outlined && !strcmp(argv[4],"trace");
    delayed=paced || !strcmp(argv[4],"refresh");
    if (!interrupt && !delayed && !trace && !full) return 2;
    printf("Testing %s at %d x %d (%s)\n",argv[3],W,H,argv[4]);
    void *module = dlopen("/usr/lib/plymouth/script.so",RTLD_NOW | RTLD_LOCAL);
    if (!module) { fprintf(stderr,"%s\n",dlerror()); return 2; }
    plugin_entry entry = (plugin_entry)dlsym(module,"ply_boot_splash_plugin_get_interface");
    if (!entry || !(api=entry())) return 2;
    ply_event_loop_t *loop = ply_event_loop_get_default();
    ply_key_file_t *key = ply_key_file_new(argv[1]);
    if (!key || !ply_key_file_load(key)) return 2;
    canvas = ply_pixel_buffer_new(W,H);
    if (!canvas) return 2;
    reference(argv[2]);
    if (argc==6) check_zoom(argv[5],focus);
    splash = api->create_plugin(key);
    if (!splash) return 2;
    api->add_pixel_display(splash,&display);
    ply_buffer_t *boot = ply_buffer_new();
    started=now();
    if (!api->show_splash_screen(splash,loop,boot,PLY_BOOT_SPLASH_MODE_BOOT_UP)) {
        fprintf(stderr,"Plymouth declined to show the script theme\n");
        return 1;
    }
    if ((paced || trace || focus) && !api->on_boot_progress) return 2;
    if (delayed) sample_clock(NULL,loop);
    if (trace) sample_fraction(NULL,loop);
    else ply_event_loop_watch_for_timeout(loop,0.2,inspect_canvas,NULL);
    return ply_event_loop_run(loop);
}
