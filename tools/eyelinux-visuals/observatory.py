"""An original, offline calibration scene for the wallpaper loop. No model."""
from math import pi, sin, sqrt
from random import Random


def blend(a, b, k):
    k = min(max(k, 0), 1)
    return bytes(round(x + (y - x)*k) for x, y in zip(a, b))


def night(seed=17, frames=73):
    """Draw ink silhouettes in layers. Only the glints, stars and beacon move."""
    rng = Random(seed)
    w, h = 960, 600
    canvas = bytearray(w*h*3)
    ink, pine, water = bytes.fromhex("0b1328"), bytes.fromhex("14243d"), bytes.fromhex("21415c")
    plum, apricot, lamp = bytes.fromhex("955887"), bytes.fromhex("ff9367"), bytes.fromhex("ffe0a6")

    def line(x, y, n, color):
        x, y, right = max(0, int(x)), int(y), min(w, int(x+n))
        if 0 <= y < h and right > x:
            i = 3*(y*w+x)
            canvas[i:i+3*(right-x)] = color*(right-x)

    def box(x, y, width, height, color):
        for row in range(y,y+height):
            line(x,row,width,color)

    def circle(x, y, r, color):
        for dy in range(-r,r+1):
            d = round(sqrt(r*r-dy*dy))
            line(x-d,y+dy,2*d+1,color)

    def tree(x,y,size,color):
        trunk = max(size//32,1)
        box(x-trunk,y-size//2,2*trunk+1,size//2,color)
        for i in range(1,6):
            start = int(y-size+size*.127*(i-1))
            length = int(size*(.15+i*.038))+1
            for j in range(length):
                radius = max(0, int(j*(.42+rng.uniform(-.1,.1))))
                line(x-radius,start+j,radius*2+1,color)

    def star(x,y,k):
        color = blend((59,76,119), lamp, k)
        line(x-1,y,3,color)
        line(x,y-1,1,color)
        line(x,y+1,1,color)

    def ridge(points, color, haze, scale):
        for (x0,y0),(x1,y1) in zip(points,points[1:]):
            for x in range(x0,x1):
                jitter = scale*(sin(x*.12)+.72*sin(x*.23)+.42*sin(x*.51)+.22*sin(x*2))
                start = round(y0+(y1-y0)*(x-x0)/(x1-x0)+jitter)
                for y in range(start,374):
                    line(x,y,1,blend(color,haze,(y-start)/(374-start)))
                if scale < 3 and rng.random()<.6:
                    tree(x,start+3,rng.randint(6,19),color)

    for y in range(375):
        v = y/374
        base = (blend((11,19,49),(52,70,127),v/.45) if v<.45 else
                blend((52,70,127),plum,(v-.45)/.3) if v<.75 else blend(plum,apricot,(v-.75)/.25))
        line(0,y,w,base)
    for r in range(242,0,-1):
        k = (1-r/242)**2
        for dy in range(-r,r+1):
            if 0 <= 258+dy < 374:
                x = int(sqrt(r*r-dy*dy))
                pos = (w*(258+dy))*3
                line(347-x,258+dy,2*x,blend(canvas[pos:pos+3],apricot,.66*k))

    for _ in range(380):
        x,y = rng.randrange(w),rng.randrange(242)
        line(x,y,1,blend((67,80,125),lamp,rng.random()*(1-y/300)))
    stars = [(rng.randint(20,w-20),rng.randint(10,158),rng.random()*2*pi) for _ in range(29)]
    for r in (103,87,79):
        for y in range(-r,r+1):
            dx = round(sqrt(r*r-y*y))
            for x in (347-dx,347+dx):
                p = (w*(y+258)+x)*3
                line(x,y+258,1,blend(canvas[p:p+3],lamp,.18))
    circle(347,258,68,lamp)
    for i in range(28):
        x,y = rng.randrange(85,w-85),rng.randrange(150,320)
        n = rng.randrange(20,123)
        pos = 3*(y*w+x)
        c = blend(canvas[pos:pos+3],apricot,.23)
        line(x,y,n,c)
        line(x-21,y+3,int(n*.6),c)
    ridge([(0,244),(91,212),(211,305),(261,279),(324,310),(411,262),(447,277),
           (539,201),(628,291),(737,269),(850,312),(960,241)],(95,77,133),(216,123,119),4)
    ridge([(0,228),(109,281),(174,279),(277,339),(351,335),(464,317),(523,282),
           (611,307),(661,287),(739,280),(895,228),(960,179)],(52,57,102),(135,91,124),3)
    ridge([(0,272),(88,289),(174,332),(282,355),(376,361),(566,336),(640,311),
           (793,298),(960,236)],(37,46,83),(77,72,112),1.8)
    for y in range(374,h):
        line(0,y,w,blend((132,102,142),water,(y-374)/145))
    for _ in range(1280):
        x,y = rng.randrange(w),rng.randrange(374,h)
        pos = 3*(y*w+x)
        line(x,y,rng.randrange(2,45),blend(canvas[pos:pos+3],lamp,rng.random()*.13))
    for x in range(530,w):
        y = int(376-64*sin((x-530)/430*pi/2)+4*sin(x*.037)+1.4*sin(x*.19))
        edge = round(376 + 14*(x-530)/430 + 1.6*sin(.055*x) + .6*sin(.84*x))
        box(x,y,1,edge-y,pine)
        if (x<630 or x>780) and rng.random()<.37:
            tree(x,y+4,rng.randint(10,39) * min(x-530,40)//40,pine)
    # Observatory, offset slit, circular rail, instrument and lamps.
    circle(712,285,41,ink)
    circle(709,284,38,bytes((31,41,66)))
    circle(704,279,33,bytes((44,54,77)))
    for j in range(42):
        line(674+j,240+j,9,ink)
        if j<26:
            line(671+j,240+j,2,apricot)
    box(664,284,96,50,ink)
    box(660,282,104,5,ink)
    box(667,288,91,2,bytes((74,65,91)))
    box(650,297,124,3,ink)
    box(650,291,124,1,ink)
    for x in range(650,775,8):
        box(x,290,1,8,ink)
    for x in range(672,751,13):
        box(x,305,8,11,apricot)
        box(x,305,6,8,lamp)
        box(x,309,8,1,ink)
    box(739,229,2,46,ink)
    box(748,235,1,39,ink)
    box(733,239,14,2,ink)
    for x in range(612,821):
        y = round(341+4*sin(.21*x)+10*sin(x*.027))
        line(x,y,1,ink)
        box(x,y,1,max(0,375-y),pine)
    for _ in range(280):
        x = rng.randrange(w)
        y = int(527+110*sin(pi*x/w)-32*sin(x*.013))
        color = pine if x<450 else ink
        tree(x,y,rng.randrange(26,94)+int(90*abs(x-465)/465),color)
    for x,y,s in ((31,600,327),(101,622,222),(155,614,157),(893,614,204),(934,630,356)):
        tree(x,y,s,ink)
    for x in range(w):
        y = round(498+122*sin(pi*x/w)+12*sin(x*.039))
        box(x,y,1,max(0,h-y),ink)
    for x in range(562,940):
        y = int(381+14*(x-530)/430+sin(x*.11))
        line(x,y,1,blend(water,plum,.52))
    base = bytes(canvas)
    glints = [(347+rng.gauss(0,20+(y-378)*.15),y,rng.randrange(3,24),rng.uniform(0,2*pi))
              for y in range(378,545,2)]
    for i in range(frames):
        canvas[:] = base
        t = 2*pi*(i%(frames-1))/(frames-1)
        for x,y,phase in stars:
            star(x,y,.52+.27*sin(t+phase))
        for x,y,n,phase in glints:
            p = 3*(int(x)+w*y)
            k = (.38+.2*sin(2*t+phase))*(1-(y-378)/195)
            line(x+3*sin(t+phase),y,n,blend(base[p:p+3],lamp,k))
        for y in range(393,449,3):
            x = 711+20*sin(4*y)+4*sin(t+y)
            line(x-8,y,5+11*(.5+.5*sin(7*y+t)),blend((93,86,135),apricot,.21+.17*sin(t+y)))
        circle(740,229,2,blend((133,62,81),apricot,.5+.5*sin(t)))
        yield bytes(canvas)
