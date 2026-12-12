/* SPDX-License-Identifier: MIT
 * Shared opening for First Light and Iris. Each film sets N and draw().
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W=480, H=270, MAX_SCALE=4, AA=2, GRID=81, HALF=40, TOP=7 };
typedef struct { float x,y; } Point;
typedef struct { float r,g,b; } RGB;
static int width,height,scale;
static unsigned scene[W*H*MAX_SCALE*MAX_SCALE*AA*AA];
static float f,pitch,origin;
static const RGB white={255,255,255}, lilac={181,142,255}, ice={177,220,255};
static float sq(float x) {return x*x;}
static float sat(float x) {return fmaxf(0,fminf(x,1));}
static float mix(float a,float b,float k) {return a+(b-a)*k;}
static float ease(float v,float a,float b) {float k=sat((v-a)/(b-a));return k*k*(3-2*k);}
static float soft(float x) {return 1/sq(1+x*x);}
static RGB mul(RGB c,float k) {return (RGB){c.r*k,c.g*k,c.b*k};}
static RGB add(RGB a,RGB b) {return (RGB){a.r+b.r,a.g+b.g,a.b+b.b};}
static RGB tint(RGB a,RGB b,float k) {return add(mul(a,1-k),mul(b,k));}
static RGB rgb(unsigned c) {return (RGB){c>>16,(c>>8)&255,c&255};}
static unsigned chan(float a) {return (unsigned)fminf(255,fmaxf(0,a+.5f));}
static unsigned pack(RGB a) {return chan(a.r)<<16 | chan(a.g)<<8 | chan(a.b);}
static float center=240;
static float px(float x) {return center+pitch*x;}
static float py(float y) {return origin+pitch*y;}
static uint32_t seed;
static float rnd(void) {seed=seed*1664525u+1013904223u;return (seed>>8)/16777216.f;}
#include "letters.h"

/* Coordinates are cell centers. Follow the right side down to the toe,
 * mirror the other flank, then close across the deliberately uneven tuft. */
typedef struct { int x,y; } Cell;
static const Cell side[]={
    {5,7},{8,7},{9,8},{12,8},{15,10},{16,9},{17,7},{17,3},{16,1},
    {18,1},{21,3},{23,6},{23,10},{22,12},{20,14},{20,15},
    {22,18},{24,23},{24,27},{25,30},{25,35},{26,38},
    {30,43},{32,48},{32,51},{30,53},{27,53},{26,52},{24,49},
    {22,53},{20,55},{18,56},{18,59},{20,60},{20,63},{19,64},{7,64},
    {6,63},{6,60},{4,60},{3,59},{0,59}
};
static const Cell tuft[]={
    {-5,7},{-6,4},{-4,4},{-2,6},{-1,6},{-1,2},{1,4},{2,6},
    {4,4},{5,4},{5,7}
};
static int rank_at[GRID][GRID],outside[GRID][GRID],features[GRID][GRID];
static Cell contour[640],tip;
static int length;
static void path(int x,int y) {
    int a=tip.x,b=tip.y,steps=abs(a-x)>abs(b-y)?abs(a-x):abs(b-y);
    for(int i=0;i<steps;i++) {
        int u=a+(int)roundf((x-a)*i/(float)steps),v=b+(int)roundf((y-b)*i/(float)steps);
        if(length>=640 || rank_at[v+TOP][u+HALF]) abort();
        contour[length]=(Cell){u,v};
        rank_at[v+TOP][u+HALF]=++length;
    }
    tip=(Cell){x,y};
}
static void silhouette(void) {
    tip=side[0];
    int count=(int)(sizeof side/sizeof side[0]);
    for(int i=1;i<count;i++) path(side[i].x,side[i].y);
    for(int i=count-2;i>=0;i--) path(-side[i].x,side[i].y);
    for(unsigned i=1;i<sizeof tuft/sizeof tuft[0];i++) path(tuft[i].x,tuft[i].y);
    Cell q[GRID*GRID]={{0,0}};
    int head=0,tail=1;
    outside[0][0]=1;
    while(head<tail) {
        Cell p=q[head++];
        static const int delta[]={1,0,-1,0,1};
        for(int i=0;i<4;i++) {
            int x=p.x+delta[i],y=p.y+delta[i+1];
            if(x<0 || x>=GRID || y<0 || y>=GRID || rank_at[y][x] || outside[y][x]) continue;
            outside[y][x]=1;
            q[tail++]=(Cell){x,y};
        }
    }
    if(outside[TOP+33][HALF]) abort();
    for(int y=0;y<=64;y++) for(int x=-32;x<=32;x++) {
        int a=abs(x);
        if((a>=15 && a<=20 && y==10+(a-15)*4/5) ||
           (y>=42 && y<=49 && a==23+(y-42)/5) ||
           (a>=15 && a<18 && y==57-(a-15)/2) ||
           (y==60 && a>=6 && a<=9))
            features[y+TOP][x+HALF]=1;
    }
}

static void spot(float x,float y,float rx,float ry,RGB color) {
    if(rx<=0 || ry<=0) return;
    int x0=fmaxf(AA,(x-rx)*scale),x1=fminf(width-AA,ceilf((x+rx)*scale));
    int y0=fmaxf(AA,(y-ry)*scale),y1=fminf(height-AA,ceilf((y+ry)*scale));
    for(int j=y0;j<y1;j++) {
        float k=1-sq(((j+.5f)/scale-y)/ry);
        for(int i=x0;i<x1;i++) {
            float u=k-sq(((i+.5f)/scale-x)/rx);
            unsigned *dst=&scene[j*width+i];
            if(u>0) *dst=pack(add(rgb(*dst),mul(color,sq(sq(u)))));
        }
    }
}
static void star(float x,float y,float s,RGB color) {
    spot(x,y,10*s,10*s,mul(color,.12f));
    spot(x,y,3*s,3*s,mul(color,.46f));
    spot(x,y,1.38f*s,1.38f*s,mul(color,1.94f));
    spot(x,y,6*s,.41f*s,color);
    spot(x,y,.42f*s,6*s,color);
}

/* Smooth value noise on successively finer, rotated grids. Cache a nebula
 * at the maximum projected scale. The two luminous arms share a dust lane. */
enum { D=768 };
static unsigned atlas[D][D];
static float hash(int x,int y) {
    uint32_t h=(uint32_t)x*0x8da6b343u+(uint32_t)y*0xd8163841u;
    h^=h>>16;h*=0x7feb352du;h^=h>>15;h*=0x846ca68bu;h^=h>>16;
    return (h>>8)/16777216.f;
}
static float noise(float x,float y) {
    int i=(int)floorf(x),j=(int)floorf(y);
    float a=ease(x-i,0,1),b=ease(y-j,0,1);
    return mix(mix(hash(i,j),hash(i+1,j),a),mix(hash(i,j+1),hash(i+1,j+1),a),b);
}
static float clouds(float x,float y,int n) {
    float h=0,g=.6f;
    for(int i=0;i<n;i++) {
        h+=(noise(x,y)-.5f)*g;
        float u=x;
        x=1.61f*x-1.27f*y+42.5f;
        y=1.27f*u+1.61f*y+21.1f;
        g*=.61f;
    }
    return h;
}
static void galaxy(void) {
    for(int j=0;j<D;j++) for(int i=0;i<D;i++) {
        float x=(i-D*.5f)/D,y=(j-D*.5f)/D;
        float u=.82f*x-.57f*y,v=.57f*x+.82f*y;
        float w=clouds(x*6+17,y*6+38,5);
        float m=clouds(17*u+3*w,32*v+w,7);
        float h=clouds(28*x+2*m,31*y-3*w,6);
        float d=v+.072f*sinf(11*u+.6f)+w*.135f+m*.048f;
        float region=soft((d-.05f)/.32f)+.6f*soft((v+.30f+w*.12f)/.12f);
        float band=soft((d+.024f)/.137f)+.43f*soft((d-.12f)/.087f);
        float core=soft((d+.047f)/.06f)*soft((u+.02f)/.29f);
        float dust=1-.9f*soft((d-.021f+h*.04f)/.025f);
        float filaments=sq(fmaxf(0,.68f+m+.47f*h));
        float shine=filaments*(.32f+band*1.18f)*dust;
        RGB c=add(rgb(0x05061a),mul(rgb(0x27156f),region*sq(.87f+w)));
        c=add(c,mul(tint(rgb(0x4532c1),rgb(0xcc3ec9),ease(w,-.3f,.27f)),shine));
        c=add(c,mul(rgb(0xb1a2ff),core*(.52f+1.37f*m+.43f*h)*dust));
        c=add(c,mul(rgb(0x6f8eff),soft((v+.34f+w*.30f)/.11f)*filaments*.55f));
        float grain=hash(i,j)-.5f;
        c=add(c,mul(white,grain*(.02f+.054f*shine)));
        atlas[j][i]=pack(c);
    }
}

static void body(float fade, float seam) {
    float q=ease(f,65,96);
    int done=(int)(length*f/65);
    if(done>length) done=length;
    float spin=.0048f*(f-92),a=cosf(spin)*8.5f,b=sinf(spin)*8.5f;
    int x0=px(-33)*scale,x1=px(33)*scale;
    int y0=py(-1)*scale,y1=py(65)*scale;
    // A close-up can take the silhouette outside the viewport.
    if(x0<0) x0=0;
    if(x1>width) x1=width;
    if(y0<0) y0=0;
    if(y1>height) y1=height;
    for(int j=y0;j<y1;j++) {
        float y=((j+.5f)/scale-origin)/pitch;
        int gy=(int)floorf(y+.5f)+TOP;
        for(int i=x0;i<x1;i++) {
            float x=((i+.5f)/scale-center)/pitch;
            int gx=(int)floorf(x+.5f)+HALF;
            if(outside[gy][gx]) continue;
            int r=rank_at[gy][gx];
            unsigned *dst=&scene[j*width+i];
            if(r) {
                if(r<=done) *dst=0xffffff;
                continue;
            }
            *dst=0;
            if(q>0 && fade>0) {
                int u=(int)(D*.5f+a*x+b*(y-32)), v=(int)(D*.5f-b*x+a*(y-32));
                RGB c=rgb(atlas[v][u]);
                float t=q*98-12-y-.23f*x+4*sinf(.16f*x+q*6)+c.r*.024f;
                c=mul(c,ease(t,-3,3));
                c=add(c,mul(lilac,soft(t/2)*.91f+soft(t/8)*.19f));
                *dst=pack(mul(c,fade));
            }
            if(features[gy][gx] && seam>0)
                *dst=pack(tint(rgb(*dst),white,seam));
        }
    }
    if(f<=70 && done>0) {
        Cell p=contour[done-1];
        float close=ease(f,65,71);
        star(px(p.x),py(p.y),1.5f+close*.91f,mul(tint(white,lilac,close),1-close));
    }
}

/* One dust grain per white pixel. The last third of its flight is a
 * spiral in the eye's own coordinates. It resolves into an exact square. */
static int eye(int x,int y,int offset) {
    if(sq(x/5.56f)+sq(y/6.5f)>1) return 0;
    int p=x-offset;
    if(sq(p/2.83f)+sq(y/3.28f)>1) return 1;
    return p==-1 && y==-1;
}
static void square(float x,float y,float size,RGB color) {
    int x0=(int)roundf((x-.5f*size)*scale),x1=(int)roundf((x+.5f*size)*scale);
    int y0=(int)roundf((y-.5f*size)*scale),y1=(int)roundf((y+.5f*size)*scale);
    unsigned c=pack(color);
    for(int j=y0;j<y1;j++) for(int i=x0;i<x1;i++) scene[j*width+i]=c;
}
static void dust(void) {
    if(f<=65 || f>=124) return;
    seed=634;
    for(int e=-1;e<=1;e++) for(int j=-6;j<=6;j++) for(int i=-5;i<=5;i++) {
        if(!eye(i,j,0)) continue;
        float u,v;
        do {
            u=58*(rnd()-.5f);
            v=3+58*rnd();
        } while(outside[TOP+(int)v][HALF+(int)roundf(u)]);
        float start=92+12*rnd();
        float end=start+16+4*rnd();
        float k=ease(f,start,end),snap=ease(f,end-5,end);
        float cx=13*e, cy=27+abs(e);
        float spin=(e?1:-1)*(3.6f+rnd()*2.4f);
        float vx=u-cx, vy=v-cy;
        float intensity=ease(f,67+.41f*v,73+.41f*v);
        if(intensity<=0) continue;
        float glint=rnd();
        for(int m=4;m>=0;m--) {
            float p=ease(f-m*.31f,start,end),a=spin*p;
            if(m && (p<=0 || p>=1 || k>=1)) continue;
            float r=1-p;
            float x=cx+p*i+r*(cosf(a)*vx-sinf(a)*vy);
            float y=cy+p*j+r*(sinf(a)*vx+cosf(a)*vy);
            float sx=px(x),sy=py(y);
            RGB c=tint(lilac,white,.15f+.85f*p);
            if(m) {
                spot(sx,sy,1.5f,1.5f,mul(c,(5-m)*.112f));
            } else {
                float rad=mix(.88f,1.96f,k)+glint*.56f;
                if(snap<1) {
                    spot(sx,sy,rad,rad,mul(c,intensity*(1+glint)*1.58f));
                    spot(sx,sy,rad*3,rad*3,mul(c,intensity*(.062f+.15f*k)*(1-snap)));
                }
                if(snap>0) square(sx,sy,pitch*snap,white);
            }
        }
    }
}

static void starlight(float magnify) {
    seed=12;
    if(f>65 && f<116) {
        for(int i=0;i<680;i++) {
            float x=64*(rnd()-.5f),y=rnd()*64;
            int gy=TOP+(int)roundf(y),gx=HALF+(int)roundf(x);
            if(outside[gy][gx] || rank_at[gy][gx]) continue;
            float k=ease(f,65+y*.43f,70+y*.43f)*ease(f,115,97);
            float r=rnd();
            if(i%29==0) star(px(x),py(y),(.52f+.27f*r)*magnify,mul(ice,k));
            else spot(px(x),py(y),(.8f+.68f*r)*magnify,(.8f+.68f*r)*magnify,mul(white,k));
        }
    }
}

static void draw(int index);
#include "raster.h"

static void downsample(void) {
    for(int y=0;y<height;y+=AA) {
        unsigned char *row=image[y/AA];
        for(int x=0;x<width;x+=AA) {
            unsigned r=0,g=0,b=0;
            for(int j=0;j<AA;j++) for(int i=0;i<AA;i++) {
                unsigned p=scene[(y+j)*width+x+i];
                r+=p>>16;g+=(p>>8)&255;b+=p&255;
            }
            int k=3*(x/AA);
            row[k]=(r+2)/4;row[k+1]=(g+2)/4;row[k+2]=(b+2)/4;
        }
    }
}

static void output(void) {
    downsample();
    for(int y=0;y<height/AA;y++) {
        if(fwrite(image[y],3,width/AA,stdout)!=(size_t)width/AA) exit(1);
    }
}
