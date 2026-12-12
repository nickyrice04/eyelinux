/* SPDX-License-Identifier: MIT
 * A tiny Seymour in a 25 x 22 cell. Local zero is the ground between his
 * feet. Draw the far limbs first, then the body and the near limbs. */
#ifndef EYELINUX_RUNNER_H
#define EYELINUX_RUNNER_H

// The same orange lights the rim of the sprite and dots the i.
enum { RUNNER_ORANGE = 0xff8936 };

typedef unsigned char runner_cell[22][25];
static inline void runner_put(runner_cell pic,int x,int y,int color) {
    if (x>=-12 && x<=12 && y>=-22 && y<0) pic[y+22][x+12]=(unsigned char)color;
}

/* Two straight segments per limb. Light falls on the upper edge, with
 * the far side one shade cooler. */
static inline void runner_limb(runner_cell pic,int x,int y,int u,int v,
                               int a,int b,int near_side,int foot) {
    for(int part=0;part<2;part++) {
        int dx=u-x,dy=v-y;
        int nx=dx<0?-dx:dx,ny=dy<0?-dy:dy;
        int n=nx>ny?nx:ny;
        if(!n) n=1;
        for(int i=0;i<=n;i++) {
            int px=x+(i*dx+(dx<0?-n/2:n/2))/n;
            int py=y+(i*dy+(dy<0?-n/2:n/2))/n;
            for(int j=-1;j<=1;j++) for(int k=-1;k<=1;k++)
                if(j*j+k*k<=1 || (i<n && i>0))
                    runner_put(pic,px+k,py+j,near_side?5-j:3-j);
        }
        x=u; y=v; u=a; v=b;
    }
    if(foot) for(int k=-1;k<3;k++) {
        runner_put(pic,a+k,b,near_side?6:4);
        runner_put(pic,a+k,b+1,near_side?4:2);
    }
    runner_put(pic,a,b-1,near_side?7:5);
}

/* 0 stand, 1 run, 2 land, 3 leap, 4 tuck, 5 vault, 6 reach, 7 cheer. */
static inline void runner(int stance,int beat) {
    // Only the pause on the l reveals a face.
    static const unsigned colors[]={
        0,0x512314,0x7c3419,0xa3491e,0xcf6022,0xe97429,RUNNER_ORANGE,0xffbf7a
    };
    static const char *const body[]={
        "..6.....6.....6..",
        ".65....5656...56.",
        ".55..6665556..55.",
        "..5665555555665..",
        "..6555555555555..",
        ".655544444444555.",
        ".554444444444445.",
        ".544444444444444.",
        "55444444444444444",
        "54444444444444444",
        "54444444444444434",
        "54444444444444334",
        "54444444444433334",
        "44444444443333334",
        ".433333333333333.",
        "..3333333333333..",
        "....222222222...."
    };
    /* Tuft height, near and far feet, near and far hands. The hands swing
     * across the belly on passing frames and back on the opposite stride. */
    static const signed char cycle[8][9]={
        {-20, -6,-3, 5,-2, -2,-6, -11,-11},
        {-19, -7,-5, 3,-2, -3,-5, -10,-10},
        {-20, -5,-7, 0,-2, -6,-5,   9,-10},
        {-21,  1,-6,-5,-2, -9,-8,  10,-12},
        {-20,  5,-2,-6,-3,-11,-11,  9,-10},
        {-19,  3,-2,-7,-5,-10,-10,  9, -7},
        {-20,  0,-2,-5,-7, -7,-6,   9, -5},
        {-21, -5,-2, 1,-6, -4,-6, -10,-12}
    };
    runner_cell pic={{0}};
    int top=-20,lean=0,shorten=0;
    int lx=-4,ly=-2,rx=4,ry=-2,ax=-10,ay=-5,bx=10,by=-5;
    switch(stance) {
    case 1: {
        const signed char *p=cycle[beat&7];
        top=p[0]; lx=p[1]; ly=p[2]; rx=p[3]; ry=p[4];
        ax=p[5]; ay=p[6]; bx=p[7]; by=p[8]; lean=1; shorten=1;
        break;
    }
    case 2:
        top=-17; shorten=3; lx=-6; rx=5; ax=-10; ay=-4; bx=9; by=-4; lean=1; break;
    case 3:
        top=-21; lean=1; shorten=1; lx=-9; ly=-4; rx=7; ry=-3;
        ax=-11; ay=-12; bx=11; by=-17; break;
    case 4:
        top=-18; shorten=1; lx=-4; ly=-4; rx=4; ry=-4;
        ax=-3; ay=-6; bx=4; by=-6; break;
    case 5:
        top=-18; shorten=2; lx=-7; ly=-21; rx=5; ry=-21;
        ax=0; ay=-2; bx=10; by=-10; break;
    case 6:
        top=-21; lx=-2; rx=5; ax=-9; ay=-14; bx=10; by=-11; break;
    case 7:
        top=-20; ax=-11; ay=-16; bx=11; by=-16; break;
    }
    int hip=stance==5 ? -16 : top+14-shorten;
    int arm=stance==5 ? -9 : top+11-(shorten>1);
    runner_limb(pic,2,hip,(rx+3)/2,ry-1,rx,ry,0,1);
    runner_limb(pic,6,arm,bx<0?3:9,arm,bx,by,0,0);
    runner_limb(pic,-3,hip,(lx-4)/2,ly-1,lx,ly,1,1);

    int row=0;
    for(int j=0;j<17;j++) {
        if((shorten>=1 && j==15) || (shorten>=2 && j==4) ||
           (shorten>=3 && j==14)) continue;
        int x0=(j<11 ? lean : 0)-8;
        int y=stance==5 ? -5-row : top+row;
        for(int i=0;i<17;i++) {
            int c=body[j][i];
            if(stance==0 && j==8 && (i==4 || i==8 || i==12)) c='7';
            if(c!='.') runner_put(pic,x0+i,y,c-'0');
        }
        row++;
    }
    int elbow=stance==5 ? -4 : (ax>-5?-7:-9);
    int bend=arm+(ay<arm ? -1 : 1);
    if(stance==5) bend=-4;
    if(ax>-5 && stance!=5) bend=arm+3;
    runner_limb(pic,-6,arm,elbow,bend,ax,ay,1,0);
    for(int y=0;y<22;y++) for(int x=0;x<25;x++)
        if(pic[y][x]) tile(x-12,y-22,colors[pic[y][x]]);
}
#endif
