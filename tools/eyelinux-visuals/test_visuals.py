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
            options = {} if film=="nocturne" else {"film":film}
            report = build.build(stage, scale=1, **options)
            self.assertEqual(report["film"],film)
            frames = list((stage / build.THEME).glob("frame-*.png"))
            self.assertEqual(report["frames"], count)
            self.assertEqual(len(frames), count)
            self.assertIn(title, (stage/"preview.html").read_text())
            self.assertIn(f"Description={title}", (stage/build.THEME/"eyelinux.plymouth").read_text())
            self.assertEqual((stage/build.THEME/"hold.png").read_bytes(),
                             (stage/build.THEME/f"frame-{count-1}.png").read_bytes())
            screenplay = (stage / build.THEME / "eyelinux.script").read_text()
            self.assertIn(f"last = {len(frames)-1};", screenplay)
            self.assertIn("Plymouth.SetDisplayPasswordFunction", screenplay)
            self.assertIn("Plymouth.SetBootProgressFunction", screenplay)
            name = title.lower().replace(" ", "-") + ".png"
            animated = list(chunks((stage / name).read_bytes()))
            self.assertEqual(sum(kind==b"fcTL" for kind,_ in animated), len(frames))
            ids = [struct.unpack_from(">I",value)[0] for k,value in animated if k in (b"fdAT",b"fcTL")]
            self.assertEqual(ids,list(range(2*len(frames)-1)))
            movie = [d if k==b"IDAT" else d[4:] for k,d in animated if k in (b"IDAT",b"fdAT")]
            for i, line in enumerate((stage/"frames.sha256").read_text().splitlines()):
                digest, name = line.split("  ")
                data = (stage/name).read_bytes()
                self.assertEqual(digest, hashlib.sha256(data).hexdigest())
                self.assertEqual(movie[i],dict(chunks(data))[b"IDAT"])
                self.assertEqual(len(zlib.decompress(movie[i])), (3*480+1)*270)
            for i in review:
                cells = stage/f"sheet-{i//60*60}.png"
                sheet = zlib.decompress(dict(chunks(cells.read_bytes()))[b"IDAT"])
                rows = unpaeth(zlib.decompress(movie[i]),480,270)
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
            self.assertIn(f"frame-{count-1}.png", (stage/"preview.html").read_text())
            self.assertIn("/hold.png", (build.HERE/"Handoff.qml").read_text())
            self.assertEqual(movie[-1],movie[-2])
            hold = max(i for i,d in enumerate(movie) if d!=movie[-1])+1
            self.assertIn(f"hold = {hold};", screenplay)
            self.assertEqual(hold, {"nocturne":120, "stargazer":150, "parallax":120, "waddle":212}[film])
            if film=="nocturne":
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
