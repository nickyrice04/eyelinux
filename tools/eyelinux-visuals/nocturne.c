/* SPDX-License-Identifier: MIT
 * Nocturne. A continuous blue titanium shell and three recessed optical eyes.
 * Positive y is down. Sculpt in head space, rotate, then shade the projected
 * mesh using interpolated normals and the reflection of a moving studio light.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W=480, H=270, N=126, AA=2, MAX_SCALE=4 };
typedef struct { float x,y,z; } V;
typedef struct { V p,n,uv; } Vertex;
typedef struct { uint32_t color; float depth; } Sample;
static Sample buf[W*H*MAX_SCALE*MAX_SCALE*AA*AA];
static int width,height,scale;
static float f, zoom, cx, cy, gaze, look, live, sweep, light, phase, shine;
static V rgt,up,front;

static const float pi=3.141592654f;
static float sq(float a) { return a*a; }
static float sat(float a) { return fminf(1,fmaxf(0,a)); }
static float mix(float a,float b,float t) { return a+(b-a)*t; }
static float ease(float v,float a,float b) { float t=sat((v-a)/(b-a)); return t*t*(3-2*t); }
static float soft(float t) { return 1/sq(1+t*t); }
static V v(float x,float y,float z) { return (V){x,y,z}; }
static V mul(V a,float k) { return v(a.x*k,a.y*k,a.z*k); }
static V add(V a,V b) { return v(a.x+b.x,a.y+b.y,a.z+b.z); }
static V sub(V a,V b) { return v(a.x-b.x,a.y-b.y,a.z-b.z); }
static float dot(V a,V b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
static V unit(V a) { return mul(a,1/sqrtf(dot(a,a)+1e-15f)); }
static V cross(V a,V b) { return v(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x); }
static V tint(V a,V b,float t) { return add(a,mul(sub(b,a),t)); }
static V paint(V a,V b,float t) { return add(a,mul(b,t)); }
static int channel(float x) { return (int)fminf(255,fmaxf(0,x+.5f)); }
static unsigned pack(V c) { return channel(c.x)<<16 | channel(c.y)<<8 | channel(c.z); }
static V unpack(unsigned d) { return v((d>>16)&255,(d>>8)&255,d&255); }
static V turn(V a) { return add(add(mul(rgt,a.x),mul(up,a.y)),mul(front,a.z)); }
static const V ice={197,227,255}, pearl={248,248,250}, blue={63,145,238}, gold={255,212,153};
#include "letters.h"

/* Glass cornea, optically dark aperture, iris, chamfer and lid. Use a single
 * gaze target for all three eyes. Only the iris moves under the curved lens. */
static V optic(V metal,V uv,V n,int side) {
    float u=uv.x/.881f, t=(uv.y+.003f-.035f*u*u)/.315f;
    float r=sqrtf(u*u*u*u+t*t*(1+.35f*u*u));
    if (r>1.25f) return metal;
    float flat=soft((u-.47f*t+.41f-.35f*sweep)*2.8f);
    float edge=soft((r-1.027f)/.029f);
    V c=mul(metal,mix(.18f,1,ease(r,1.f,1.22f)));
    c=paint(c,ice,soft((r-1.057f)/.075f)*(.104f-.095f*t+.075f*flat));
    c=paint(c,pearl,edge*(.16f+.59f*flat+.19f*t));
    if (r>=1) return tint(c,metal,ease(r,1.17f,1.25f));
    float stripe=t+.33f+.33f*u-.36f*u*u-.08f*sweep;
    V glass=paint(v(2,5,10),blue,soft((t-.94f)/.43f)*.13f);
    glass=paint(glass,ice,soft(stripe/.36f)*(.039f+.097f*flat));
    glass=paint(glass,pearl,soft((stripe+.13f)/.026f)*(.016f+.049f*flat));
    glass=paint(glass,ice,soft((r-.956f)/.037f)*(.06f+.16f*sq(t)));
    float spread=side?.126f:.154f;
    float x=(uv.x-.519f*side)/spread-gaze;
    float y=(uv.y+.016f-.041f*abs(side))/spread-look;
    float open=ease(f,20+side*2,38+side*2);
    float blink=ease(f,67,70)-ease(f,70,75);
    float lid=open*(1-blink);
    float radius=1.19f*lid*sqrtf(sat(1-.66f*x*x));
    float mask=mix(1-ease(fabsf(y+.095f*x*x*(1-lid)),radius,radius+.16f),1,ease(lid,.78f,1));
    float shut=soft((y+.095f*x*x)/.058f)*ease(fabsf(x),1,.53f)*(1-ease(lid,.02f,.39f));
    V cover=paint(glass,ice,shut*ease(f,9,24)*.79f);
    float q=sqrtf(x*x+y*y);
    float flux=1.01f+.06f*cosf(2.4f*x-.44f+f*.014f);
    V hue=side<0?v(113,172,244):(side>0?v(223,194,172):v(148,213,245));
    glass=paint(glass,hue,soft(q*.72f)*(.29f+.18f*shine)*ease(q,1.444f,1.05f));
    glass=paint(glass,hue,soft((q-.90f)/.26f)*.31f*ease(q,1.444f,1.02f));
    if (q<1) {
        float a=atan2f(y,x);
        float pupil=.49f+.21f*(1-ease(f,38,61))+.04f*shine;
        V core=paint(v(3,8,17),hue,soft((q-.77f)*3)*(.54f+.36f*y));
        core=paint(core,pearl,soft((q-.88f)/.07f)*(.54f+.32f*y));
        core=paint(core,hue,soft((q-pupil-.01f)/.036f)*.36f);
        core=tint(paint(v(3,9,19),blue,.21f*soft((y-.25f)/.28f)),core,ease(q,pupil-.12f,pupil+.16f));
        core=paint(core,ice,soft((q-.69f)/.18f)*(.14f+.039f*cosf(36*a+q*6)));
        float dx=x+.42f-.32f*sweep+.08f*n.x, dy=y+.47f+.09f*x;
        float glint=1/(1+sq(dx/.14f)+sq(dy/.11f));
        core=paint(core,pearl,glint*(.49f+.25f*shine)+.69f*sq(glint));
        core=paint(core,ice,soft((y+.31f+.07f*x-.18f*x*x)/.175f)*.26f);
        glass=tint(glass,mul(core,flux),ease(q,1.f,.94f));
    }
    return mul(tint(cover,glass,mask*ease(lid,0,.09f)),ease(r,1,.97f));
}

/* Satin lobes, narrow polished edges and long strip reflections. */
static V finish(V n,V uv) {
    float x=uv.x, y=uv.y, side=fabsf(x);
    float z=sat(n.z);
    V refl=sub(mul(n,2*z),v(0,0,1));
    float key=sat(-.50f*n.x-.86f*n.y);
    float fall=soft((n.y+.69f+.28f*n.x)/.37f);
    float fill=soft((n.y-.82f+.3f*n.x)/.37f);
    float w=refl.x-.35f*refl.y+.33f*x-.32f*y;
    float line=soft((w-sweep)/.59f);
    float cut=soft((w-sweep-.11f)/.067f);
    V c=paint(v(5,11,20),v(33,69,110),.13f+key*.60f+.10f*fill);
    c=paint(c,ice,fall*(.09f+.17f*key+.17f*line));
    c=paint(c,blue,fill*(.082f+.078f*line));
    c=paint(c,ice,(.071f*line+.046f*cut)*(.65f+.55f*key));
    float crest=ease(-y,.30f,.61f)*ease(side,.50f,.79f);
    c=tint(c,paint(v(14,15,26),gold,.41f+.37f*fall),crest*.96f);
    c=mul(c,.55f+.45f*ease(z,.12f,.87f));
    float rim=sq(1-z);
    c=paint(c,ice,(.135f+.72f*fall+.38f*fill+.2f*key)*rim);
    c=paint(c,pearl,soft((z-.225f)/.091f)*(.17f+.46f*line+.27f*key));
    c=paint(c,gold,crest*(.3f*line+.22f*cut+.42f*rim));
    if (uv.z>0 && fabsf(y)<.48f)
        c=optic(c,uv,n,x<-.277f?-1:x>.277f?1:0);
    float trace=soft((x-.25f*y-sweep)/.32f);
    c=mul(c,live+(1-live)*(.78f*trace+.21f*rim));
    c=paint(c,ice,(.17f+shine*.24f)*trace*(.43f*line+rim));
    return mul(c,light);
}

/* The high end of each horn is drawn out of the shell. No seam between them.
 * Shape with a continuously varying cross section along the horizontal axis. */
static V body(float u,float t) {
    float x=sinf(u), h=cosf(u), y=sinf(t), z=cosf(t);
    float horn=sq(sq(x*x))*sq(x)*sq(sq(sat(-y)));
    float crown=.573f-.055f*y-.047f*sq(x);
    return v(x*(1-.389f*horn*h-.033f*sq(y)*h*h),h*(y*crown-2.14f*horn),.46f*h*z);
}

static Vertex at(float u,float t) {
    V p=body(u,t);
    V dx=sub(body(u+.0007f,t),body(u-.0007f,t));
    V dy=sub(body(u,t+.0007f),body(u,t-.0007f));
    V n=turn(unit(cross(dx,dy)));
    V q=mul(turn(p),zoom);
    return (Vertex){v((q.x+cx)*scale-.5f,(q.y+cy)*scale-.5f,q.z),n,p};
}

static void triangle(Vertex a,Vertex b,Vertex c) {
    V ab=sub(b.p,a.p), ac=sub(c.p,a.p);
    float det=ab.x*ac.y-ac.x*ab.y;
    if (det<.00001f) return;
    int x0=fmaxf(0,ceilf(fminf(a.p.x,fminf(b.p.x,c.p.x))));
    int y0=fmaxf(0,ceilf(fminf(a.p.y,fminf(b.p.y,c.p.y))));
    int x1=fminf(width-1,fmaxf(a.p.x,fmaxf(b.p.x,c.p.x)));
    int y1=fminf(height-1,fmaxf(a.p.y,fmaxf(b.p.y,c.p.y)));
    float k=1/det;
    for (int y=y0;y<=y1;y++) for (int x=x0;x<=x1;x++) {
        float tx=x-a.p.x,ty=y-a.p.y;
        float u=(tx*ac.y-ty*ac.x)*k, w=(ty*ab.x-tx*ab.y)*k;
        if (u<-.0001f || w<-.0001f || u+w>1.0001f) continue;
        float depth=a.p.z+ab.z*u+ac.z*w;
        Sample *p=&buf[y*width+x];
        if (depth<=p->depth) continue;
        V n=add(a.n,add(mul(sub(b.n,a.n),u),mul(sub(c.n,a.n),w)));
        V uv=add(a.uv,add(mul(sub(b.uv,a.uv),u),mul(sub(c.uv,a.uv),w)));
        p->color=pack(finish(unit(n),uv));
        p->depth=depth;
    }
}

static void seymour(float yaw,float pitch,float roll) {
    float u=cosf(yaw), a=sinf(yaw), b=sinf(pitch), t=cosf(pitch);
    float c=cosf(roll), s=sinf(roll);
    rgt=v(c*u,s*u,-a);
    V p=v(c*a,s*a,u), q=v(-s,c,0);
    up=sub(mul(q,t),mul(p,b)); front=add(mul(p,t),mul(q,b));
    enum { U=160, T=192 };
    Vertex row[2][T+1];
    for (int i=0;i<=U;i++) {
        Vertex *cur=row[i%2],*last=row[(i+1)%2];
        for (int j=0;j<=T;j++) {
            cur[j]=at((i/(float)U-.5f)*(pi-.0002f),pi*(2.f*j/T-1));
            if (i && j) {
                triangle(last[j-1],cur[j-1],cur[j]);
                triangle(last[j-1],cur[j],last[j]);
            }
        }
    }
}

/* Soft light in screen space. Points behind the shell use the depth buffer. */
static void spot(float x,float y,float sx,float sy,V color,int behind) {
    int x0=fmaxf(AA,(x-sx)*scale),x1=fminf(width-AA,ceilf((x+sx)*scale));
    int y0=fmaxf(AA,(y-sy)*scale),y1=fminf(height-AA,ceilf((y+sy)*scale));
    for (int j=y0;j<y1;j++) {
        float t=1-sq(((j+.5f)/scale-y)/sy);
        for (int i=x0;i<x1;i++) {
            Sample *p=&buf[j*width+i];
            if (behind && p->depth>-1000) continue;
            float u=t-sq(((i+.5f)/scale-x)/sx);
            if (u>0) p->color=pack(paint(unpack(p->color),color,sq(sq(u))));
        }
    }
}

static uint32_t seed;
static float rnd(void) {
    seed=seed*1664525u+1013904223u;
    return (seed>>8)/16777216.f;
}

/* One very thin pair of arcs through the star field. Below the head they are
 * only visible beyond the silhouette. Light grazes the top of the glass as
 * the head follows the pinprick crossing the right side. */
static void night(void) {
    float appear=ease(f,0,22)*(1-ease(f,57,103));
    if (appear<=0) return;
    float rx=zoom+53, ry=.51f*zoom+31, k=137-17*ease(f,58,90);
    float tx=mix(-.974f,.997f,ease(f,3,65));
    float ty=.95f*ease(f,2,53);
    spot(240,k,rx*1.12f,ry*1.25f,mul(v(14,35,73),appear),1);
    /* A faint tapered lid, opposed by the under-reflection. */
    for (int i=(int)((240-rx)*scale);i<(int)((240+rx)*scale);i++) {
        float u=((i+.5f)/scale-240)/rx;
        if (fabsf(u)>1) continue;
        float span=ry*(1-u*u);
        for (int sign=-1;sign<=1;sign+=2) {
            float y=k+sign*span;
            float amp=appear*(.064f+.33f*soft((u-tx)/.37f)+.16f*sq(u));
            if (sign==1) amp*=.39f;
            for (int j=(int)((y-3)*scale);j<(int)((y+3)*scale);j++) {
                Sample *p=&buf[j*width+i];
                if (p->depth>-1000) continue;
                float d=(j+.5f)/scale-y;
                float l=soft(d/.30f)+.16f*soft(d/1.41f);
                p->color=pack(paint(unpack(p->color),ice,amp*l));
            }
        }
    }
    seed=17493;
    for (int i=0;i<560;i++) {
        float u=rnd()*2-1, ly=rnd()*2-1, depth=.4f+.6f*rnd();
        float x=240+u*(195-12*ty*depth);
        float y=k+ly*104*(1-.12f*depth*ty);
        if (i<250) {
            float arc=ry*(1-u*u);
            x=240+u*rx;
            y=k+(i%3==0?arc:-arc)+ly*ly*ly*36;
        }
        float magn=rnd();
        float s=appear*(.16f+.84f*sq(magn))*(.11f+.89f*sq(sq(depth)));
        s*=ease(fabsf(ly),1,.67f)*ease(fabsf(u),1,.82f);
        s*=.62f+.38f*soft((u-tx)/.32f);
        V c=tint(ice,pearl,magn);
        float r=.50f+.66f*sq(magn);
        spot(x,y,r,r,mul(c,s*1.49f),1);
        if (s>.016f) spot(x,y,r*3,r*3,mul(c,.21f*s),1);
    }
    float a=ease(f,0,14)*(1-ease(f,57,72));
    float x=240+tx*rx,y=k-ry*fmaxf(0,1-tx*tx);
    V tinting=tint(ice,gold,.51f*ty);
    spot(x,y,47,32,mul(tinting,.24f*a),1);
    spot(x,y,14,13,mul(tinting,.59f*a),1);
    spot(x,y,5,4,mul(pearl,1.43f*a),1);
    spot(x,y,31,.72f,mul(pearl,.68f*a),1);
}

static void wordmark(void) {
    if (f<=70) return;
    for (int j=162*scale;j<206*scale;j++) {
        float y=((j+.5f)/scale-166)/1.18f;
        for (int i=161*scale;i<319*scale;i++) {
            float x=((i+.5f)/scale-240)/1.18f+55.28f;
            if (ink(x,y)) {
                float opacity=ease(f,70+.11f*x,106+.11f*x);
                V c=paint(v(222,228,236),pearl,.26f*soft((x-phase)/10));
                if (x>55 && x<61 && y<3) c=tint(c,ice,.92f);
                buf[j*width+i].color=pack(mul(c,opacity));
            }
        }
    }
}

static void draw(int index) {
    f=fminf(index,120);
    for (int i=0;i<width*height;i++) buf[i]=(Sample){0,-1000};
    if (f<=0) return;
    float reveal=ease(f,1,62), settle=ease(f,40,101), target=ease(f,34,56)-ease(f,63,86);
    live=ease(f,4,48);
    sweep=mix(-1.22f,1.19f,ease(f,2,66))-1.81f*ease(f,70,120);
    shine=ease(f,12,37)-ease(f,62,90);
    light=ease(f,0,15);
    phase=mix(-20,128,ease(f,72,120));
    zoom=131-23*reveal-44*settle;
    cx=240+16*(1-reveal);
    cy=137-27*settle;
    gaze=-.21f+.21f*ease(f,20,31)+.30f*(ease(f,33,46)-ease(f,65,72));
    look=-.255f*(ease(f,12,33)-ease(f,39,62));
    seymour(-.52f*(1-reveal)+.20f*target,-.06f*(1-reveal)-.104f*target,
           -.12f*(1-reveal)+.074f*target);
    night();
    wordmark();
    float glimmer=soft((f-99)/5)*ease(f,88,95)*(1-ease(f,103,120));
    if (glimmer>0) spot(243.10f,167.21f,14,14,mul(ice,.34f*glimmer),0);
}

#include "raster.h"
static void output(void) {
    for (int y=0;y<height;y+=AA) {
        unsigned char *row=image[y/AA];
        for (int x=0;x<width;x+=AA) {
            V c=v(0,0,0);
            for (int j=0;j<AA;j++) for (int i=0;i<AA;i++)
                c=add(c,unpack(buf[(y+j)*width+x+i].color));
            c=mul(c,1.f/(AA*AA));
            row[3*(x/AA)]=channel(c.x);
            row[3*(x/AA)+1]=channel(c.y);
            row[3*(x/AA)+2]=channel(c.z);
        }
        if (fwrite(row,3,width/AA,stdout)!=(size_t)width/AA) exit(1);
    }
}
