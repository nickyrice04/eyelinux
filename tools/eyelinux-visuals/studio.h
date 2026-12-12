/* SPDX-License-Identifier: MIT
 * Orthographic studio shared by the two character films. Normals use
 * the inverse transpose of each articulated part's basis.
 */
typedef struct { float x,y,z; } V;
typedef struct { V x,y,z; } Basis;
typedef struct { uint32_t color; float depth; } Pixel;
static Pixel film[W*H*AA*AA*MAX_SCALE*MAX_SCALE];

static int scale, width, height;
static const float pi=3.14159265359f;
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
static Basis scaled(Basis b,float x,float y,float z) {
    return (Basis){mul(b.x,x),mul(b.y,y),mul(b.z,z)};
}

static V shade(int kind,V normal,V local,V screen);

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
            dst->color=pack(shade(kind,n,local,v((i+.5f)/scale,sy,z+p.z)));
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
