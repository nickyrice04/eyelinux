/* SPDX-License-Identifier: MIT
 * Parallax. One closed optical ribbon winds around three negative spaces.
 * Orthographic projection. The positive z axis points at the camera.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W=480, H=270, N=126, AA=3, MAX_SCALE=4 };
typedef struct { float x,y,z; } V;
typedef struct { uint32_t color; float depth; } Pixel;
typedef struct { V p,n; float axial; } Vertex;
static Pixel film[W*H*AA*AA*MAX_SCALE*MAX_SCALE];
static int scale, width, height;
static const float pi=3.14159265359f;

static V v(float x,float y,float z) { return (V){x,y,z}; }
static V add(V a,V b) { return v(a.x+b.x,a.y+b.y,a.z+b.z); }
static V sub(V a,V b) { return v(a.x-b.x,a.y-b.y,a.z-b.z); }
static V mul(V a,float k) { return v(a.x*k,a.y*k,a.z*k); }
static float dot(V a,V b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
static V cross(V a,V b) { return v(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x); }
static V unit(V a) { return mul(a,1/sqrtf(dot(a,a)+1e-12f)); }
static float sat(float t) { return fminf(1,fmaxf(0,t)); }
static float sq(float t) { return t*t; }
static float mix(float a,float b,float t) { return a+(b-a)*t; }
static V tint(V a,V b,float t) { return add(mul(a,1-t),mul(b,t)); }
static float ramp(float t,float a,float b) { return sat((t-a)/(b-a)); }
static float ease(float t,float a,float b) { float k=ramp(t,a,b); return k*k*(3-2*k); }
static float bell(float x) { return 1/sq(1+x*x); }
static unsigned channel(float x) { return (unsigned)fminf(255,fmaxf(0,x+.5f)); }
static unsigned pack(V c) { return channel(c.x)<<16 | channel(c.y)<<8 | channel(c.z); }
static float frame, zoom, cx, cy, sweep, reveal, turn, pitch, yaw, roll, fade;
static V rotate(V p) {
    float yr=p.y*cosf(pitch)-p.z*sinf(pitch), zr=p.y*sinf(pitch)+p.z*cosf(pitch);
    float xr=p.x*cosf(yaw)+zr*sinf(yaw), z=zr*cosf(yaw)-p.x*sinf(yaw);
    return v(xr*cosf(roll)-yr*sinf(roll),xr*sinf(roll)+yr*cosf(roll),z);
}
static V project(V p) { return add(v(cx,cy,0),mul(rotate(p),zoom)); }

/* The only light sources are reflected panels. Their shaped edges describe
 * the surface and let the light travel around the bends at grazing angles. */
static V studio(V n,V p,float axial) {
    float x=n.x, y=n.y, z=sat(n.z);
    float edge=sq(1-z);
    float angle=x*.57f+y*.82f+.12f*sinf(p.x*.052f)+.21f*turn;
    float d=(p.x-cx)/(zoom*70);
    float light=(d-sweep)+.32f*x-.14f*y;
    float strip=bell(light*4.8f);
    float soft=bell(light*1.7f);
    float silver=56+184*bell((angle+.22f)*2.3f)+138*bell((angle-.65f)*3);
    silver+=95*bell((angle-.25f)*16)+185*bell((angle+.72f)*12);
    silver+=70*edge+strip*105+soft*32;
    float sky=bell((angle-.43f)*5);
    V c=v(silver,silver+4,silver+10);
    c=add(c,mul(v(-13,13,40),sky));
    /* A narrow lip along each side picks up an inverted cool reflection. */
    float lip=bell((fabsf(axial)-.92f)*21);
    c=mul(c,1-.62f*lip);
    c=add(c,mul(v(105,134,160),bell((fabsf(axial)-.98f)*45)));
    c=mul(c,1-.20f*sat(-p.z/(zoom*7)));
    float key=ease(frame,5,60);
    float inlight=key+(1-key)*sat(1.52f*strip+.49f*soft+.04f);
    return mul(c,inlight);
}

static float area(V a,V b) { return a.x*b.y-a.y*b.x; }
static void triangle(Vertex a,Vertex b,Vertex c) {
    V d=sub(b.p,a.p), e=sub(c.p,a.p);
    float det=area(d,e);
    if (fabsf(det)<1e-8f) return;
    int x0=fmaxf(0,floorf(fminf(a.p.x,fminf(b.p.x,c.p.x))*scale));
    int x1=fminf(width,ceilf(fmaxf(a.p.x,fmaxf(b.p.x,c.p.x))*scale));
    int y0=fmaxf(0,floorf(fminf(a.p.y,fminf(b.p.y,c.p.y))*scale));
    int y1=fminf(height,ceilf(fmaxf(a.p.y,fmaxf(b.p.y,c.p.y))*scale));
    for (int j=y0;j<y1;j++) {
        float y=(j+.5f)/scale;
        for (int i=x0;i<x1;i++) {
            float x=(i+.5f)/scale;
            V dp=v(x-a.p.x,y-a.p.y,0);
            float u=area(dp,e)/det, t=area(d,dp)/det;
            if (u<-.0001f || t<-.0001f || u+t>1.0001f) continue;
            float z=a.p.z+d.z*u+e.z*t;
            Pixel *px=&film[j*width+i];
            if (z<=px->depth) continue;
            px->depth=z;
            V n=unit(add(mul(a.n,1-u-t),add(mul(b.n,u),mul(c.n,t))));
            float s=a.axial*(1-u-t)+b.axial*u+c.axial*t;
            px->color=pack(studio(n,v(x,y,z),s));
        }
    }
}

static V knot(float t) {
    float x=asinf(.984f*sinf(t))/asinf(.984f);
    return v(x*67,cosf(3*t)*(18.25f-2.5f*x*x),sinf(2*t)*7.3f);
}

enum { STEPS=528, LATHE=64 };
static void profile(Vertex *row,float t) {
    V p=knot(t);
    V tangent=unit(sub(knot(t+.0001f),knot(t-.0001f)));
    V left=unit(cross(tangent,v(0,0,1)));
    V up=cross(left,tangent);
    float twist=.19f*sinf(3*t)+turn*.6f;
    V a=add(mul(left,cosf(twist)),mul(up,sinf(twist)));
    V b=add(mul(left,-sinf(twist)),mul(up,cosf(twist)));
    float w=3.58f+.41f*cosf(6*t), r=3.6f;
    for (int j=0;j<=LATHE;j++) {
        float u=2*pi*j/LATHE;
        float x=cosf(u), y=sinf(u);
        V q=add(p,add(mul(a,x*w),mul(b,y*r)));
        V n=unit(add(mul(a,x/w),mul(b,y/r)));
        row[j]=(Vertex){project(q),rotate(n),x};
    }
}
static void ribbon(void) {
    Vertex rows[2][LATHE+1];
    profile(rows[0],0);
    for (int i=1;i<=STEPS;i++) {
        Vertex *prev=rows[1-i%2], *row=rows[i%2];
        profile(row,i*2*pi/STEPS);
        for (int j=0;j<LATHE;j++) {
            triangle(prev[j],prev[j+1],row[j]);
            triangle(row[j],prev[j+1],row[j+1]);
        }
    }
}

/* Three inset irises glide together as the camera finds its optical axis.
 * The oblique face of each reflected aperture follows the same projection
 * as the band. A shallow crown catches the bright edge of the key light. */
static void irises(void) {
    V u=rotate(v(1,0,0)), w=rotate(v(0,1,0)), normal=rotate(v(0,0,1));
    float det=area(u,w);
    for (int eye=-1;eye<=1;eye++) {
        float t=frame-3*eye;
        float focus=ease(t,45,69);
        if (focus<=0) continue;
        float close=ease(frame,68,78)-ease(frame,78,92);
        float rad=focus*(6.38f-.86f*abs(eye))*(1+.17f*bell((t-65)*.14f))*(1-.21f*close);
        float offset=3.80f*(ease(frame,50,66)-ease(frame,71,81));
        V m=project(v(eye*(47.1f-.68f*close)+offset,-offset*.32f,0));
        float r=rad*zoom;
        int i0=floorf((m.x-r)*scale), i1=ceilf((m.x+r)*scale);
        int j0=floorf((m.y-r)*scale), j1=ceilf((m.y+r)*scale);
        for (int j=j0;j<j1;j++) for (int i=i0;i<i1;i++) {
            float x=(i+.5f)/scale, y=(j+.5f)/scale;
            V dp=mul(v(x-m.x,y-m.y,0),1/(det*r));
            float a=area(dp,w), b=area(u,dp), rr=a*a+b*b;
            if (rr>=1) continue;
            V n=unit(add(mul(normal,sqrtf(1-rr)),add(mul(u,a),mul(w,b))));
            float shift=bell(((x-cx)/(zoom*70)-sweep)*6.5f);
            float crown=bell((n.y+.60f+.12f*n.x-.23f*rr)*5.2f);
            float caustic=bell((n.y+.12f*n.x+.5f*rr-1.08f)*5);
            float inner=bell((rr-.83f)*15);
            float shadow=bell((rr-.58f)*9);
            V c=tint(v(24,42,68),v(93,161,220),sat(.72f+n.y-.3f*rr+.31f*n.x));
            c=mul(c,1-.38f*shadow);
            c=add(c,mul(v(160,168,175),inner*.78f));
            c=add(c,mul(v(212,210,202),crown*(1-.53f*n.x)));
            c=add(c,mul(v(174,133,99),caustic));
            c=add(c,mul(v(137,136,122),shift));
            c=add(c,mul(v(250,248,240),bell((n.x+.32f)*4.7f)*bell((n.y+.42f)*7)));
            film[j*width+i].color=pack(c);
        }
    }
}

/* Custom sans. Each letter is a union of square-ended strokes and analytic
 * conics. The curve of the descender and the half-open e share a radius. */
static int segment(float x,float y,float a,float b,float c,float d,float width) {
    float u=c-a,v=d-b;
    float s=(x-a)*u+(y-b)*v;
    return s>=0 && s<=u*u+v*v && sq((x-a)*v-(y-b)*u)<width*width*(u*u+v*v);
}
static int stem(float x,float y,float w,float h) { return x>=0 && x<w && y>=0 && y<=h; }
static int arch(float x,float y) {
    if (stem(x,y,2,14.5f) || stem(x-10.3f,y-5.7f,2,8.8f)) return 1;
    float r=sq((x-6.15f)/6.15f)+sq((y-5.7f)/6);
    return y<5.7f && r<1 && sq((x-6.15f)/4.15f)+sq((y-5.7f)/4.1f)>1;
}

static int ink(float x,float y) {
    if (x<13) {
        return stem(x,y,2.05f,20) || stem(x,y,12.1f,1.92f)
            || stem(x,y-9,11.3f,1.9f) || stem(x,y-18.08f,12.1f,1.92f);
    }
    x-=15.02f; y-=5.5f;
    if (x<14) {
        /* The right branch meets a circle with the same slope. */
        if (y<0 || y>20.9f) return 0;
        if (y>=16) return x>.82f && fabsf(sqrtf(sq(x-.82f)+sq(y-13.89f))-5.81f)<1;
        return (y<14.65f && fabsf(x-1.08f-.39f*y)<1.075f)
            || fabsf(x-12.48f+.39f*y)<1.075f;
    }
    x-=16.22f;
    if (x<15) {
        float a=x-6.83f,b=y-7.25f;
        float outside=sq(a/6.88f)+sq(b/7.55f);
        float inside=sq(a/4.88f)+sq(b/5.72f);
        return outside<1 && ((inside>1 && (a<0 || b<.65f || b>3.3f)) ||
               (b>-.99f && b<.79f));
    }
    x-=18.05f;
    if (x<5) return stem(x,y+6.1f,2,20.6f);
    x-=7.62f;
    if (x<5) return stem(x,y,2,14.5f) || sq(x-1)+sq(y+4.47f)<sq(1.38f);
    x-=7.42f;
    if (x<14) return arch(x,y);
    x-=17.66f;
    if (x<14) return arch(12.3f-x,14.5f-y);
    x-=16.05f;
    return y>=0 && y<=14.5f && (segment(x,y,.22f,-1,12.3f,15.5f,1.03f)
         || segment(x,y,12.3f,-1,.22f,15.5f,1.03f));
}
static void word(void) {
    float opacity=ease(frame,66,99);
    if (frame<57) return;
    float s=.925f;
    float top=155+4*(1-opacity);
    for (int j=(int)((top-2)*scale);j<(top+32)*scale;j++) {
        float y=((j+.5f)/scale-top)/s;
        for (int i=(int)(175*scale);i<305*scale;i++) {
            float x=(i+.5f)/scale;
            if (!ink((x-cx)/s+55.28f,y)) continue;
            float amount=ease(frame+(.12f*(x-cx)),66,99);
            float light=226+38*bell(((x-cx)/70-sweep)*6);
            film[j*width+i].color=pack(mul(v(light,light+2,light+6),amount));
        }
    }
}

static void draw(int index) {
    frame=fminf(index,120);
    for (int i=0;i<height*width;i++) film[i]=(Pixel){0,-1000};
    fade=ease(frame,0,15);
    if (index==0) return;
    reveal=ease(frame,43,97);
    turn=1-ease(frame,9,81);
    zoom=1+1.79f*sq(1-ease(frame,1,89));
    cx=240;
    cy=135-21*reveal;
    pitch=1.51f*turn;
    yaw=-.59f*turn;
    roll=-.14f*turn;
    sweep=frame<63 ? mix(-1.53f,1.82f,ease(frame,-5,63)):mix(1.82f,-1.83f,ease(frame,63,121));
    ribbon();
    irises();
    word();
}

#include "raster.h"

static void output(void) {
    for (int y=0;y<height;y+=AA) {
        unsigned char *row=image[y/AA];
        for (int x=0;x<width;x+=AA) {
            unsigned r=0, g=0, b=0;
            for (int j=0;j<AA;j++) for (int i=0;i<AA;i++) {
                unsigned c=film[(y+j)*width+x+i].color;
                r+=c>>16; g+=(c>>8)&255; b+=c&255;
            }
            float k=fade/(AA*AA);
            row[3*(x/AA)]=channel(r*k);
            row[3*(x/AA)+1]=channel(g*k);
            row[3*(x/AA)+2]=channel(b*k);
        }
        if (fwrite(row,3,width/AA,stdout)!=(size_t)width/AA) exit(1);
    }
}
