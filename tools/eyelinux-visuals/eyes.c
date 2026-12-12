/* SPDX-License-Identifier: MIT
 * One Small Step. Orthographic analytic renderer for a small blue performer.
 * Positive z points at the camera. A rig transforms each part into the scene.
 * Normals are transformed by the inverse transpose, including during squash.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W=480, H=270, N=216, AA=2, MAX_SCALE=4 };
enum { SKIN, BODY, HORN, EYE, INK, HAIR, PAW };
typedef struct { float x,y,z; } V;
typedef struct { V x,y,z; } Basis;
typedef struct { uint32_t color; float depth; } Pixel;
static Pixel film[W*H*AA*AA*MAX_SCALE*MAX_SCALE];

static int scale, width, height;
static const float pi=3.14159265359f;
static float opening[3];
static float f;
static V center, gaze, eyes[3];
static Basis rig;
static float smile, surprise, sorry, power, ground;

static V v(float x,float y,float z) { return (V){x,y,z}; }
static V add(V a,V b) { return v(a.x+b.x,a.y+b.y,a.z+b.z); }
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
static float arc(float t,float a,float b) { float k=ramp(t,a,b); return 4*k*(1-k); }
static float bump(float t,float a,float b) { return sq(arc(t,a,b)); }
static V rgb(uint32_t c) { return v((c>>16)&255,(c>>8)&255,c&255); }
static unsigned channel(float x) { return (unsigned)fminf(255,fmaxf(0,x+.5f)); }
static unsigned pack(V c) { return channel(c.x)<<16 | channel(c.y)<<8 | channel(c.z); }

static Basis rotation(float yaw,float pitch,float roll) {
    float u=cosf(yaw), a=sinf(yaw), b=sinf(pitch), t=cosf(pitch);
    float c=cosf(roll), s=sinf(roll);
    V x=v(c*u,s*u,-a), z=v(c*a,s*a,u), y=v(-s,c,0);
    return (Basis){x,add(mul(y,t),mul(z,-b)),add(mul(z,t),mul(y,b))};
}
static V direction(Basis b,V p) {
    return add(mul(b.x,p.x),add(mul(b.y,p.y),mul(b.z,p.z)));
}
static V point(float x,float y,float z) { return add(center,direction(rig,v(x,y,z))); }
static Basis scaled(Basis b,float x,float y,float z) {
    return (Basis){mul(b.x,x),mul(b.y,y),mul(b.z,z)};
}

static V face(V c,V pos) {
    float x=pos.x*50,y=pos.y*56;
    if (pos.z<.12f) return c;
    /* A soft socket under each eyeball, then two independent brows. */
    float d=fminf(25,fmaxf(-25,roundf(x/25)*25));
    if (fabsf(x)<41) {
        float o=opening[1+(int)(d/25)];
        float g=sq(x-d)+sq((y+7)/(.32f+.68f*o));
        if (g<255 && o>.22f) c=mul(c,mix(.88f-.47f*o,1,ease(g,100,255)));
        float xx=(x-d)/10, eyelid=y+7-2*(1-xx*xx);
        if (o<.22f && sq(xx)+sq(eyelid/1.65f)<1) return v(15,33,64);
    }
    float ax=fabsf(x), arch=(ax-25)/7;
    float raised=5*sorry + 3*surprise + 2*bump(f,91,113)*(x<0?1:0);
    float brow=y+25.5f+raised-2.4f*sq(arch)+-sorry*(arch*3.4f+1);
    if (sq(arch)+sq(brow/1.85f)<1) return v(19,53,97);
    /* Freckles, with the larger cluster low on his right flank. */
    if (sq(ax-36)+sq(y-8)<3 || sq(ax-32)+sq(y-11)<2.7f || sq(ax-38)+sq(y-13)<1.8f ||
        sq(x-27)+sq(y-29)<10 || sq(x-34)+sq(y-35)<4 || sq(x-22)+sq(y-35)<3)
        c=mul(c,.59f);

    float u=x/(5+16*smile+2*surprise), u2=u*u;
    float lip=18 + 3*smile*(1-u2) + sorry*2*(u2-1) - 3*surprise;
    float gap=1.2f + 15*smile + 10*surprise;
    float k=y-lip;
    if (u2<1.05f && k>=-1.15f && k<=gap*(1-u2)+1.2f) {
        if (k<0 || k>gap*(1-u2) || u2>=1) return v(14,29,64);
        if (smile>.24f && k<4*smile && u2<.72f) return v(255,252,241);
        if (u2*2+sq(k/gap-1.03f)*7<1) return tint(v(255,121,125),v(222,48,81),sat(k/gap));
        return tint(v(31,13,45),v(130,27,54),sat(k/gap));
    }
    return c;
}

static V shade(int kind, V n, V local, float y) {
    float key=sat(-.49f*n.x-.73f*n.y+.46f*n.z);
    float rim=sat(.73f*n.x-.47f*n.y-.55f*n.z);
    float edge=1-sat(n.z);
    float highlight=sat(-.29f*n.x-.44f*n.y+.849f*n.z);
    float gloss=sq(sq(sq(sq(highlight))));
    float occ=1-.45f*ease(y,ground-15,ground+1);
    if (kind==EYE) {
        /* Irises are spherical caps, so looking away foreshortens the pupil. */
        float dist=dot(local,gaze);
        V c=tint(v(167,198,222),v(255,254,241),sat(.85f+.52f*key-.6f*n.y-.35f*edge));
        if (dist>.795f) {
            c=dist>.852f?v(6,15,34):tint(v(15,45,86),v(31,166,219),sat(.35f+n.y));
            c=add(c,mul(v(40,90,153),gloss));
            if (dist>.9f) c=add(c,mul(v(103,196,247),power*.45f));
        }
        float u=local.x-gaze.x, t=local.y-gaze.y;
        if (sq(u+.21f)+sq(t+.26f)<.022f || sq(u-.16f)+sq(t+.03f)<.004f)
            c=v(255,255,255);
        return c;
    }
    if (kind==INK) return v(11,29,57);
    if (kind==HORN) {
        V c=tint(v(177,68,26),v(255,192,69),sat(.35f+key*.7f));
        return add(c,mul(v(92,125,131),.47f*rim+gloss*.81f));
    }
    V c=tint(v(19,55,114),v(99,183,244),sat(.44f-.27f*n.y+.48f*key-.25f*edge));
    c=add(c,mul(v(111,117,92),sq(rim)*1.45f));
    c=add(c,mul(v(64,116,169),sq(edge)*.69f+gloss*.25f));
    c=add(c,mul(v(14,9,27),sat(n.y)));
    if (kind==HAIR) c=mul(c,.78f);
    if (kind==PAW) c=add(c,mul(v(10,13,15),key));
    if (kind==BODY) c=face(c,local);
    return mul(c,occ);
}

/* Intersect a camera ray with an affine sphere without tessellation. */
static void solid(V p, Basis s, int kind) {
    float det=dot(s.x,cross(s.y,s.z));
    if (fabsf(det)<.00001f) return;
    V a=mul(cross(s.y,s.z),1/det), b=mul(cross(s.z,s.x),1/det), c=mul(cross(s.x,s.y),1/det);
    V dx=v(a.x,b.x,c.x), dy=v(a.y,b.y,c.y), dz=v(a.z,b.z,c.z);
    float rx=sqrtf(sq(s.x.x)+sq(s.y.x)+sq(s.z.x));
    float ry=sqrtf(sq(s.x.y)+sq(s.y.y)+sq(s.z.y));
    int x0=fmaxf(0,floorf((p.x-rx)*scale)), x1=fminf(width,ceilf((p.x+rx)*scale));
    int y0=fmaxf(0,floorf((p.y-ry)*scale)), y1=fminf(height,ceilf((p.y+ry)*scale));
    float norm=dot(dz,dz);
    for (int j=y0;j<y1;j++) {
        float sy=(j+.5f)/scale;
        V qy=mul(dy,sy-p.y);
        for (int i=x0;i<x1;i++) {
            V q=add(qy,mul(dx,(i+.5f)/scale-p.x));
            float d=dot(dz,q), disc=d*d+norm*(1-dot(q,q));
            if (disc<=0) continue;
            float z=(sqrtf(disc)-d)/norm;
            Pixel *dst=&film[j*width+i];
            if (z+p.z<=dst->depth) continue;
            V local=add(q,mul(dz,z));
            V n=unit(direction((Basis){a,b,c},local));
            dst->color=pack(shade(kind,n,local,sy));
            dst->depth=z+p.z;
        }
    }
}
static void lump(V p,float rx,float ry,float rz,float rot,int kind) {
    solid(p,scaled(rotation(0,0,rot),rx,ry,rz),kind);
}
static void arm(V a,V b,float r,int kind) {
    V mid=tint(a,b,.5f), axis=add(b,mul(a,-1));
    float half=.5f*sqrtf(dot(axis,axis));
    V along=unit(axis), side=unit(cross(along,v(0,0,1)));
    solid(mid,(Basis){mul(side,r),mul(along,half+r*.86f),mul(cross(side,along),r)},kind);
}

/* Soft pools, highlights and contact shadows are drawn on the actual floor. */
static void pool(float x,float y,float rx,float ry,V light,float dark) {
    if (rx<=0 || ry<=0) return;
    int y0=fmaxf(AA,(y-ry)*scale), y1=fminf(height-AA,ceilf((y+ry)*scale));
    int x0=fmaxf(AA,(x-rx)*scale), x1=fminf(width-AA,ceilf((x+rx)*scale));
    for (int j=y0;j<y1;j++) {
        float u=((j+.5f)/scale-y)/ry;
        for (int i=x0;i<x1;i++) {
            float d=1-u*u-sq(((i+.5f)/scale-x)/rx);
            if (d<=0) continue;
            Pixel *dst=&film[j*width+i];
            float k=d*d*d;
            dst->color=pack(add(mul(rgb(dst->color),1-dark*k),mul(light,k)));
        }
    }
}
static void twinkle(float x,float y,float r,V light) {
    if (r<=0) return;
    pool(x,y,r*2.6f,r*2.6f,mul(light,.15f),0);
    pool(x,y,r,r*.146f,light,0);
    pool(x,y,r*.175f,r*1.27f,light,0);
    pool(x,y,r*.39f,r*.39f,light,0);
}

static float position(float step) { return 88 + 30*step; }
static float floor_at(float step) { return 186+4*step; }

static void actor(void) {
    float walk=ramp(f,6,54)*4, swing=sinf(walk*pi);
    float bob=sq(swing), walk_size=mix(.90f,1.11f,walk/4);
    float caught=ease(f,53,60), falling=sq(ramp(f,59,71));
    float impact=arc(f,69,75), bounce=arc(f,73,82), second=arc(f,80,86);
    float rise=ease(f,79,99), recover=ease(f,106,122);
    float prone=falling-recover, closeup=ease(f,72,94)-ease(f,106,129);
    float leap=arc(f,115,133), settle=arc(f,131,139), cheer=ease(f,130,153);
    float giggle=arc(f,194,201), nod=bump(f,198,207);
    float size=walk_size+.35f*closeup-.13f*cheer-.05f*bump(f,114,130);
    float squash=1-.055f*bob-.31f*prone-.28f*impact+.08f*bounce-.08f*second
                 -.11f*bump(f,105,115)+.08f*leap-.14f*settle-.055f*nod;
    float lean=.39f*(1-ease(f,61,92))+.08f*swing-.16f*bump(f,123,159)+.08f*nod;
    float pitch=.06f+.06f*bob+.27f*caught-.09f*recover+.73f*falling-.94f*rise
                -.12f*bump(f,115,133)+.20f*bump(f,142,183)+.12f*nod;
    float roll=-.14f*swing+.19f*caught+.50f*falling-.26f*bounce-.55f*rise-.17f*recover
               -.13f*leap-.085f*cheer+.135f*nod;
    float x=position(walk)+12*caught+34*falling+4*bounce-14*rise;
    ground=floor_at(walk)+7*falling-51*cheer;
    float y=ground-size*(56*squash+12-11*prone)-7*bob-4*arc(f,52,62)-9*bounce
            -15*leap+3*settle-3*giggle;
    center=v(x,y,0);
    rig=scaled(rotation(lean,pitch,roll),size,size,size);
    float broad=1+.41f*(1-squash);
    rig.x.x*=broad; rig.y.x*=broad; rig.z.x*=broad;
    rig.x.y*=squash; rig.y.y*=squash; rig.z.y*=squash;
    surprise=ease(f,49,56)-ease(f,68,73)+.8f*bump(f,104,117);
    sorry=ease(f,77,88)-ease(f,107,116);
    smile=.62f*(1-ease(f,42,51))+.95f*ease(f,113,124)-.4f*bump(f,151,175)+.12f*giggle;

    /* The floor follows the camera push, never the bob of a step. */
    pool(x,ground,165*size,43*size,v(32,67,107),0);
    pool(x+12,ground+1,101*size,19*size,v(0,0,0),.93f);
    pool(x+10,ground,63*size,8*size,v(0,0,0),.86f);
    for (int side=-1;side<=1;side+=2) {
        /* Every other half cycle is stationary in world space. Only the
         * unweighted foot moves, with a smooth acceleration off the ground. */
        float k=floorf(walk), t=walk-k;
        float moving=((int)k%2==0)==(side>0);
        float foot=moving?mix(fmaxf(0,k-1),k+1,ease(t,0,1)):k;
        float lift=moving?arc(t,0,1):0;
        float r=mix(.90f+.0525f*foot,size,recover);
        float stride=side>0 ? mix(17,34,ease(foot,1,3)) : mix(-16,8,ease(foot,0,2))-23*ease(foot,2,4);
        V planted=v(position(foot)+stride,floor_at(foot)-side*2-r*(8+13*lift),-side*11*r);
        V kicked=point(side*21,47,-29-8*side);
        V ready=v(x+size*side*23,ground-8*size-19*leap,-1);
        V boot=tint(tint(planted,kicked,ease(f,54+4*side,72)),ready,recover);
        if (f<58 || recover>.4f) {
            float contact=mix(floor_at(foot)-side*2,ground,recover);
            pool(boot.x,contact,40*size,9*size,v(0,0,0),.85f-.45f*lift);
            pool(boot.x,contact,24*size,4*size,v(0,0,0),.99f*(1-lift)*(1-leap));
        }
        arm(point(side*22,38,-1),add(boot,v(0,-6*size,0)),10*size,SKIN);
        float angle=mix(-.24f*lift,roll*.8f,prone);
        lump(boot,16*r,8*r,16*r,angle,PAW);
    }

    /* Horns grow along twin swept arcs. Gold ridges catch the rim light. */
    for (int d=-1;d<=1;d+=2) {
        for (int j=0;j<=20;j++) {
            float u=j/20.f, rr=(10-8.7f*u)*size;
            V p=point(d*(32+10*sinf(u*2.7f)), -37-26*u, -1+6*u);
            lump(p,rr,rr,rr,0,HORN);
        }
    }
    for (int i=-1;i<=1;i++) {
        V root=point(i*4,-50,11);
        V tip=point(i*9+1.3f*swing,-61+abs(i)*5-3*bounce,10);
        arm(root,tip,4.2f*size,HAIR);
    }
    for (int i=0;i<3;i++) {
        float blink=arc(f,28,32) + ease(f,65,69)-ease(f,80+5*i,85+5*i)
                   +arc(f,103,109)+(i==2?arc(f,199,205):0);
        opening[i]=1-sat(blink);
    }
    solid(center,scaled(rig,50,56,45),BODY);

    for (int side=-1;side<=1;side+=2) {
        float flail=arc(f,50+2*side,74), wave=ease(f,182,191)-ease(f,203,212);
        V shoulder=point(side*40,14,0);
        V hand=point(side*(54+5*bob),37-7*bob,-side*(7+22*swing));
        hand=tint(hand,point(side*70,-14+side*12,17),flail);
        hand=tint(hand,v(x+side*64*size,ground-11*size,35),prone);
        hand=tint(hand,point(side*63,-4+24*cheer,11),recover);
        if (side==1)
            hand=tint(hand,point(57+9*sinf(f*.84f),-24+6*cosf(f*.84f),12),wave);
        arm(shoulder,hand,10.5f*size,SKIN);
        lump(hand,10.4f*size,10.7f*size,10.5f*size,roll,PAW);
    }
    /* Blue rims stay visible when the eyelids close. */
    for (int i=0;i<3;i++) {
        int side=i-1;
        float open=opening[i];
        float look=.37f*(1-ease(f,66,85))-.46f*bump(f,121,159)+.46f*bump(f,159,185);
        float down=.015f+.39f*bump(f,39,65)+.49f*bump(f,122,198);
        V p=point(side*25,-8,side?39.1f:45);
        eyes[i]=p;
        if (open<.22f) continue;
        Basis optic=rotation(lean*.45f+side*.125f,pitch*.5f,roll);
        solid(p,scaled(optic,12.55f*size,(1.1f+12.8f*open)*size,(3+8*open)*size),INK);
        p=add(p,mul(optic.z,1.3f*size));
        gaze=unit(v(look-lean*.45f-side*.145f,down-pitch*.5f,1));
        solid(p,scaled(optic,11.55f*size,(.45f+12.4f*open)*size,(3+8*open)*size),EYE);
    }
}


/* The stage is black at all four margins, allowing Plymouth to center it on
 * any display. The pale horizon follows the camera when he hits the floor. */
static void stage(void) {
    float burst=arc(f,70,91);
    float dawn=ease(f,104,141);
    pool(240,139,228,135,v(6,13+8*dawn,34+18*dawn),0);
    pool(214,196,198,45,v(11,20,31),0);
    pool(232,187,212,48,mul(v(6,19,35),burst),0);
    if (dawn>0) {
        pool(240,226,210,37,mul(v(10,31,55),dawn),0);
        pool(240,122,131,111,mul(v(10,44,77),power),0);
    }
    for (int j=0;j<58;j++) {
        float x=61+(j*83%353), y=44+(j*157%148)-.1f*f;
        float k=.35f+.3f*sinf(f*.069f+j*.76f)+.35f*dawn;
        float r=.5f+((j*67)%37)*.064f;
        V light=mul(j%5?v(61,126,184):v(255,200,131),k*.65f);
        pool(x+3*sinf(f*.04f+j),y,r,r,light,0);
    }
}

/* Hand-drawn letters built out of round, bevelled pen strokes. Compare z at
 * every sample so rounded junctions stay smooth when revisiting the path. */
static void tube(float x,float y,float ex,float ey,float r,V ink) {
    float dx=ex-x, dy=ey-y, len=dx*dx+dy*dy;
    int i0=(fminf(x,ex)-r)*scale, i1=ceilf((fmaxf(x,ex)+r)*scale);
    int j0=(fminf(y,ey)-r)*scale, j1=ceilf((fmaxf(y,ey)+r)*scale);
    for (int j=j0;j<j1;j++) {
        float b=(j+.5f)/scale-y;
        for (int i=i0;i<i1;i++) {
            float a=(i+.5f)/scale-x;
            float k=len>0?sat((a*dx+b*dy)/len):0;
            float nx=(a-k*dx)/r, ny=(b-k*dy)/r;
            float d=1-nx*nx-ny*ny;
            if (d<=0) continue;
            float z=sqrtf(d);
            Pixel *dst=&film[j*width+i];
            if (301+z<=dst->depth) continue;
            dst->depth=301+z;
            float l=sat(.7f-.25f*ny-.075f*nx+.25f*z);
            float gloss=sq(sq(sq(sat(-ny*.75f+z*.665f))));
            V c=add(mul(ink,l),mul(v(63,54,45),gloss));
            dst->color=pack(c);
        }
    }
}
static void glyph(int i, float k) {
    if (k < .01) return;
    const float left[] = {87,130,173,225,248,268,316,364};
    float x = left[i]+(1-k)*(i==3 || i==4 ? 0:15), y = 220, w = 5.65*k;
    V ink = i<3 ? v(86,209,255) : v(255,251,239);
#define LINE(a,b,c,d) tube(x+k*(a),y+k*(b),x+k*(c),y+k*(d),w,ink)
    switch (i) {
    case 0:
        LINE(0,-46,0,0); LINE(0,-46,28,-46); LINE(0,-23,23,-23); LINE(0,0,28,0);
        break;
    case 1:
        LINE(0,-31,14,-1); LINE(30,-31,12,8);
        LINE(12,8,7,14); LINE(7,14,1,15);
        break;
    case 2:
        for (float a=.87; a<2*pi; a+=.04)
            LINE(17+17*cosf(a),-16+16*sinf(a),17+17*cosf(a+.04),-16+16*sinf(a+.04));
        LINE(2,-15,34,-15);
        break;
    case 3:
        LINE(0,-48,0,-6); LINE(0,-6,2,-2); LINE(2,-2,6,0);
        break;
    case 4: LINE(0,-31,0,0); break;
    case 5:
    case 6: {
        int n = i==5;
        for (float a=0; a<pi; a+=.04)
            LINE(15+15*cosf(a),-16+(n?-15:16)*sinf(a),
                 15+15*cosf(a+.04),-16+(n?-15:16)*sinf(a+.04));
        if (n) { LINE(0,0,0,-31); LINE(30,0,30,-16); }
        else   { LINE(0,-16,0,-31); LINE(30,0,30,-31); }
        break;
    }
    case 7: LINE(0,0,29,-31); LINE(0,-31,29,0); break;
    }
#undef LINE
}


/* Three catches of light leap from his pupils. Each writes a letter, bounds
 * on to another, and the last ricochet settles as the dot on the i. */
static V trajectory(V from,V to,float t,float sweep,float lift) {
    return add(tint(from,to,t),mul(v(sweep,-lift,0),4*t*(1-t)));
}

static void comet(V start,V end,V color,float off,float hit,float sweep,float lift) {
    if (f<off-5 || f>=hit+14) return;
    float charge=arc(f,off-5,off+3)*(off<140?1:.48f);
    if (charge>0) {
        pool(start.x,start.y,27,26,mul(color,.44f*charge),0);
        twinkle(start.x,start.y,15*charge,mul(color,1.87f));
    }
    if (f<off) return;
    for (int j=54;j>=0;j--) {
        float h=j*.11f, t=(f-h-off)/(hit-off);
        if (t<0 || t>1) continue;
        float k=(1-j/55.f)*ease(f-h,off-1,off+4);
        V p=trajectory(start,end,t,sweep,lift);
        float r=2.2f+2*k;
        pool(p.x,p.y,r,r,mul(color,.53f*k),0);
        if (j%4==0) {
            pool(p.x,p.y,12,12,mul(color,.25f*k),0);
            float a=sin(f-h), b=cosf(3*(f-h));
            pool(p.x+a*2*h,p.y+b*1.5f*h,2,2,mul(color,2*k),0);
        }
    }
    if (f<=hit) {
        V p=trajectory(start,end,ramp(f,off,hit),sweep,lift);
        twinkle(p.x,p.y,14,mul(color,2.9f));
    }
    float t=ramp(f,hit,hit+14);
    if (t>0) {
        float radius=1+32*t;
        for (int i=0;i<9;i++) {
            float a=2*pi*i/9+.6f*hit;
            float x=end.x+radius*cosf(a), y=end.y+radius*sinf(a)+9*sq(t);
            float r=3*(1-t);
            pool(x,y,r,r,mul(color,1.45f),0);
        }
        pool(end.x,end.y,40,23,mul(color,.45f*sq(1-t)),0);
    }
}
static void sparks(void) {
    V gold=v(255,172,53), blue=v(87,198,255), ice=v(91,239,212);
    /* The loose spark, a moment of bad luck. */
    if (f<91) {
        float spin=ramp(f,51,87);
        float x=225-80*spin, y=199-21*arc(f,51,67)-8*arc(f,67,78)-3*arc(f,78,84);
        float k=(.85f+.16f*sinf(.37f*f))*(1-ease(f,71,86));
        pool(x,203,27,5,mul(gold,.40f*k),0);
        twinkle(x,y,(8+7*bump(f,49,57))*k,mul(gold,1.6f));
    }
    if (f>69 && f<94) {
        for (int j=0;j<26;j++) {
            float k=ramp(f,70,82+j%12), h=(j*17)%36+10;
            float x=246+(j%2?1:-1)*(41+k*(43+(j*61)%54));
            float y=205-arc(k,0,1)*h, r=(1-k)*4;
            V c=(j%3)?ice:gold;
            if (j%4==0) twinkle(x,y,2*r,c);
            else pool(x,y,r,r,mul(c,1.21f),0);
        }
    }
    if (f<114) return;
    const float cue[]={141,146,151,160,165,170,175,180};
    const float key[]={100,145,191,226,248,283,331,380};
    const float y[]={182,192,192,183,191,192,191,191};
    V land[8];
    for (int i=0;i<8;i++) {
        float t=cue[i];
        land[i]=v(key[i],y[i],0);
        glyph(i,ease(f,t-1,t+5)+.09f*arc(f,t+4,t+10));
    }
    V dot_i=v(248,174,0);
    float r=ease(f,190,194)+.19f*arc(f,192,199);
    if (r>0) {
        pool(dot_i.x,dot_i.y,25,18,mul(gold,.21f*r),0);
        lump(v(dot_i.x,dot_i.y,350),6.35f*r,6.35f*r,6.35f*r,0,HORN);
    }
    comet(eyes[0],land[0],blue,122,141,-51,42);
    comet(eyes[1],land[1],ice,127,146,-40,14);
    comet(eyes[2],land[2],gold,132,151,47,-17);
    for (int i=0;i<5;i++)
        comet(land[i],land[i+3],i%3==0?blue:i%3==1?ice:gold,cue[i]+3,cue[i+3],0,27+9*(i%3));
    comet(land[5],dot_i,gold,174,192,15,37);
    twinkle(dot_i.x,dot_i.y,17*bump(f,191,200),mul(gold,2));
}

static void draw(int index) {

    f=fminf(212,index);
    for (int i=0;i<height*width;i++) film[i]=(Pixel){0,-1000};
    if (!index) return;
    power=bump(f,116,148);
    stage();
    actor();
    sparks();
}

/* PNG's Paeth predictor chooses a horizontal, vertical or diagonal
 * neighbour independently for each byte. Compress the residuals while
 * keeping RGB samples available to the edge check and contact sheets. */
static unsigned char image[H*MAX_SCALE][W*MAX_SCALE*3];
static unsigned char residual[1+W*MAX_SCALE*3];
static void filtered(void) {
    int stride=width/AA*3;
    residual[0]=4;
    for (int y=0;y<height/AA;y++) {
        for (int x=0;x<stride;x++) {
            int a=x>=3? image[y][x-3]:0;
            int b=y>0? image[y-1][x]:0;
            int c=x>=3&&y>0? image[y-1][x-3]:0;
            int da=abs(b-c), db=abs(a-c), dc=abs(a+b-2*c);
            int pred=da<=db&&da<=dc?a:db<=dc?b:c;
            residual[x+1]=image[y][x]-pred;
        }
        if (fwrite(residual,1,stride+1,stdout)!=(size_t)stride+1) exit(1);
    }
}

static void output(void) {
    int fade=(int)(ease(f,0,9)*256);
    for (int y=0;y<height;y+=2) {
        unsigned char *row=image[y/AA];
        for (int x=0;x<width;x+=2) {
            int exposure=fade*ease(x,0,40*scale);
            Pixel *p=film+y*width+x;
            for (int j=0;j<3;j++) {
                int shift=16-8*j;
                int sum=((p[0].color>>shift)&255)+((p[1].color>>shift)&255)
                      +((p[width].color>>shift)&255)+((p[width+1].color>>shift)&255);
                row[3*(x/2)+j]=(sum*exposure+512)/1024;
            }
        }
        if (fwrite(row,3,width/2,stdout)!=(size_t)width/2) exit(1);
    }
}

int main(int argc, char **argv) {
    if (argc<2) return 2;
    int factor=atoi(argv[1]);
    if (factor<1 || factor>MAX_SCALE) return 2;
    scale=AA*factor; width=W*scale; height=H*scale;
    if (argc==3 && !strcmp(argv[2],"--png-rows")) {
        for (int i=0;i<N;i++) { draw(i); output(); filtered(); }
    } else if (argc>2) {
        for (int i=2;i<argc;i++) { draw(atoi(argv[i])); output(); }
    } else {
        for (int i=0;i<N;i++) { draw(i); output(); }
    }
    return 0;
}
