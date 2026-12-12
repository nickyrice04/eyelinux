/* SPDX-License-Identifier: MIT
 * Stargazer. Seymour sits in the lower arc of a constellation. A point of
 * light doubles as his key light, his gaze target and the dot over the i.
 * World axes run right, down and towards the viewer. Frames run at 25 Hz.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W=480, H=270, N=156, AA=2, MAX_SCALE=4 };
enum { VELVET, BODY, HORN, TUFT, PAW, SOLE, EYE };
#include "studio.h"
#include "letters.h"

static float f, size, seat, light, stretch, smile, wonder, opening[3];
static V center, star, gaze[3], eyes[3];
static Basis rig;
static const float type_size=1.42f, type_top=182;

static V sub(V a,V b) { return add(a,mul(b,-1)); }
static float bell(float t) { return 1/sq(1+t*t); }
static float dist2(V p) { return dot(p,p); }
static V point(float x,float y,float z) { return add(center,direction(rig,v(x,y,z))); }
static V screen(float x,float y) { return v(x,y,0); }

/* Depress, flick, follow through. The catch and the throw use the very
 * same wrist path for the hand and for the star while it is perched. */
static V palm(float t) {
    float up=ease(t,53,72)-ease(t,98,125);
    float dip=bump(t,70,80)+1.3f*bump(t,80,92)-1.4f*bump(t,89,104);
    return v(240+size*(41+22*up+3*dip), seat+size*(-19-34*up+9*dip),size*27);
}
static V cubic(V a,V b,V c,V d,float k) {
    float j=1-k;
    return add(add(mul(a,j*j*j),mul(b,3*k*j*j)),add(mul(c,3*k*k*j),mul(d,k*k*k)));
}
static V flight(float t) {
    V tip=add(palm(t),v(0,-15*size,-27*size));
    V end=screen(240+(57.91f-55.28f)*type_size,type_top+.9f*type_size);
    if (t<35) return cubic(screen(55,156),screen(114,7),screen(345,4),screen(366,97),
                           1-sq(1-ramp(t,0,35)));
    if (t<54) return cubic(screen(366,97),screen(363,130),screen(274,38),screen(243,71),
                           ease(t,35,54));
    if (t<72) return cubic(screen(243,71),screen(272,28),screen(330,43),tip,ramp(t,54,72));
    if (t<91) return tip;
    if (t<117) return cubic(add(palm(91),v(0,-15*size,-27*size)),screen(393,-22),
                             screen(69,33),screen(154,181),ramp(t,91,117));
    if (t<132) return cubic(screen(154,181),screen(169,206),screen(214,153),end,ramp(t,117,132));
    end.y-=7*arc(t,132,139)+1.3f*arc(t,139,144);
    return end;
}

static void illuminate(Pixel *p, V c, float k) {
    if (k>.0006f) p->color=pack(add(rgb(p->color),mul(c,k)));
}

/* A glow dies to zero within the field. No star or trail is clipped by
 * the projector's edge. A four-pointed core carries through to the i. */
static void glow(V p, float r, V c, float k) {
    if (r<=0 || k<.002f) return;
    int x0=fmaxf(AA,(p.x-r)*scale), x1=fminf(width-AA,ceilf((p.x+r)*scale));
    int y0=fmaxf(AA,(p.y-r)*scale), y1=fminf(height-AA,ceilf((p.y+r)*scale));
    for (int y=y0;y<y1;y++) {
        float a=1-sq(((y+.5f)/scale-p.y)/r);
        for (int x=x0;x<x1;x++) {
            float b=a-sq(((x+.5f)/scale-p.x)/r);
            if (b>0) illuminate(&film[y*width+x],c,k*b*b*b);
        }
    }
}
static void jewel(V p,float r,V c,float k,float angle) {
    if (k<=0) return;
    float a=cosf(angle), b=sinf(angle);
    glow(p,r*2.2f,c,k*.22f);
    glow(p,r*.79f,c,k*.58f);
    int x0=fmaxf(AA,(p.x-r)*scale), x1=fminf(width-AA,ceilf((p.x+r)*scale));
    int y0=fmaxf(AA,(p.y-r)*scale), y1=fminf(height-AA,ceilf((p.y+r)*scale));
    for (int y=y0;y<y1;y++) for (int x=x0;x<x1;x++) {
        float u=((x+.5f)/scale-p.x)/r,t=((y+.5f)/scale-p.y)/r;
        float dx=fabsf(a*u+b*t),dy=fabsf(a*t-b*u);
        float d=sqrtf(1.15f*dx)+sqrtf(dy);
        V color=tint(c,v(255,255,249),sat(1.2f-d));
        illuminate(&film[y*width+x],color,k*(1.35f*(1-ease(d,.87f,1))+.13f*bell(d*.7f)));
    }
}

/* An expanding double bow. The actor's weight rests on the lower bow.
 * Draw filaments behind him, using the same lens scale as the character. */
static void orbit(void) {
    float appear=ease(f,2,34), height_factor=ease(f,3,29);
    float cy=seat-49*size, r=113*size;
    for (int half=-1;half<=1;half+=2) {
        for (int j=0;j<2;j++) {
            float open=height_factor*(1-.10f*j);
            for (int i=(int)fmaxf(AA,(240-r)*scale);i<(int)fminf(width-AA,(240+r)*scale);i++) {
                float x=((i+.5f)/scale-240)/r, q=1-x*x;
                float y=cy+half*open*q*(half<0?68:49)*size;
                float w=(half<0?.31f:.52f)*size*(1+.85f*x*x);
                float wave=.66f+.34f*cosf(8*x-.017f*f+1.5f*j+half);
                float a=appear*wave*(half<0?.58f:1)*(j?.38f:1);
                V c=tint(rgb(0x6395ed),rgb(0xc4faff),wave);
                for (int line=fmaxf(AA,(y-6*w)*scale);line<(int)fminf(height-AA,(y+6*w)*scale);line++) {
                    float d=((line+.5f)/scale-y)/w;
                    illuminate(&film[line*width+i],c,a*(bell(d)+.16f*bell(d*.25f)));
                }
            }
        }
        for (int i=-4;i<=4;i++) {
            if (abs(i)<2 || (i==4 && half==1) || (i==-4 && half==-1)) continue;
            float x=i*.25f;
            float y=cy+half*height_factor*(1-x*x)*(half<0?68:49)*size;
            jewel(screen(240+x*r,y),size*(abs(i)==4?4.4f:2.1f),rgb(0xb6e4ff),appear,0);
        }
    }
}

/* Deterministic positions are stable between renders and resolutions. */
static uint32_t seed;
static float rnd(void) {
    seed=seed*1664525u+1013904223u;
    return (seed>>8)*(1.f/16777216.f);
}
static void sky(void) {
    float a=ease(f,0,29);
    /* Feather to native black at the edge of the splash. */
    V midnight=rgb(0x122b50);
    glow(screen(240,seat-42*size),122,midnight,.67f*a);
    for (int side=-1;side<=1;side+=2) {
        glow(screen(240+side*73*size,seat-44*size),87,midnight,.39f*a);
        glow(screen(240+side*63*size,seat-46*size),56,rgb(0x1f376a),.22f*a);
    }
    seed=621;
    for (int i=0;i<610;i++) {
        float x=rnd()-.5f,y=rnd()-.5f,h=rnd(),phase=2*pi*rnd();
        float z=(1+.29f*h*(size-1));
        V p=screen(240+398*x*z,seat-49*size+y*215*z);
        float vignette=sat((1-sq(x*2)-sq(y*2))*3);
        float value=a*vignette*(.59f+.36f*sinf(f*.068f+phase));
        V c=tint(rgb(0x82bfff),rgb(0xffdfaf),rnd());
        value*=ease(p.y,9,23)*(1-ease(p.y,251,262));
        value*=1-ease(f,102,120)*ease(p.y,161,183);
        if (value<=0) continue;
        if (i<45) jewel(p,1.3f+2.4f*h,c,value,.1f);
        else glow(p,(.48f+.75f*h)*z,c,value*(.4f+.67f*h));
    }
    orbit();
}

static V skin(V n,V screen) {
    V delta=sub(v(star.x,star.y,68*size),screen);
    float nearby=1/(1+dist2(delta)/sq(49*size));
    float lamp=nearby*sat(dot(n,unit(delta))+.12f);
    float key=sat(-.59f*n.x-.68f*n.y+.42f*n.z);
    float shade=sat(.55f-.36f*n.y+.30f*key-.32f*sq(1-n.z));
    float edge=1-sat(n.z);
    float rim=sat(.72f*n.x-.55f*n.y+.13f*edge);
    V c=tint(rgb(0x10153f),rgb(0x286ed6),shade);
    c=add(c,mul(rgb(0x40a5ed),sq(key)*.42f));
    c=add(c,mul(rgb(0x79d0ff),sq(edge)*(.38f+.85f*key)));
    c=add(c,mul(rgb(0x7962d6),sq(rim)*.41f));
    c=add(c,mul(rgb(0xffad65),lamp*(.62f+edge)*.75f));
    c=add(c,mul(rgb(0x3f9bf0),sq(sat(n.y))*sq(n.z)*.54f));
    c=add(c,mul(rgb(0x4ecaff),sq(sat(n.y))*.48f*edge));
    return c;
}

static V face(V c,V local) {
    float x=local.x*44,y=local.y*46;
    float cheek=fabsf(x);
    /* Three ambient shadows and two independent eyebrows. */
    int which=x< -11?0:x>11?2:1;
    float u=x-(which-1)*22, w=y+5.5f;
    float d=sq(u/12)+sq(w/13);
    c=mul(c,1-.43f*(1-ease(d,.56f,1.58f)));
    float arch=(cheek-22)/7.6f;
    float brow=y+23+2.5f*wonder+2.6f*bump(f,133,148)*(x<0)-2.2f*sq(arch);
    if (sq(arch)+sq(brow/1.7f)<1) return mul(c,.34f);
    if (sq(cheek-31)+sq(y-9)<2.5f || sq(cheek-35)+sq(y-10.4f)<1.7f ||
        sq(cheek-32.6f)+sq(y-13)<1.25f || sq(x-25)+sq(y-26)<10 ||
        sq(x-20)+sq(y-31)<4 || sq(x-16)+sq(y-34)<1.7f) c=mul(c,.55f);
    /* Lip corners lift before the grin opens. */
    u=x/(9+9*smile-5*wonder);
    float arch_lip=1-u*u;
    float gap=1+9.4f*smile+6*wonder;
    float lip=y-(11+4*arch_lip*(1-wonder));
    if (arch_lip>-.07f && lip>-1.12f && lip<gap*arch_lip+1.2f) {
        if (lip<.15f || lip>gap*arch_lip || arch_lip<0) return rgb(0x071537);
        if (lip<2.9f*smile && u*u<.78f) return tint(rgb(0xadcce4),rgb(0xfffffa),lip/3);
        if (sq(u+.07f)+sq(lip/gap-1.07f)*4.5f<.45f)
            return tint(rgb(0xfd8e89),rgb(0xc84461),sat(lip/gap));
        return tint(rgb(0x150f2c),rgb(0x87304c),sat(lip/gap));
    }
    return c;
}

static V eye(int i,V n,V uv,V p) {
    float o=opening[i], plane=uv.y-.14f+.19f*sq(uv.x);
    float lip=fmaxf(-plane-1.17f*o,plane-1.04f*o);
    if (lip>-.026f) {
        if (lip<.087f) return rgb(0x061438);
        return mul(skin(n,p),.87f);
    }
    V c=tint(rgb(0x657eb6),rgb(0xf8faff),sat(.29f+.85f*n.z-.18f*n.y));
    float ao=.81f+.19f*sat(-lip*3.7f);
    float cap=dot(n,gaze[i]);
    if (cap>.76f) {
        float u=n.x-gaze[i].x, y=n.y-gaze[i].y;
        float d=1-cap;
        c=rgb(0x04112b);
        V color=rgb(i==0?0x47bfff:i==1?0x45f4ea:0xffb157);
        V iris=tint(rgb(0x0b3a72),color,sat(.57f+y));
        float fibers=sinf(atan2f(y,u)*43+24*d);
        c=tint(c,iris,(.87f+.13f*fibers)*ease(d,.124f,.145f)*(1-ease(d,.20f,.228f)));
        c=add(c,mul(rgb(0xa8d9ff),bell((y+.46f)*5)*.18f));
        /* Fixed softbox and the moving star reflected in each pupil. */
        if (sq(u+.215f)+sq(y+.23f)<.014f || sq(u+.005f)+sq(y+.313f)<.002f)
            c=rgb(0xf7fdff);
        float dx=u-.20f-.07f*gaze[i].x, dy=y-.105f-.26f*gaze[i].y;
        float spark=sq(sqrtf(fabsf(dx))+sqrtf(fabsf(dy)));
        float radius=.21f+.16f*bump(f,68,89)+.10f*bump(f,117,134);
        c=add(c,mul(rgb(0xffae57),.49f*bell((dx*dx+dy*dy)*36)));
        c=tint(c,rgb(0xfffce5),1-ease(spark,.80f*radius,radius));
    }
    return mul(c,ao);
}
static V shade(int kind,V n,V local,V p) {
    if (kind>=EYE) return eye(kind-EYE,n,local,p);
    if (kind==HORN) {
        float key=sat(.49f-.45f*n.y+.35f*n.z-.50f*n.x);
        float band=.86f+.14f*cosf((p.y-center.y)*.91f/size+.42f*n.x);
        V c=tint(rgb(0xab3723),rgb(0xffc065),key);
        float gloss=bell((n.x+.37f)*3);
        return add(mul(c,band),mul(rgb(0xfff7ca),.58f*gloss*key+.30f*(1-n.z)));
    }
    if (kind==SOLE) return tint(rgb(0x1c3b84),rgb(0x5287cd),.5f-.4f*n.y);
    V c=skin(n,p);
    if (kind==BODY) {
        c=face(c,local);
        float shade=sq((fabsf(local.x*44)-21)/12)+sq((local.y*46-39)/17);
        c=mul(c,1-.46f*bell(shade));
    }
    if (kind==TUFT) c=mul(c,.88f);
    if (kind==PAW) c=add(c,mul(rgb(0x4db9fa),.059f*n.z));
    if (kind==VELVET) {
        V d=sub(p,center);
        float l=sqrtf(sq(d.x/(44*size))+sq(d.y/(46*size))+sq(d.z/(35*size)));
        c=mul(c,.69f+.31f*ease(l,1,1.24f));
    }
    return c;
}

static void actor(void) {
    float look=1-ease(f,122,136);
    float blink=1.13f*bump(f,52,59)+bump(f,81,87);
    float nod=bump(f,132,143);
    float catch=bump(f,71,80);
    float toss=bump(f,87,101);
    V watch=flight(f-2.5f);
    V a=unit(v(watch.x-240,watch.y-seat+49*size,64));
    float yaw=.30f*a.x*look;
    float pitch=.21f*a.y*look+.22f*(1-ease(f,8,29))+.10f*nod;
    float lean=.13f*a.x*look+.15f*catch-.15f*toss-.08f*nod;
    stretch=.94f+.06f*ease(f,9,25)+.065f*bump(f,13,30)-.078f*catch+
            .075f*toss-.085f*bump(f,50,61)-.045f*nod;
    rig=scaled(rotation(yaw,pitch,lean),size*(1+.4f*(1-stretch)),size*stretch,size);
    center=v(240+size*lean*16,seat-45*size*stretch,0);
    wonder=bump(f,30,58)+.59f*bump(f,95,120);
    smile=.63f*ease(f,12,33)-.62f*bump(f,31,58)+.29f*ease(f,57,76)-
          .55f*bump(f,95,120)-.30f*nod;
    for (int i=-1;i<=1;i++) {
        int j=i+1;
        float open=ease(f,9+5*j,16+5*j);
        float wink=i==0?ease(f,133,137)-ease(f,140,145):0;
        opening[j]=sat(open-blink-wink);
        V pos=point(i*22,-5.5f,i==0?33.7f:28.5f);
        eyes[j]=pos;
        V target=unit(v(watch.x-pos.x,watch.y-pos.y,34*size));
        gaze[j]=unit(tint(v(-.047f*i,-.025f,1),target,.49f*look));
    }
    for (int side=-1;side<=1;side+=2) {
        for (int i=0;i<=24;i++) {
            float k=i/24.f,r=(8.75f-7.72f*k)*size;
            V p=point(side*(30+8.5f*sinf(3.25f*k)),-31-25.6f*k,2+k*6);
            lump(p,r,r,r,0,HORN);
        }
        float wave=sinf(.17f*f+.8f*side);
        float kick=(wave*1.7f+4.9f*bump(f,84+side*4,107+side*4))*look;
        V foot=v(240+size*21*side,seat+size*(.2f-kick),size*28);
        arm(point(side*19,30,8),foot,size*10,VELVET);
        float tilt=side*(.33f+.017f*kick);
        lump(foot,size*11.5f,size*15.4f,size*10,tilt,PAW);
        lump(add(foot,v(0,3*size,8.2f*size)),size*6.5f,size*6.6f,size*2.8f,tilt,SOLE);
        for (int i=-1;i<=1;i++) {
            lump(add(foot,mul(v(3*side+3.8f*i,-6.3f+1.2f*side*i,8.5f),size)),
                 1.49f*size,2*size,1.55f*size,tilt,SOLE);
        }
        V paw=side>0?palm(f):v(240-42*size,seat+size*(-18+wave*look),19*size);
        V shoulder=point(side*36,10,2);
        arm(shoulder,paw,9.1f*size,VELVET);
        float wave_paw=side>0?ease(f,54,71)-ease(f,99,125):0;
        lump(paw,10*size,7*size,10*size,side*(-.43f+.24f*wave_paw),PAW);
        for (int i=-1;i<=1;i++) {
            V finger=add(paw,mul(v(side*(5+i*3.5f),4-2*i-wave_paw*(8-i),4-i*2),size));
            lump(finger,3.8f*size,4.8f*size,4*size,side*.42f,PAW);
        }
    }
    for (int i=-1;i<=1;i++) {
        float bend=1.5f+2.2f*bump(f,70,84);
        for (int j=0;j<=9;j++) {
            float k=j/9.f, r=(4.9f-4.28f*k)*size;
            V p=point(i*(3+k*6)+bend*k,-44-k*(11-5*abs(i)),7+3*k);
            lump(p,r,r,r,0,TUFT);
        }
    }
    solid(center,scaled(rig,44,46,35),BODY);
    for (int i=0;i<3;i++) solid(eyes[i],scaled(rig,10.78f,12.35f,10.4f),EYE+i);
}

static void signature(void) {
    if (f<104) return;
    for (int j=175*scale;j<228*scale;j++) for (int i=150*scale;i<330*scale;i++) {
        float x=(i+.5f)/scale,y=(j+.5f)/scale;
        float t=(x-240)/type_size+55.28f;
        float reveal=ease(f,104+.155f*t,118+.155f*t);
        float h=(y-type_top-3.4f*(1-reveal))/type_size;
        if (!ink(t,h) || (fabsf(t-57.91f)<2.1f && h<5)) continue;
        float beam=bell((x-star.x)*.072f)*ease(f,106,119)*(1-ease(f,132,146));
        V c=tint(rgb(0x95dafe),rgb(0xe8effc),ease(t,39,55));
        c=add(c,mul(rgb(0xffc282),beam*.53f));
        Pixel *pixel=&film[j*width+i];
        pixel->color=pack(tint(rgb(pixel->color),c,reveal));
    }
}

static void comet(void) {
    float k=ease(f,0,6);
    V flame=rgb(0xffad46);
    seed=1138;
    for (int i=1;i<=180;i++) {
        float t=i/180.f;
        V p=flight(f-t*13);
        float distance=sqrtf(dist2(sub(p,star)));
        float atten=sat(distance*.20f)*k*(1-t);
        if (f-t*13>72 && f-t*13<91) atten=0;
        float dx=rnd()-.5f, dy=rnd()-.5f, r=.56f+rnd()*.64f;
        if (atten<.025f) continue;
        V c=tint(flame,rgb(0x70beff),t);
        glow(p,3.4f-2.9f*t,c,.043f*atten);
        glow(p,1.04f-.86f*t,c,.26f*atten);
        if (i%3==0) {
            float jitter=1+t*10;
            V pos=add(p,v(jitter*dx,jitter*dy+3*t,0));
            glow(pos,r,c,atten*1.2f);
        }
    }
    float radiance=1+.69f*bump(f,50,59)+.55f*bump(f,72,84)+.50f*bump(f,129,142);
    float r=(9.5f+2*bump(f,66,101)-4.15f*ease(f,134,149))*radiance;
    glow(star,4.6f*r,flame,.13f*k);
    glow(star,1.1f*r,flame,.58f*k);
    jewel(star,r,rgb(0xffcd65),k,.26f*sinf(f*.19f)*(1-ease(f,128,149)));
}

static void draw(int index) {
    f=fminf(index,150);
    size=mix(1.51f,1,ease(f,37,121));
    seat=149+53*(1-ease(f,73,121));
    star=flight(f);
    light=ease(f,0,36);
    if (!index) return;
    for (int i=0;i<width*height;i++) film[i]=(Pixel){0,-1000};
    sky();
    actor();
    signature();
    comet();
}

#include "raster.h"

static void output(void) {
    for (int y=0;y<height;y+=AA) {
        unsigned char *row=image[y/AA];
        for (int x=0;x<width;x+=AA) {
            unsigned r=0, g=0, b=0;
            for (int j=0;j<AA;j++) for (int i=0;i<AA;i++) {
                Pixel p=film[(y+j)*width+x+i];
                float a=p.depth>-1000?.16f+.84f*light:1;
                r+=(p.color>>16)*a; g+=((p.color>>8)&255)*a; b+=(p.color&255)*a;
            }
            float k=ease(f,0,7)/(AA*AA);
            row[3*(x/AA)]=channel(r*k);
            row[3*(x/AA)+1]=channel(g*k);
            row[3*(x/AA)+2]=channel(b*k);
        }
        if (fwrite(row,3,width/AA,stdout)!=(size_t)width/AA) exit(1);
    }
}
