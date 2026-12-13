// SPDX-License-Identifier: MIT
// Scratch-only n-gram layout replay. No model inputs. One reader, one I/O
// per distinct requested block, no eviction or changes to global policy.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { HEADS=16, ROW=144, FIELDS=3, LIMIT=32*HEADS, MAX_OPS=FIELDS*LIMIT,
       MAX_BLOCK=16384, RECORDS=1048576, REPEATS=8 };
typedef struct { int fd, packed; unsigned block, records; size_t bytes; void *map; } Table;
typedef struct { unsigned src, dst, n; } Piece;
typedef struct { Piece op[MAX_OPS]; unsigned count, blocks[MAX_OPS], used; } Request;
static unsigned widths[FIELDS]={128,8,8};
static unsigned prefix[FIELDS]={0,128,136};

static _Noreturn void die(const char *msg) {
    fprintf(stderr,"layout failed: %s (errno=%d)\n",msg,errno);
    exit(1);
}
static uint64_t now(void) {
    struct timespec t;
#ifdef __APPLE__
    // Durations only. Darwin's coarse monotonic ticks can hide a warm gather.
    if (clock_gettime(CLOCK_UPTIME_RAW,&t)) die("clock");
#else
    if (clock_gettime(CLOCK_MONOTONIC,&t)) die("clock");
#endif
    return (uint64_t)t.tv_sec*1000000000+(uint64_t)t.tv_nsec;
}
static uint32_t next(uint32_t x) {
    x^=x<<13; x^=x>>17; x^=x<<5;
    return x;
}
static uint32_t word(uint32_t row,uint32_t i) {
    uint32_t x=(row*0x9e3779b9u+i*0x369dea0fu)^0x7439e251u;
    x=(x^(x>>16))*0x7feb352du;
    x=(x^(x>>15))*0x846ca68bu;
    return x^(x>>16);
}
static void allocate(void **ptr,size_t size) {
    if (posix_memalign(ptr,MAX_BLOCK,size)) die("aligned allocation");
}

static void direct(int fd, int on) {
#ifdef __APPLE__
    if (fcntl(fd,F_NOCACHE,on)) die("F_NOCACHE");
#else
    int f=fcntl(fd,F_GETFL);
    if (f<0 || fcntl(fd,F_SETFL,on ? f|O_DIRECT : f&~O_DIRECT)<0) die("O_DIRECT");
#endif
}

static unsigned position(const Table *t,unsigned row,unsigned field) {
    if (!t->packed) return prefix[field]*t->records+row*widths[field];
    unsigned per=t->block/ROW;
    return (row/per)*t->block+(row%per)*ROW;
}

static void create(Table *t,unsigned records,unsigned block,int packed) {
    char path[]="lexical-XXXXXXXX";
    int fd=mkstemp(path);
    if (fd<0 || unlink(path)) die("create anonymous scratch");
    unsigned per=block/ROW;
    size_t bytes=packed ? (size_t)((records+per-1)/per)*block : (size_t)records*ROW;
    if (bytes%block || bytes>160u*1024*1024) die("size bound");
    *t=(Table){.fd=fd,.block=block,.records=records,.bytes=bytes,.packed=packed};
    direct(fd,1);
    void *data=NULL;
    allocate(&data,bytes);
    memset(data,0,bytes);
    for (unsigned row=0;row<records;row++) {
        for(unsigned f=0;f<FIELDS;f++) {
            unsigned at=position(t,row,f)+(packed?prefix[f]:0);
            uint32_t *dst=(uint32_t *)((char *)data+at);
            for (unsigned i=0;i<widths[f]/4;i++) dst[i]=word(row,prefix[f]/4+i);
        }
    }
    for (size_t pos=0;pos<bytes;) {
        size_t size=bytes-pos;
        if (size>4u*1024*1024) size=4u*1024*1024;
        if (pwrite(fd,(char *)data+pos,size,pos)!=(ssize_t)size) die("short write");
        pos+=size;
    }
    if (fsync(fd)) die("flush");
    free(data);
}

static void plan(const Table *t,unsigned n,const unsigned *ids,int *lookup,Request *r) {
    r->used=r->count=0;
    for (unsigned i=0;i<n;i++) {
        for (unsigned f=0;f<(t->packed?1u:FIELDS);f++) {
            unsigned at=position(t,ids[i],f), block=at/t->block;
            unsigned width=t->packed?ROW:widths[f];
            if ((at%t->block)+width>t->block || at+width>t->bytes) die("row span");
            if (!t->map && lookup[block]<0) {
                lookup[block]=(int)r->used;
                r->blocks[r->used++]=block;
            }
            unsigned src=t->map ? at : (unsigned)lookup[block]*t->block+at%t->block;
            r->op[r->count++]=(Piece){src,i*ROW+prefix[f],width};
        }
    }
    for(unsigned i=0;i<r->used;i++) lookup[r->blocks[i]]=-1;
}

static uint64_t gather(const Table *t, unsigned n, const unsigned *ids,
                       const uint32_t *oracle, int *lookup, void *scratch,
                       Request *req, unsigned *pages, uint64_t *io) {
    _Alignas(64) uint32_t out[LIMIT*ROW/4];
    memset(out,0xDA,n*ROW);
    uint64_t a=now();
    plan(t,n,ids,lookup,req);
    uint64_t before=now();
    if (!t->map) {
        for (unsigned i=0;i<req->used;i++) {
            ssize_t bytes=pread(t->fd,(char *)scratch+i*t->block,t->block,
                                (off_t)req->blocks[i]*t->block);
            if (bytes!=(ssize_t)t->block) die("short read");
        }
    }
    uint64_t read_end=now();
    const char *src=t->map ? t->map : scratch;
    for (unsigned i=0;i<req->count;i++) {
        Piece p=req->op[i];
        memcpy((char *)out+p.dst,src+p.src,p.n);
    }
    uint64_t end=now();
    if (memcmp(out,oracle,n*ROW)) die("row order or bytes");
    *pages=req->used;
    *io=read_end-before;
    return end-a;
}

static void experiment(unsigned block,int smoke) {
    unsigned records=smoke ? 32768 : RECORDS;
    Table files[2];
    create(files,records,block,0);
    create(files+1,records,block,1);
    size_t bytes=files[1].bytes;
    int *lookup=malloc(bytes/block*sizeof(int));
    if (!lookup) die("lookup");
    memset(lookup,0xff,bytes/block*sizeof(int));
    void *scratch=NULL;
    allocate(&scratch,MAX_OPS*block);
    memset(scratch,0,MAX_OPS*block);
    for (int mapped=0;mapped<2;mapped++) {
        if (mapped) {
            for(int i=0;i<2;i++) {
                direct(files[i].fd,0);
                files[i].map=mmap(NULL,files[i].bytes,PROT_READ,MAP_PRIVATE,files[i].fd,0);
                if (files[i].map==MAP_FAILED) die("map");
            }
        }
        for (unsigned n=HEADS;n<=LIMIT;n*=32) {
            unsigned iterations=smoke ? 2 : (n==HEADS ? 96 : 12);
            for (unsigned trial=0;trial<iterations;trial++) {
                unsigned ids[LIMIT];
                uint32_t oracle[LIMIT*ROW/4];
                uint32_t state=0x5a1c7395u+trial*49157u+n;
                for(unsigned i=0;i<n;i++) {
                    state=next(state);
                    ids[i]=state%records;
                    for (unsigned j=0;j<ROW/4;j++) oracle[i*ROW/4+j]=word(ids[i],j);
                }
                for(unsigned pos=0;pos<2;pos++) {
                    unsigned index=pos^(trial%4==1 || trial%4==2);
                    Table *t=files+index;
                    Request request;
                    unsigned pages;
                    uint64_t io,elapsed;
                    elapsed=gather(t,n,ids,oracle,lookup,scratch,&request,&pages,&io);
                    printf("{\"block\":%u,\"layout\":\"%s\",\"mapped\":%s,\"trial\":%u,"
                           "\"rows\":%u,\"file_bytes\":%zu,\"requested_blocks\":%u,"
                           "\"first_ns\":%" PRIu64 ",\"pread_ns\":%" PRIu64,
                           block,index?"packed":"split",mapped?"true":"false",trial,
                           n,t->bytes,pages,elapsed,mapped?0:io);
                    if (mapped) {
                        printf(",\"warm_ns\":[");
                        for (unsigned r=0;r<REPEATS;r++) {
                            elapsed=gather(t,n,ids,oracle,lookup,scratch,&request,&pages,&io);
                            printf("%s%" PRIu64,r?",":"",elapsed);
                        }
                        printf("]");
                    }
                    puts("}");
                }
            }
        }
    }
    for (unsigned i=0;i<2;i++)
        if (munmap(files[i].map,files[i].bytes) || close(files[i].fd)) die("cleanup");
    free(scratch); free(lookup);
}
int main(int argc,char **argv) {
    int smoke=argc==2 && !strcmp(argv[1],"--smoke");
    if (!smoke && (argc!=2 || strcmp(argv[1],"--run"))) die("choose --run or --smoke");
    const char *folder=getenv("TMPDIR");
    if (!folder || *folder!='/' || chdir(folder) || geteuid()==0) die("private scratch required");
    umask(0077);
    printf("{\"type\":\"setup\",\"version\":1,\"rows\":%d,\"page\":%ld,\"direct\":\"%s\"}\n",
           smoke?32768:RECORDS,sysconf(_SC_PAGESIZE),
#ifdef __APPLE__
           "F_NOCACHE"
#else
           "O_DIRECT"
#endif
    );
    experiment(4096,smoke);
    experiment(16384,smoke);
    printf("{\"type\":\"complete\",\"verified\":true}\n");
    return fflush(stdout) || ferror(stdout);
}
