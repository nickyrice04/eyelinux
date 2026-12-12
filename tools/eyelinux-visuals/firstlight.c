/* SPDX-License-Identifier: MIT
 * First Light. One ordered pixel contour doubles as a boot progress meter.
 * The small constellation in the body and the stars in the eye whites are
 * generated in the same coordinates, so every grain has a destination.
 */
enum { N=201 };
#include "outline.h"

static void face(void) {
    float features_in=ease(f,109,124);
    float blink=ease(f,128,131)-ease(f,132,136)
               +ease(f,143,146)-ease(f,147,151);
    if(f>=124) {
        int look=(int)roundf(ease(f,124,128)-ease(f,136,142));
        for(int e=-1;e<=1;e++) {
            float cx=13*e,cy=27+abs(e);
            for(int j=-6;j<=6;j++) for(int i=-5;i<=5;i++) {
                int lid=(int)roundf(6*(1-blink));
                int visible=lid?abs(j)<=lid && eye(i,j,look):j==(abs(i)>3?0:1);
                if(visible) square(px(cx+i),py(cy+j),pitch,white);
            }
            /* A subtle pulse in the catchlights survives the two holds. */
            if(f<156 && blink<.15f)
                spot(px(cx+look-1),py(cy-1),6,6,mul(white,.13f*soft((f-140)/8)));
        }
    }
    if(features_in<=0) return;
    RGB soft_white=mul(white,features_in);
    for(int e=-1;e<=1;e++) {
        for(int i=-2;i<=2;i++) {
            int y=17+abs(e)+(abs(i)==2)+(int)roundf(blink);
            square(px(13*e+i),py(y),pitch,soft_white);
        }
    }
    for(int s=-1;s<=1;s+=2) {
        square(px(17*s),py(37),pitch,soft_white);
        square(px(19*s),py(36),pitch,soft_white);
        square(px(19*s),py(39),pitch,soft_white);
    }
    /* Only a small upturn when he looks back. */
    float smile=ease(f,128,154);
    for(int i=-7;i<=7;i++) {
        int y=(int)roundf(41+smile-2.7f*sq(i/7.f)*(.5f+.5f*smile));
        square(px(i),py(y),pitch,soft_white);
    }
}

/* The camera pulls back through a sheet of stars. Model a short exposure
 * using samples along each star's radial trajectory, with a bright tip.
 * Everything in this pass is behind the opaque character. */
static void sky(void) {
    if(f<=151) return;
    float time=ease(f,151,195);
    float expand=ease(f,151,177);
    float peak=soft((f-169)/7);
    float light=ease(f,151,168)*(.67f+.45f*peak);
    float span=80+151*expand;
    float band=23+78*expand;
    float core_y=111;
    float travel=.37f+.52f*expand+.11f*time;
    for(int j=9*scale;j<236*scale;j++) {
        float y=(j+.5f)/scale-core_y;
        float envelope=ease(y,106,46);
        if(envelope==0) continue;
        for(int i=(int)((240-span)*scale);i<(int)((240+span)*scale);i++) {
            float x=(i+.5f)/scale-240;
            float r=sq(x/span)+sq(y/band);
            if(r>=1) continue;
            float v=y-.036f*x-5*sinf(x*.021f+time);
            float m=sq(1-r)*envelope*light;
            float a=x/(1.4f*travel),b=v/(.64f*travel);
            int u=(int)(D*.5f+a*1.59f+b*1.12f);
            int w=(int)(D*.5f-a*1.12f+b*1.59f);
            u=u<0?0:u<D?u:D-1;
            w=w<0?0:w<D?w:D-1;
            RGB color=rgb(atlas[w][u]);
            float veil=soft(v/(23+14*peak));
            float mist=soft((y+.17f*x)/49);
            float horizon=soft(y/4.8f)+.91f*soft(y/.62f);
            color=mul(color,.27f+1.42f*veil);
            color=add(color,mul(rgb(0x6125c1),mist));
            color=add(color,mul(rgb(0xffdaff),horizon*(.13f+.87f*peak)));
            scene[j*width+i]=pack(mul(color,m));
        }
    }
    seed=19571;
    for(int i=0;i<1650;i++) {
        float a=rnd()*6.2831853f,depth=rnd();
        float radius=40+rnd()*182;
        float h=.25f+.75f*rnd();
        float speed=mix(.19f,.98f,depth);
        float k=1-(1-travel)*speed;
        float dx=radius*cosf(a),dy=radius*.69f*h*sinf(a);
        float x=dx*k,y=dy*k;
        float envelope=ease(fabsf(x),218,149)*ease(fabsf(y),94,47)*ease(y,61,43);
        float amp=light*envelope*sq(depth);
        if(amp<.023f) continue;
        float s=.35f+.97f*sq(depth);
        RGB color=mul(tint(ice,lilac,h),amp);
        float dv=.0023f*peak*speed;
        for(int j=1;j<=12 && dv>.00045f;j++)
            spot(240+x-dx*j*dv,core_y+y-dy*j*dv,s,s,mul(color,.52f*(1-j/13.f)));
        if(i%11==0 && depth>.76f)
            star(240+x,core_y+y,.67f*s,mul(color,1.75f));
        else spot(240+x,core_y+y,s,s,mul(color,2.35f));
    }
    for(int side=-1;side<=1;side+=2) {
        float x=240+side*(44+43*expand);
        spot(x,core_y,104,1.7f,mul(lilac,peak*light*.82f));
        spot(x,core_y,52,9,mul(ice,peak*light*.63f));
    }
}

static void signature(void) {
    if(f<=154) return;
    float finish=ease(f,154,192);
    float s=1.32f+.085f*(1-finish);
    /* The feet recede before the letters rise. Preserve clear space even
     * for the first dim strokes under the widest stance. */
    float top=183+40*(1-ease(f,154,181));
    for(int j=181*scale;j<262*scale;j++) {
        float y=((j+.5f)/scale-top)/s;
        for(int i=154*scale;i<326*scale;i++) {
            float x=((i+.5f)/scale-240)/s+55.28f;
            if(!ink(x,y)) continue;
            float u=ease(f,154+.16f*fabsf(x-55),176+.16f*fabsf(x-55));
            scene[j*width+i]=pack(mul(tint(lilac,white,u),u));
        }
    }
    float glint=ease(f,170,181)*(1-ease(f,182,195));
    if(glint>0) {
        float x=240+2.63f*s,y=top+1.03f*s;
        spot(x,y,19,17,mul(lilac,.44f*glint));
        star(x,y,1.62f,mul(white,glint));
    }
}

static void draw(int index) {
    static int ready;
    if(!ready) {silhouette();galaxy();ready=1;}
    f=fminf(index,195);
    memset(scene,0,sizeof(unsigned)*width*height);
    if(f<=0) return;
    float pull=ease(f,151,182);
    float breathe=ease(f,113,127)*(1-ease(f,149,165));
    pitch=2.5f-.5f*pull+.026f*breathe*sinf((f-116)*.21f);
    origin=135-32*pull-32.5f*pitch+breathe*(1.21f*soft((f-132)/3)+1.35f*soft((f-145)/3));
    sky();
    body(ease(f,122,98),ease(f,104,123));
    starlight(1);
    dust();
    face();
    signature();
}
