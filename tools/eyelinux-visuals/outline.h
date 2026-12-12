/* SPDX-License-Identifier: MIT
 * Shared opening for First Light and Iris. Each film sets N and draw().
 */
#include "starlight.h"

enum { GRID=81, HALF=40, TOP=7 };
static float f,pitch,origin;
static float center=240;
static float px(float x) {return center+pitch*x;}
static float py(float y) {return origin+pitch*y;}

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
