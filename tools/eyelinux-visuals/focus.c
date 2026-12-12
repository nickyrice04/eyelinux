/* SPDX-License-Identifier: MIT
 * Focus. An ordered staircase of white pixels, a luminous annulus and a
 * track made of letters. All geometry is evaluated at the camera scale.
 */
enum { N=201, HOLD=195 };
#define SESSION_FRAMES 41
static int session(int preview);
#include "starlight.h"
#include "counter.h"

static const float em=2.30f, cap=185.f, mid=55.28f;
static const RGB gold={255,217,151};
static float frame,zoom,cy,cell;
static float sx(float x) {return 240+cell*x;}
static float sy(float y) {return cy+cell*y;}
static float tx(float u) {return 240+(u-mid)*em*zoom;}
static float ty(float v) {return (zoom>1?cy:76)+(cap+em*v-76)*zoom;}

/* Sample a pointed lens on a coarse grid. The second row of each
 * staircase keeps diagonal corners connected. From the left canthus the
 * cursor takes the upper arc first and returns underneath. */
static int lid(int x) {return (int)roundf(19*(1-sq(x/34.f)));}
static void outline(void) {
    int n=(int)(136*fminf(frame/65,1));
    for(int k=0;k<=n;k++) {
        int x=k<=68 ? k-34 : 102-k;
        int h=lid(x), y=k<=68?-h:h;
        int i0=fmaxf(0,roundf(sx(x-.5f)*scale));
        int i1=fminf(width,roundf(sx(x+.5f)*scale));
        int lo=y-(y>=0?1:0), hi=y+(y<=0?1:0);
        int j0=fmaxf(0,roundf(sy(lo-.5f)*scale));
        int j1=fminf(height,roundf(sy(hi+.5f)*scale));
        for(int j=j0;j<j1;j++) for(int i=i0;i<i1;i++) scene[j*width+i]=0xffffff;
        if(k==n && frame<71) {
            float tail=1-ease(frame,65,71);
            star(sx(x),sy(y),1.77f*tail,mul(white,tail));
        }
    }
}

/* The galactic field is continuous under a stepped aperture. A compact
 * square catchlight stays attached to the pupil until the push-in. */
static void iris(int step) {
    if(frame<=65) return;
    float appear=ease(frame,65,91);
    float time=frame-65+step;
    float turn=.0047f*time;
    float ca=cosf(turn)*18,sa=sinf(turn)*18;
    int i0=fmaxf(0,floorf(sx(-16)*scale)),i1=fminf(width,ceilf(sx(16)*scale));
    int j0=fmaxf(0,floorf(sy(-16)*scale)),j1=fminf(height,ceilf(sy(16)*scale));
    for(int j=j0;j<j1;j++) {
        float y=((j+.5f)/scale-cy)/cell;
        int gy=(int)roundf(y);
        for(int i=i0;i<i1;i++) {
            float x=((i+.5f)/scale-240)/cell;
            int gx=(int)roundf(x);
            int d=gx*gx+gy*gy;
            if(d>246) continue;
            int u=(int)(D*.5f+ca*x+sa*y), v=(int)(D*.5f-sa*x+ca*y);
            float r=sqrtf(x*x+y*y);
            RGB c=rgb(atlas[v][u]);
            float gate=appear*36-18-y-.19f*x+1.3f*sinf(x*.53f+4*appear)+.005f*c.b;
            float fill=ease(gate,-2,2);
            float rim=soft((r-15)/.62f);
            c=add(mul(c,1.15f),mul(rgb(0xb48bff),.64f*rim+.58f*soft((r-7.08f)/.85f)));
            c=add(mul(c,fill),mul(lilac,1.1f*soft(gate/1.32f)*ease(frame,65,69)));
            if(d<44) c=rgb(0);
            if(d>=224) c=tint(c,lilac,fill*.39f);
            float shine=ease(frame,78,92)*ease(step,18,3);
            if(gx>=-7 && gx<=-4 && gy>=-7 && gy<=-4) c=tint(c,white,shine);
            if(gx>=-9 && gx<=-8 && gy>=-3 && gy<=-2) c=tint(c,ice,shine);
            scene[j*width+i]=pack(c);
        }
    }
    seed=317;
    for(int k=0;k<184;k++) {
        float rad=7.23f+rnd()*7.42f;
        float a=rnd()*6.283185f+.003f*time;
        float x=cosf(a)*rad,y=sinf(a)*rad;
        float t=ease(appear*36-18-y-.19f*x,-1,2);
        float pulse=.62f+.38f*sinf(time*(.045f+.05f*rnd())+7*k);
        float s=powf(zoom,.80f)*(.38f+1.14f*sq(rnd()));
        RGB c=mul(tint(lilac,white,rnd()),pulse*t);
        if(k%17==0) star(sx(x),sy(y),s*.85f,c);
        else spot(sx(x),sy(y),s,s,mul(c,1.82f));
    }
}

static unsigned type(float x,float y,float light) {
    float opening=ease(frame,91,103)-ease(frame,132,134)+ease(frame,135,138)
                 -ease(frame,171,173)+ease(frame,174,177);
    float look=-.94f+1.74f*ease(frame,114,162);
    if(x<14.5f) return counter(x-7.05f,y-9.79f,light,opening,look,1);
    if(x>30.6f && x<45.5f) return counter(x-38.07f,y-9.79f,light,opening,look,1);
    if(x>55 && x<61 && y<5) return 0;  // The i is waiting for Seymour.
    return ink(x,y)?pack(mul(white,light)):0;
}

static void inscription(void) {
    if(frame<=80 || ty(-2)>270) return;
    int i0=fmaxf(0,floorf(tx(-.5f)*scale)),i1=fminf(width,ceilf(tx(112)*scale));
    int j0=fmaxf(0,floorf(ty(-1)*scale)),j1=fminf(height,ceilf(ty(27)*scale));
    for(int i=i0;i<i1;i++) {
        float x=((i+.5f)/scale-tx(0))/(em*zoom);
        float start=81+.19f*x,rise=1-ease(frame,start,start+11);
        float light=ease(frame,start,start+8);
        if(!light) continue;
        for(int j=j0;j<j1;j++) {
            float y=((j+.5f)/scale-ty(0))/(em*zoom)-1.9f*rise;
            unsigned col=type(x,y,light);
            if(col) scene[j*width+i]=col;
        }
    }
    if(frame>=117) return;
    // Each grain lands on a point inside a glyph as that stroke lights up.
    seed=120;
    for(int n=0;n<300;n++) {
        float x,y;
        do {x=rnd()*111;y=rnd()*21;} while(!type(x,y,1));
        float start=73+.16f*x+5*rnd(),end=86+.19f*x+6*rnd();
        float t=ease(frame,start,end);
        float angle=.45f+2.19f*rnd(),radius=9+5*rnd(),curl=36*(rnd()-.5f);
        float brightness=.28f+.67f*rnd();
        if(t<=0 || t>=1) continue;
        float u=mix(sx(radius*cosf(angle)),tx(x),t)+4*t*(1-t)*curl;
        float v=mix(sy(radius*sinf(angle)),ty(y),t);
        float k=brightness*4*t*(1-t);
        RGB col=mul(tint(lilac,white,t),k);
        spot(u,v,1.22f,1.22f,col);
        if(n%22==0) star(u,v,.57f,col);
    }
}

/* Inverse sampling preserves square sprite cells during a vault. The
 * pivot is ten pixels above the feet so that a tuck turns about the torso. */
static unsigned sprite[22][25];
static void tile(int x,int y,unsigned color) {
    sprite[y+22][x+12]=color;
}
#include "runner.h"

static void pose(int stance,int beat,float x,float y,float angle,float size,float flare) {
    if(size<.02f) return;
    memset(sprite,0,sizeof sprite);
    runner(stance,beat);
    float c=cosf(angle),s=sinf(angle);
    int i0=fmaxf(0,(x-19)*scale),i1=fminf(width,(x+19)*scale);
    int j0=fmaxf(0,(y-19)*scale),j1=fminf(height,(y+19)*scale);
    for(int j=j0;j<j1;j++) for(int i=i0;i<i1;i++) {
        float u=((i+.5f)/scale-x)/size,v=((j+.5f)/scale-y)/size;
        int a=(int)floorf(u*c+v*s+.5f)+12,b=(int)floorf(v*c-u*s)+12;
        if(a<0 || a>=25 || b<0 || b>=22 || !sprite[b][a]) continue;
        scene[j*width+i]=pack(tint(rgb(sprite[b][a]),white,flare));
    }
}

static void sparks(float x,float y,float age,float power) {
    if(age<0 || age>14) return;
    seed=666;
    for(int k=0;k<19;k++) {
        float t=age/14, a=rnd()*6.283185f;
        float v=power*(1.1f+rnd()*1.4f), r=age*v*(1-.27f*t);
        float u=x+r*cosf(a),w=y-r*fabsf(sinf(a))+.08f*age*age;
        float rad=.9f+rnd()*.88f;
        spot(u,w,rad,rad,mul(tint(lilac,gold,rnd()),(1-t)*1.72f));
    }
}

static void relay(void) {
    if(frame<102 || ty(-1)>270) return;
    float dot=tx(57.91f),dotY=ty(1.03f);
    if(frame>=171) {
        float a=frame-171,t=ease(a,0,6);
        float r=1.41f*em*zoom*t*(1+.43f*soft((a-6)*.47f));
        float y=mix(ty(5.5f),dotY,t);
        unsigned color=pack(tint(gold,white,ease(a,6,20)));
        for(int j=fmaxf(0,(y-r)*scale);j<fminf(height,ceilf((y+r)*scale));j++)
            for(int i=fmaxf(0,(dot-r)*scale);i<fminf(width,ceilf((dot+r)*scale));i++)
                if(sq((i+.5f)/scale-dot)+sq((j+.5f)/scale-y)<sq(r)) scene[j*width+i]=color;
        float flash=soft((a-5)/2.5f)*ease(a,0,4)*ease(a,19,14);
        if(flash>0) star(dot,y,3.30f*flash,mul(gold,flash));
        sparks(dot,y,a-3,1.31f);
    }
    if(frame>=177) return;
    /* Land on the first e, push off the right fork of the y, plant
     * hands on the second e, stick the l, then leap onto the i. */
    static const struct {int when;float letter,top,arc;} route[]={
        {102,-10,15,24},{115,7.05f,4.86f,19},{129,27.5f,5.5f,15},
        {141,38.07f,4.86f,18},{154,50.29f,-.6f,25},{171,57.91f,5.5f,0}
    };
    int m=0;
    while(m<5 && frame>=route[m+1].when) m++;
    int beat=(int)frame-route[m].when;
    float x=tx(route[m].letter),y=ty(route[m].top);
    float size=1.f,shine=0,angle=0;
    int stance=2;
    if(m>0 && m<5) sparks(x,y,beat,.48f);
    if(m==5) {
        float k=ease(beat,0,6);
        shine=ease(beat,0,4);
        size=1-k;
        y=mix(y-10,dotY,k);
    } else {
        int plant=m==0?0:m==4?4:2;
        float t=sat((beat-plant)/(float)(route[m+1].when-route[m].when-plant));
        if(m==0) size=ease(frame,102,108);
        float endx=tx(route[m+1].letter);
        x=mix(x,endx,t);
        y=mix(y,ty(route[m+1].top),t)-4*t*(1-t)*route[m].arc-10;
        if(m==0) stance=t>.82f?6:3;
        if(m==1) {
            if(t==0) stance=beat==0?2:1;
            else if(t<.20f) stance=3;
            else if(t<.86f) {stance=4;angle=6.283185f*ease(t,.12f,.89f);}
            else stance=6;
        }
        if(m==2) {
            stance=t==0?2:3;
            if(t>.22f) {stance=4;angle=3.141593f*ease(t,.18f,.95f);}
        }
        if(m==3) {
            stance=5;
            if(t>0 && t<.83f) {stance=4;angle=3.141593f*(1+ease(t,0,.86f));}
            if(t>=.83f) stance=6;
        }
        if(m==4) {
            stance=beat==0||beat==4?2:beat<4?0:t<.32f?3:t<.79f?7:6;
        }
    }
    pose(stance,beat%8,x,y,angle,size,shine);
}

static void render(int index,int step) {
    static int ready;
    if(!ready) {galaxy();ready=1;}
    memset(scene,0,sizeof(unsigned)*width*height);
    if(index==0) return;
    frame=fminf(index,HOLD);
    float t=step/40.f;
    zoom=expf(2.74f*t*t*(1.66f-.66f*t));
    float lift=ease(frame,74,107);
    cy=135-59*lift*(1-ease(step,0,20));
    cell=(3.25f-.25f*lift)*zoom;
    outline();
    iris(step);
    inscription();
    relay();
}
static void draw(int index) {render(index,0);}

/* Same output contract as Iris. This camera enters an opaque black pupil.
 * No backdrop is composited into the screening or the live zoom frames. */
static int session(int preview) {
    unsigned char line[1+4*W*MAX_SCALE]={1};
    int w=width/AA,h=height/AA;
    for(int step=0;step<SESSION_FRAMES;step++) {
        render(HOLD,step);
        downsample();
        for(int j=0;j<h;j++) {
            for(int i=0;i<w;i++) {
                unsigned char *p=image[j]+3*i;
                for(int c=0;c<3;c++)
                    line[1+4*i+c]=(unsigned char)(p[c]-(i?p[c-3]:0));
                line[4+4*i]=(i?0:255);
            }
            if(fwrite(line,1,w*4+1,stdout)!=(size_t)(w*4+1)) return 1;
        }
        if(preview) {
            for(int j=0;j<h;j++) if(fwrite(image[j],3,w,stdout)!=(size_t)w) return 1;
            filtered();
        }
    }
    return 0;
}
