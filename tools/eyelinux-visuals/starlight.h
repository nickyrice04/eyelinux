/* SPDX-License-Identifier: MIT
 * Shared renderer for the outline films. Each sets N and implements draw().
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W=480, H=270, MAX_SCALE=4, AA=2 };
typedef struct { float x,y; } Point;
typedef struct { float r,g,b; } RGB;
static int width,height,scale;
static unsigned scene[W*H*MAX_SCALE*MAX_SCALE*AA*AA];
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
static uint32_t seed;
static float rnd(void) {seed=seed*1664525u+1013904223u;return (seed>>8)/16777216.f;}
#include "letters.h"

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
