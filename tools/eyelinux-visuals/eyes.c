/* The Late Dot. Original artwork and timing. MIT. Render at build time only.
 * The smallest useful canvas is 480 x 232. Coordinates below are in that grid.
 * Stroke paths are round-ended capsules. Downsample 2x2 for soft edges.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { W = 480, H = 232, N = 114, MAX_SCALE = 3 };
typedef unsigned Color;
static Color film[W * H * 4 * MAX_SCALE * MAX_SCALE];
static unsigned char row[W * MAX_SCALE * 3];
static int scale, width, height;
static const Color navy = 0x101d39, gold = 0xffb454, milk = 0xfff8e9, sky = 0x74c8ff;
static const double pi = 3.14159265358979323846;

static double clamp(double x) { return fmin(1, fmax(0, x)); }
static double mix(double a, double b, double t) { return a + (b - a) * t; }
static double ramp(double t, double lo, double hi) { return clamp((t-lo)/(hi-lo)); }
static double ease(double t, double a, double b) {
    double k = ramp(t,a,b);
    return k*k*(3-2*k);
}
static double arc(double t, double a, double b) {
    double k = ramp(t,a,b);
    return 4*k*(1-k);
}

static void oval(double x, double y, double rx, double ry, Color c) {
    if (rx < .1 || ry < .1) return;
    x *= scale; y *= scale; rx *= scale; ry *= scale;
    int top = fmax(0, ceil(y-ry-.5)), end = fmin(height,ceil(y+ry-.5));
    for (int v=top; v<end; ++v) {
        double dy = (v+.5-y)/ry, dx = rx*sqrt(fmax(0,1-dy*dy));
        int left = fmax(0, ceil(x-dx-.5)), right = fmin(width,ceil(x+dx-.5));
        for (int u=left; u<right; ++u) film[v*width+u] = c;
    }
}

static void spot(double x,double y,double r,Color c) { oval(x,y,r,r,c); }

/* Use subpixel spacing for circular joins, including tapered strokes. */
static void stroke(double x,double y,double a,double b,double r,double s,Color c) {
    int steps = 1 + (int)(hypot(a-x,b-y)*1.5);
    for (int j=0; j<=steps; ++j) {
        double t = (double)j/steps;
        spot(mix(x,a,t), mix(y,b,t), mix(r,s,t), c);
    }
}

static void star(double x,double y,double r,Color c) {
    if (r <= 0) return;
    for (int d=-1; d<=1; d+=2) {
        stroke(x,y,x+d*r*.85,y,r*.34,0,c);
        stroke(x,y,x,y+d*r,r*.34,0,c);
    }
}

static void spark(double x,double y,double t,double size) {
    for (int i=0; i<6; ++i) {
        double theta = .2 + i*pi/3;
        double d = size*(1 + t*.85);
        star(x + cos(theta)*d,y + sin(theta)*d,size*.22*sin(pi*t), i%2 ? gold : sky);
    }
}

/* Scale each glyph from its own baseline on consecutive beats. */
static void glyph(int i, double k) {
    if (k < .01) return;
    const double left[] = {87,130,173,225,248,268,316,364};
    double x = left[i], y = 167, w = 5.65*k;
    Color ink = i<3 ? sky : milk;
#define LINE(a,b,c,d) stroke(x+k*(a),y+k*(b),x+k*(c),y+k*(d),w,w,ink)
    switch (i) {
    case 0:
        LINE(0,-46,0,0); LINE(0,-46,28,-46); LINE(0,-23,23,-23); LINE(0,0,28,0);
        break;
    case 1:
        LINE(0,-31,14,-1); LINE(30,-31,12,8);
        LINE(12,8,7,14); LINE(7,14,1,15);
        break;
    case 2:
        for (double a=.87; a<2*pi; a+=.04)
            LINE(17+17*cos(a),-16+16*sin(a),17+17*cos(a+.04),-16+16*sin(a+.04));
        LINE(2,-15,34,-15);
        break;
    case 3:
        LINE(0,-48,0,-6); LINE(0,-6,2,-2); LINE(2,-2,6,0);
        break;
    case 4: LINE(0,-31,0,0); break;
    case 5:
    case 6: {
        int n = i==5;
        for (double a=0; a<pi; a+=.04)
            LINE(15+15*cos(a),-16+(n?-15:16)*sin(a),
                 15+15*cos(a+.04),-16+(n?-15:16)*sin(a+.04));
        if (n) { LINE(0,0,0,-31); LINE(30,0,30,-16); }
        else   { LINE(0,-16,0,-31); LINE(30,0,30,-31); }
        break;
    }
    case 7: LINE(0,0,29,-31); LINE(0,-31,29,0); break;
    }
#undef LINE
}

static void eye(double x, double y, double r, double squash, double blink,
                double lookx, double looky, Color iris) {
    double a = r/squash, b = r*squash;
    if (blink >= .93) {
        if (y>104 && (fabs(x-240)>1 || squash<.8)) stroke(x-a*.65,y+.1*b,x+a*.65,y-.045*b,.18*r,.18*r,sky);
        stroke(x-a*.62,y+.1*b,x+a*.62,y-.045*b, .12*r,.12*r,navy);
        return;
    }
    b *= (1-blink);
    oval(x,y,a,b,navy);
    oval(x,y,a*.91,b*.91,0xb0cde3);
    oval(x,y-.105*b,a*.89,b*.81,milk);
    x += a*.32*lookx; y += b*.31*looky;
    oval(x,y,a*.515,b*.56,iris);
    oval(x,y-.042*b,a*.409,b*.44,navy);
    oval(x-a*.153,y-.22*b,a*.132,b*.128,0xffffff);
    oval(x+a*.185,y+.10*b,a*.066,b*.062,0xffffff);
}

/* The monster's forehead and horns rise behind the eyes. The face folds
 * down as the upper half peeks over the three blue letters.
 */
static void seymour(double x, double y, double appear, double leap, double pop) {
    if (appear < .01) return;
    double h = appear*(1 + .08*pop), chin = ease(leap,0,.92);
    double base = y + h*mix(27,3,chin);
    for (int d=-1; d<=1; d+=2) {
        double hx=x+d*51, hy=y-23*h;
        stroke(hx,hy,hx+d*12*h,hy-15*h,12*h,8*h,0xe77a43);
        stroke(hx+d*12*h,hy-15*h,hx+d*8*h,hy-32*h,8*h,1.7*h,0xffd280);
        stroke(hx,hy-4*h,hx+d*11*h,hy-15*h,10*h,7*h,gold);
        stroke(hx+d*9*h,hy-18*h,hx+d*8*h,hy-24*h,2.5*h,1.4*h,milk);
    }
    oval(x,y-1*h,77*h,49*h,0x437bcb);
    oval(x,base-12*h,78*h,37*h*(1-.45*chin),0x437bcb);
    oval(x,y-5*h,74*h,45*h,sky);
    oval(x,y-2*h,74*h,44*h,0x539deb);
    for (int i=-1; i<=1; ++i) {
        stroke(x+i*5*h,y-44*h,x+i*14*h,y-(62-8*abs(i))*h,7*h,1.7*h,0x539deb);
    }
    for (int d=-1; d<=1; d+=2) {
        double u=x+d*43;
        stroke(u-6*h,y-28*h,u,y-30*h,2.5*h,3*h,0x245a9d);
        stroke(u,y-30*h,u+6*h,y-28*h,3*h,2.5*h,0x245a9d);
        for (int i=0; i<3; ++i)
            spot(x+d*(52+6*i)*h,y+(13+6*(i%2))*h,2.1*h,0x245a9d);
    }
    if (chin<.98) {
        double grin=h*(1-chin)*ease(appear,.7,1);
        double lip = y + 23*h;
        for (int j=-25; j<=25; ++j) {
            double curve=1-j*j/625.;
            stroke(x+j*grin,lip-3*grin+5*curve*grin,x+j*grin,lip-3*grin+21*curve*grin,
                   1.8*grin,1.8*grin,navy);
        }
        oval(x,lip+14*grin,10*grin,3*grin,0xff7663);
        stroke(x-15*grin,lip+4*grin,x+15*grin,lip+4*grin,2*grin,2*grin,milk);
    }
}

static void draw(double f) {
    memset(film,0,width*height*sizeof(*film));
    double leap = ease(f,63,82), appear = ease(f,44,54);
    double jump = 22*arc(f,63,82);
    double gather = 10*arc(f,56,65), landing = 4*arc(f,82,87);
    double x = mix(240,146,leap), y = mix(116,77,leap) - jump + gather + landing;
    double roll = ramp(f,0,16), distance = 21 + 218*pow(1-roll,1.3);
    double wings = distance + 23*ease(f,16,25) + 6*arc(f,16,25) + 6*arc(f,36,44);
    double squash = 1 + .23*arc(f,14,19) - .1*arc(f,19,25) - .13*arc(f,56,65)
                    + .09*arc(f,65,75) - .13*arc(f,82,87);
    double radius = mix(21,18,leap)*ease(f,0,4);
    double glance = ease(f,24,28)-ease(f,32,36);
    double together = ease(f,43,46)-ease(f,54,57);
    double right = ease(f,65,72)-ease(f,100,104);
    double spin = (distance-21)/21;

    /* Wiping the bottom edge behind the E keeps the emerging word crisp. */
    seymour(x,y,appear,leap,arc(f,52,58));
    if (f>=64) {
        int cut = (int)(scale*mix(200,103,ease(f,64,80)));
        memset(film+width*cut,0,width*(height-cut)*sizeof(*film));
    }

    if (f>=4 && f<16) {
        for (int d=-1; d<=1; d+=2)
            for (int j=0;j<3;++j)
                stroke(x+d*(distance+29),y-7+7*j,x+d*(distance+49+9*(j%2)),y-7+7*j,
                       1.8*arc(f,0,16),.1,0x529ee9);
    }
    for (int d=-1; d<=1; d+=2) {
        double cx=x+d*wings, cy=y-10*arc(f,16,25)-6*arc(f,36,44);
        double gx=-d*(1-glance)*(1-together)*(1-right)*(1-.88*leap);
        double gy= -glance;
        if (f<16) { gx=-d*cos(spin); gy=sin(spin); }
        double blink = arc(f,15,19) + arc(f,37,41) + (d==1 ? arc(f,105,109):0);
        eye(cx,cy,radius,squash,blink,gx+right,gy+.28*right, d<0?0x2498ea:0xf57c50);
    }
    if (f>=29) {
        double down = ramp(f,29,37), lift = 25*arc(f,37,44) + 5*arc(f,44,48);
        double cy = y - 104*(1-down*down) - lift;
        double s = squash + .17*arc(f,30,37)-.29*arc(f,36,39)-.09*arc(f,43,46);
        double track = ease(f,49,52)-ease(f,53,56);
        eye(x,cy,radius*ease(f,29,33),s,arc(f,36,38)+arc(f,59,63),right-track,.9*(1-appear)+.3*right,0x1cbeac);
    }
    if (f>=16 && f<24) spark(x,y, ramp(f,16,24),26);
    if (f>=37 && f<44) spark(x,y+5, ramp(f,37,44),29);

    for (int i=0;i<8;++i) {
        double t=f-72-2*i;
        glyph(i,ease(t,0,8)+.09*arc(t,5,12));
    }
    /* The late dot jumps out of the last eye and lands on the i. */
    if (f>=87) {
        double p=ramp(f,87,97);
        double dx=mix(204,248,p), dy=mix(81,117,p)-49*arc(f,87,97)-9*arc(f,97,102);
        if (f<97) star(dx,dy,10*ease(f,87,90),gold);
        spot(dx,dy,6.6*ease(f,90,97),gold);
        if (f>=97 && f<104) spark(dx,dy,ramp(f,97,104),11);
    }
}

int main(int argc, char **argv) {
    if (argc!=2) return 2;
    int factor = atoi(argv[1]);
    if (factor<1 || factor>MAX_SCALE) return 2;
    scale = 2*factor; width = W*scale; height = H*scale;
    for (int frame=0; frame<N; ++frame) {
        draw(frame);
        for (int y=0;y<height;y+=2) {
            for (int x=0;x<width;x+=2) {
                Color *p = film + y*width+x;
                for (int j=0;j<3;++j) {
                    int shift = 16-8*j;
                    int sum = ((p[0]>>shift)&255)+((p[1]>>shift)&255)
                            +((p[width]>>shift)&255)+((p[width+1]>>shift)&255);
                    row[3*(x/2)+j] = (sum+2)/4;
                }
            }
            if (fwrite(row,3,width/2,stdout)!=(size_t)width/2) return 1;
        }
    }
    return 0;
}
