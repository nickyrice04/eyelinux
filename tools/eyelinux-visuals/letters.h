/* SPDX-License-Identifier: MIT */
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
