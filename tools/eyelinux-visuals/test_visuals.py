"""Offline checks. Run under python3 -I -B."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
import zlib


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load("build")
living = load("living")
ready = load("ready")


def chunks(data):
    if not data.startswith(build.PNG):
        raise ValueError("no PNG signature")
    pos = 8
    while pos < len(data):
        length, kind = struct.unpack_from(">I4s",data,pos)
        payload = data[pos+8:pos+8+length]
        encoded = build.chunk(kind,payload)
        if encoded != data[pos:pos+12+length]:
            raise ValueError("bad PNG checksum")
        yield kind, payload
        pos += 12 + length


def unpaeth(data, width, height):
    # Independent decoder to compare selected frames with the raw contact sheet.
    stride = 3 * width
    rows = []
    up = bytearray(stride)
    for y in range(height):
        offset = y*(stride+1)
        if data[offset] != 4:
            raise ValueError("expected PNG Paeth")
        row = bytearray(data[offset+1:offset+1+stride])
        for x, value in enumerate(row):
            a, b, c = row[x-3] if x>=3 else 0, up[x], up[x-3] if x>=3 else 0
            guess = a+b-c
            pred = min((a,b,c), key=lambda v: abs(guess-v))
            row[x] = (value+pred)%256
        up = row
        rows.append(row)
    return rows


def outline_closed(rows):
    """A closed outline traps a four-way flood from the dark center."""
    width, height = len(rows[0])//3, len(rows)
    mono = bytearray(b"".join(rows)[::3])
    queue = [(height//2)*width + width//2]
    if mono[queue[0]] >= 64:
        return False
    mono[queue[0]] = 255
    for i in queue:
        if i < width or i >= width*(height-1) or i % width in (0,width-1):
            return False
        for j in (i-width, i-1, i+1, i+width):
            if mono[j] < 64:
                mono[j] = 255
                queue.append(j)
    return True


class Boot(unittest.TestCase):
    def test_readiness(self):
        def display(*names):
            return {"levels":{"0":[{"namespace":n,"w":700,"h":25} for n in names]}}
        bar, bg = "omarchy-bar","omarchy-background"
        self.assertFalse(ready.visible({"left":display(bar),"right":display(bg)},"left"))
        self.assertFalse(ready.visible({"left":display(bar,"eyelinux-handoff")},"left"))
        self.assertFalse(ready.visible({},"left"))
        layers = {"left":display(bar,bg)}
        self.assertTrue(ready.visible(layers,"left"))
        layers["left"]["levels"]["0"][1]["w"] = 0
        self.assertFalse(ready.visible(layers,"left"))

    def test_focus(self):
        self.check_film("focus","Focus",201,(0,26,65,95,115,129,141,156,165,171,176,200))

    def test_glint(self):
        for scale in (1, 2, 3, 4):
            size = 16 * scale
            image = dict(chunks(build.glint(scale)))
            self.assertEqual(struct.unpack(">IIBB",image[b"IHDR"][:10]),(size,size,8,6))
            data = zlib.decompress(image[b"IDAT"])
            stride = size*4+1
            self.assertEqual(len(data),size*stride)
            rows = [data[i+4:i+stride:4] for i in range(0,len(data),stride)]
            self.assertTrue(all(a==a[::-1] and a[0]==0 for a in rows))
            self.assertFalse(any(rows[0]))
            self.assertEqual(rows,rows[::-1])
            self.assertEqual(rows[size//2][size//2],255)

    def test_iris(self):
        self.check_film("iris","Iris",181,(0,26,65,95,132,139,148,157,165,180))

    def test_firstlight(self):
        self.check_film("firstlight","First Light",201,(0,26,65,95,125,131,139,146,151,200))

    def test_nocturne(self):
        self.check_film("nocturne","Nocturne",126,(0,16,41,72,104,125))

    def test_stargazer(self):
        self.check_film("stargazer","Stargazer",156,(0,22,54,74,121,155))

    def test_parallax(self):
        self.check_film("parallax","Parallax",126,(0,22,60,78,94,125))

    def test_waddle(self):
        self.check_film("waddle","One Small Step",216,(0,72,98,148,202,215))

    def check_film(self, film, title, count, review):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            stage = Path(tmp)
            iris = film=="iris"
            focus = film=="focus"
            zoom = iris or focus
            traced = zoom or film=="firstlight"
            total = count+40 if zoom else count
            options = {} if focus else {"film":film}
            report = build.build(stage, scale=1, **options)
            self.assertEqual(report["film"],film)
            frames = list((stage / build.THEME).glob("frame-*.png"))
            self.assertEqual(report["frames"], count)
            self.assertEqual(len(frames), count)
            self.assertIn(title, (stage/"preview.html").read_text())
            rehearsal = stage/"rehearse.html"
            self.assertEqual(rehearsal.is_file(), traced)
            if rehearsal.is_file():
                player = rehearsal.read_text()
                self.assertIn(f"const lap=65, end={count-6},", player)
                self.assertIn("lapPercent=40;", player)
                self.assertIn('<canvas width="480" height="270"', player)
                self.assertNotRegex(player, r"@[A-Z_]+@")
            self.assertIn(f"Description={title}", (stage/build.THEME/"eyelinux.plymouth").read_text())
            self.assertEqual((stage/build.THEME/"hold.png").read_bytes(),
                             (stage/build.THEME/f"frame-{count-1}.png").read_bytes())
            screenplay = (stage / build.THEME / "eyelinux.script").read_text()
            self.assertIn(f"focus = {int(focus)};", screenplay.splitlines())
            self.assertEqual((stage/build.THEME/"glint.png").is_file(),focus)
            if focus:
                self.assertEqual((stage/build.THEME/"glint.png").read_bytes(),build.glint(1))
            self.assertIn(f"last = {len(frames)-1};", screenplay)
            self.assertIn(f"lap = {65 if traced else 0};", screenplay.splitlines())
            self.assertIn("fraction / 0.40", screenplay)
            self.assertNotRegex(screenplay, r"@[A-Z]+@")
            self.assertIn("Plymouth.SetDisplayPasswordFunction", screenplay)
            self.assertIn("Plymouth.SetBootProgressFunction", screenplay)
            name = title.lower().replace(" ", "-") + ".png"
            animated = list(chunks((stage / name).read_bytes()))
            self.assertEqual(sum(kind==b"fcTL" for kind,_ in animated), total)
            ids = [struct.unpack_from(">I",value)[0] for k,value in animated if k in (b"fdAT",b"fcTL")]
            self.assertEqual(ids,list(range(2*total-1)))
            movie = [d if k==b"IDAT" else d[4:] for k,d in animated if k in (b"IDAT",b"fdAT")]
            for i, line in enumerate((stage/"frames.sha256").read_text().splitlines()):
                digest, name = line.split("  ")
                data = (stage/name).read_bytes()
                self.assertEqual(digest, hashlib.sha256(data).hexdigest())
                self.assertEqual(movie[i],dict(chunks(data))[b"IDAT"])
                self.assertEqual(len(zlib.decompress(movie[i])), (3*480+1)*270)
            self.assertEqual((stage/build.SESSION).is_dir(),zoom)
            if zoom:
                sprites = stage/build.SESSION
                self.assertEqual(len(list(sprites.glob("zoom-*.png"))),41)
                # PNG Sub encodes each alpha as a difference from its left neighbor.
                for n in (0,26,32,40):
                    parts = dict(chunks((sprites/f"zoom-{n}.png").read_bytes()))
                    self.assertEqual(parts[b"IHDR"][9],6)
                    raw = zlib.decompress(parts[b"IDAT"])
                    self.assertEqual(len(raw),270*1921)
                    row = raw[135*1921:136*1921]
                    self.assertEqual(row[0],1)
                    self.assertEqual(sum(row[4:965:4])%256,255 if focus or n<=26 else 0)
                    self.assertEqual(row[4],0 if iris and n==40 else 255)
                    if focus and n==40:
                        # Sub filter on an opaque black row. All RGB samples
                        # are zero and every alpha after the first repeats.
                        self.assertEqual(raw,(bytes([1,0,0,0,255])+bytes(479*4))*270)
                self.assertNotEqual(movie[count-1],movie[-1])
                self.assertEqual(len(movie),total)
                if focus:
                    self.assertEqual(movie[0],movie[-1])
                    self.assertNotEqual(movie[-2],movie[-1])
                    for n in (220,232,239):
                        rows = unpaeth(zlib.decompress(movie[n]),480,270)
                        self.assertFalse(any(rows[135][3*230:3*250]))
                        self.assertTrue(any(b"".join(rows)))
                movie = movie[:count]
            outline_pixels = 0
            for i in review:
                cells = stage/f"sheet-{i//60*60}.png"
                sheet = zlib.decompress(dict(chunks(cells.read_bytes()))[b"IDAT"])
                rows = unpaeth(zlib.decompress(movie[i]),480,270)
                if traced:
                    rgb = b"".join(rows)
                    if i in (26,65):
                        # The lap grows in white. Purple only arrives after closure.
                        self.assertTrue(rgb[0::3] == rgb[1::3] == rgb[2::3])
                        self.assertEqual(outline_closed(rows), i==65)
                        white = sum(value > 160 for value in rgb[::3])
                        self.assertGreater(white,outline_pixels)
                        outline_pixels = white
                    if i==95:
                        purple = sum(b > g+24 and r > g+8 for r,g,b in struct.iter_unpack("BBB",rgb))
                        self.assertGreater(purple,100)
                    if focus and i>=115:
                        # The iris stays luminous around a clear, black center.
                        self.assertFalse(any(rows[76][3*232:3*248]))
                        ring = b"".join(row[3*190:3*290] for row in rows[26:126])
                        self.assertGreater(sum(b>g+24 for r,g,b in struct.iter_unpack(
                            "BBB",ring)),1800)
                        # Plain lowercase e's. Check the empty space inside each
                        # upper bowl and the solid white crossbar below.
                        for cx in (129,200):
                            span = slice(3*(cx-6),3*(cx+6))
                            self.assertFalse(any(any(r[span]) for r in rows[205:211]))
                            self.assertEqual(min(rows[214][span]),255)
                        # Keep the orange runner small but legible. Check that the
                        # silhouette touches each letter between jumps.
                        at = {115:(129,196),129:(176,198),141:(200,196),
                              156:(229,184),165:(238,169),171:(246,198)}
                        if i in at:
                            x,y = at[i]
                            span = slice(3*(x-12),3*(x+12))
                            footprint = [sum(r>g+40 and g>b+20 for r,g,b in struct.iter_unpack("BBB",row[span]))
                                         for row in rows[y-22:y]]
                            self.assertTrue(20 <= sum(footprint) <= 50, (i,footprint))
                            if i != 165:  # Midair on the final leap.
                                self.assertGreater(footprint[-1],0)
                        if i in (115,129,141):
                            self.assertLess(max(rows[187][3*244:3*248]),10)
                        if i in (176,200):
                            # The landing flash and title hold both keep the orange dot.
                            self.assertEqual(tuple(rows[187][3*246:3*247]),(255,137,54))
                        if i==200:
                            self.assertFalse(any(rows[194][3*244:3*248]))
                            self.assertGreater(min(rows[201][3*246:3*247]),230)
                    if iris and i>=132:
                        # Galaxy stays above the wordmark. The two e counters
                        # are monochrome and close twice without moving the type.
                        self.assertGreater(sum(b>g+24 for r,g,b in struct.iter_unpack(
                            "BBB",b"".join(rows[30:150]))),1000)
                        title = b"".join(rows[171:])
                        self.assertEqual(title[::3],title[1::3])
                        self.assertEqual(title[::3],title[2::3])
                        for cx in (136,203):
                            aperture = [v for row in rows[194:200] for v in row[3*(cx-8):3*(cx+8):3]]
                            if i in (139,157):
                                self.assertFalse(any(v>145 for v in aperture))
                            else:
                                self.assertGreater(sum(v>145 for v in aperture),30)
                                if i==180:
                                    self.assertEqual(rows[197][3*(cx+1)],0)
                                    self.assertEqual(rows[194][3*(cx+3)],255)
                    if film=="firstlight" and i in (125,131,139,146,151):
                        # Three open eyes, two synchronized blinks and a full reopening.
                        for x in (192,225,258):
                            bright = sum(v>=192 for row in rows[103:141] for v in row[3*x:3*(x+30):3])
                            if i in (131,146):
                                self.assertLess(bright,150)
                            else:
                                self.assertGreater(bright,300)
                    if film=="firstlight" and i==count-1:
                        # The last three contact sheet cells must be black.
                        for y in range(405,540):
                            start = y*(1440*3+1) + 1 + 720*3
                            self.assertEqual(sheet[start:start+720*3], bytes(720*3))
                if film=="stargazer" and i==count-1:
                    # The star and stem of the i align, with a gap in between.
                    dot, gap, stem = (rows[y][3*243:3*244] for y in (183,188,194))
                    self.assertGreater(min(dot),220)
                    self.assertLess(max(gap),100)
                    self.assertGreater(min(stem),220)
                for j,row in enumerate(rows[::2]):
                    start = ((i%60//6)*135+j)*(1440*3+1) + 1 + (i%6)*240*3
                    line = b"".join(row[k:k+3] for k in range(0,len(row),6))
                    self.assertEqual(line,sheet[start:start+len(line)])
            self.assertIn(f"frame-{total-1}.png", (stage/"preview.html").read_text())
            self.assertIn("/hold.png", (build.HERE/"Handoff.qml").read_text())
            self.assertEqual(movie[-1],movie[-2])
            hold = max(i for i,d in enumerate(movie) if d!=movie[-1])+1
            self.assertIn(f"hold = {hold};", screenplay)
            self.assertEqual(hold, {"focus":195, "iris":175, "firstlight":195, "nocturne":120, "stargazer":150,
                                    "parallax":120, "waddle":212}[film])
            if traced or film=="nocturne":
                self.assertEqual(report["unique"], hold+1)
            self.assertNotEqual(movie[review[-2]],movie[-1])
            with self.assertRaises(ValueError):
                build.build(stage)

    def test_guard(self):
        with self.assertRaises(ValueError):
            build.check(1,3,3,bytes(27))
        with self.assertRaises(ValueError):
            build.check(1,3,3,b"\1"+bytes(26))
        with self.assertRaises(ValueError):
            build.check(0,3,3,b"\0")


class Wallpaper(unittest.TestCase):
    def test_model_args(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            name = Path(tmp)/"fake"
            text = "a lake; harmless $(literal)"
            with self.assertRaises(ValueError):
                living.model_command(text,name,name,name,1,name)
            name.touch()
            args = living.model_command(text,name,name,name,1,name)
            self.assertEqual(args[0],"sd-cli")
            self.assertIn(text,args[args.index("-p")+1])
            self.assertEqual(args[args.index("--video-frames")+1],"49")
            with self.assertRaises(ValueError):
                living.model_command("",name,name,name,1,name)

    def test_seam(self):
        self.assertEqual(living.palindrome([0,1,2]),[0,1,2,1,0])
        with self.assertRaises(ValueError):
            living.palindrome([0,1])
        with self.assertRaises(ValueError):
            living.render([1,2,3,4],None)
        with self.assertRaises(ValueError):
            living.render([1,1,1,1],None)

    def test_decode(self):
        first = bytes(living.RGB)
        other = b"X" + first[1:]
        self.assertEqual(living.verify(first+other+first,3),first)
        for video in (first*3,first*2,first*2+other):
            with self.assertRaises(ValueError):
                living.verify(video,3)

    def test_observatory(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            out = Path(tmp)/"moon"
            args = argparse.Namespace(output=out,source="observatory",seed=17,preview_only=True)
            result = living.generate(args)
            with self.assertRaises(ValueError):
                living.generate(args)
            self.assertEqual(result["frames"],73)
            still = (out/"backgrounds/0-eyelinux.png").read_bytes()
            data = dict(chunks(still))[b"IDAT"]
            movie = list(chunks((out/"motion.png").read_bytes()))
            frames = [d if k==b"IDAT" else d[4:] for k,d in movie if k in (b"IDAT",b"fdAT")]
            self.assertEqual(len(frames),73)
            self.assertEqual(data,frames[0])
            self.assertEqual(data,frames[-1])
            self.assertNotEqual(data,frames[31])
            self.assertEqual(len((out/"colors.toml").read_text().splitlines()),22)


if __name__ == "__main__":
    unittest.main()
