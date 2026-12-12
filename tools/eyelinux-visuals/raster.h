/* SPDX-License-Identifier: MIT
 * Output contract shared by the offline renderers. Each frame has raw RGB
 * samples for independent checks, then losslessly filtered rows for PNG.
 */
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

static void output(void);

int main(int argc, char **argv) {
    if (argc<2) return 2;
    int factor=atoi(argv[1]);
    if (factor<1 || factor>MAX_SCALE) return 2;
    scale=AA*factor; width=W*scale; height=H*scale;
#ifdef SESSION_FRAMES
    if (argc==3 && (!strcmp(argv[2],"--session") || !strcmp(argv[2],"--screening")))
        return session(!strcmp(argv[2],"--screening"));
#endif
    if (argc==3 && !strcmp(argv[2],"--png-rows")) {
        for (int i=0;i<N;i++) { draw(i); output(); filtered(); }
    } else if (argc>2) {
        for (int i=2;i<argc;i++) { draw(atoi(argv[i])); output(); }
    } else {
        for (int i=0;i<N;i++) { draw(i); output(); }
    }
    return 0;
}
