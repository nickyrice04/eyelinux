/* SPDX-License-Identifier: MIT
 * Iris. Keep the galaxy inside the contour. Two little eyes occupy the
 * counters of the lowercase e's. The second pupil opens onto the session.
 */
enum { N=181 };
#define SESSION_FRAMES 41
static int session(int preview);
#include "outline.h"

/* The e is also the eyelid. All distances here are in type units. The
 * counter keeps a fine black border between the eye and the letter. */
static const float em=2.16f, baseline=197.0f;
static const float left=7.05f, right=38.07f, middle=55.28f;
static const float pupilX=.80f, pupilY=-.35f, radius=2.19f;
static float opening,look,zoom,eyeX,eyeY;

static unsigned letter_e(float x,float y,float light) {
    float b=y-2.96f;
    if(sq(x/7.06f)+sq(b/7.89f)>1) return 0;
    if(b>-.86f) {
        // Lower bowl and crossbar stay fixed through the blink.
        if(b>.80f && ((sq(x/5.06f)+sq(b/6.01f)<1) ||
            (x>0 && b<3.4f+.05f*x))) return 0;
    } else if(sq(x/5.18f)+sq(b/6.16f)<1) {
        float floor=1.55f;
        float top=2.96f-5.52f*sqrtf(fmaxf(0,1-sq(x/4.59f)));
        if(y>=floor || y<mix(floor,top,opening)) return 0;
        float dx=x-look,dy=y-pupilY;
        // Single, upper-right catchlight in a solid black pupil.
        if(dx*dx+dy*dy<radius*radius && sq(dx-.86f)+sq(dy+.87f)>sq(.68f*ease(zoom,24,11)))
            return 0;
    }
    return pack(mul(white,light));
}

static void title(float frame) {
    if(frame<=103) return;
    float rise=1-ease(frame,103,128);
    float units=em*zoom;
    float x0=eyeX-(right+pupilX)*units,y0=eyeY-pupilY*units+rise*16*zoom;
    float light=ease(frame,103,126);
    opening=ease(frame,117,128)-ease(frame,136,139)+ease(frame,140,144)
            -ease(frame,154,157)+ease(frame,158,162);
    look=pupilX-.90f*(1-ease(frame,120,131))
         -.37f*(ease(frame,137,141)-ease(frame,149,156));
    int i0=fmaxf(0,floorf((x0-units)*scale)), i1=fminf(width,ceilf((x0+113*units)*scale));
    int j0=fmaxf(0,floorf((y0-11*units)*scale)), j1=fminf(height,ceilf((y0+18*units)*scale));
    for(int j=j0;j<j1;j++) {
        float y=((j+.5f)/scale-y0)/units;
        for(int i=i0;i<i1;i++) {
            float x=((i+.5f)/scale-x0)/units;
            unsigned col;
            if(x<14.5f) col=letter_e(x-left,y,light);
            else if(x>30.6f && x<45.5f) col=letter_e(x-right,y,light);
            else col=ink(x,y+9.79f)?pack(mul(white,light)):0;
            if(col) scene[j*width+i]=col;
        }
    }
}

static void render(int index,int step) {
    static int ready;
    if(!ready) {silhouette();galaxy();ready=1;}
    float frame=fminf(index,175);
    memset(scene,0,sizeof(unsigned)*width*height);
    if(frame<=0) return;
    // Ease in, then keep the optical magnification accelerating through
    // the pupil. The lens center lands on the viewport before the reveal.
    float t=step/40.f;
    zoom=expf(4.52f*t*t*(1.87f-.87f*t));
    float pan=ease(step,0,22);
    eyeX=mix(240+(right+pupilX-middle)*em,240,pan);
    eyeY=mix(baseline+pupilY*em,135,pan);
    float pull=ease(frame,96,125);
    float size=2.5f-.42f*pull;
    pitch=size*zoom;
    center=eyeX+(middle-right-pupilX)*em*zoom;
    origin=eyeY+(135-42*pull-32.5f*size-baseline-pupilY*em)*zoom;
    if(py(0)<270 && py(65)>0 && px(-33)<480 && px(33)>0) {
        // Carry the same texture through the reveal. Only its slow rotation
        // and the brightness of a few stars change before the hold.
        float fill=fminf(frame,96);
        float drift=frame-fill;
        f=fill+drift*(.65f-.325f*drift/79.f);
        body(1,0);
        f=fill;
        starlight(zoom);
        f=fminf(frame,91);
        dust();
        if(frame>96) {
            float k=ease(frame,96,120)*ease(frame,175,162);
            for(int j=0;j<3;j++) {
                float lum=k*sq(.53f+.47f*cosf(frame*.20f+j*2.5f));
                star(px(-15+13*j),py(41-12*j),(.71f+.22f*lum)*zoom,mul(ice,lum));
            }
        }
    }
    title(frame);
}
static void draw(int index) {render(index,0);}

/* Session sprites use straight alpha, outside the boot filesystem. A
 * screening copy composites the exact same pixels over a sample desktop. */
static int session(int preview) {
    static unsigned char backdrop[H*MAX_SCALE][W*MAX_SCALE*3];
    unsigned char sub[1+W*MAX_SCALE*4]={1};
    int w=width/AA,h=height/AA;
    if(preview) {
        for(int j=0;j<h;j++) if(fread(backdrop[j],3,w,stdin)!=(size_t)w) return 1;
        if(getchar()!=EOF) return 1;
    }
    for(int step=0;step<SESSION_FRAMES;step++) {
        render(175,step);
        downsample();
        float reach=1.82f*em*zoom*ease(step,26,36);
        float feather=fmaxf(1,reach*.054f);
        for(int j=0;j<h;j++) {
            unsigned char prev[4]={0};
            float y=(j+.5f)*AA/scale-eyeY;
            for(int i=0;i<w;i++) {
                float x=(i+.5f)*AA/scale-eyeX;
                float d=x*x+y*y;
                unsigned alpha=255;
                if(step>26) alpha=chan(255*ease(d,sq(fmaxf(0,reach-feather)),sq(reach)));
                unsigned char *pixel=image[j]+3*i;
                for(int c=0;c<4;c++) {
                    unsigned v=c==3?alpha:(alpha?pixel[c]:0);
                    sub[1+4*i+c]=(unsigned char)(v-prev[c]);
                    prev[c]=v;
                    if(preview && c<3)
                        pixel[c]=(alpha*v+(255-alpha)*backdrop[j][3*i+c]+127)/255;
                }
            }
            if(fwrite(sub,1,4*w+1,stdout)!=(size_t)(4*w+1)) return 1;
        }
        if(preview) {
            for(int j=0;j<h;j++) if(fwrite(image[j],3,w,stdout)!=(size_t)w) return 1;
            filtered();
        }
    }
    return 0;
}
