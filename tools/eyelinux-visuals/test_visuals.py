"""Offline checks. Run under python3 -I -B."""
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


class Boot(unittest.TestCase):
    def test_film(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            stage = Path(tmp)
            report = build.build(stage, scale=1)
            frames = list((stage / build.THEME).glob("frame-*.png"))
            self.assertEqual(report["frames"], len(frames))
            screenplay = (stage / build.THEME / "eyelinux.script").read_text()
            self.assertIn(f"last = {len(frames)-1};", screenplay)
            self.assertIn("Plymouth.SetDisplayPasswordFunction", screenplay)
            animated = list(chunks((stage / "the-late-dot.png").read_bytes()))
            self.assertEqual(sum(kind==b"fcTL" for kind,_ in animated), len(frames))
            ids = [struct.unpack_from(">I",value)[0] for k,value in animated if k in (b"fdAT",b"fcTL")]
            self.assertEqual(ids,list(range(2*len(frames)-1)))
            movie = [d if k==b"IDAT" else d[4:] for k,d in animated if k in (b"IDAT",b"fdAT")]
            for i, line in enumerate((stage/"frames.sha256").read_text().splitlines()):
                digest, name = line.split("  ")
                data = (stage/name).read_bytes()
                self.assertEqual(digest, hashlib.sha256(data).hexdigest())
                self.assertEqual(movie[i],dict(chunks(data))[b"IDAT"])
                self.assertEqual(len(zlib.decompress(movie[i])), (3*480+1)*232)
            self.assertEqual(movie[-1],movie[-2])
            self.assertNotEqual(movie[107],movie[-1])  # A wink before the hold.
            with self.assertRaises(ValueError):
                build.build(stage)

    def test_guard(self):
        with self.assertRaises(ValueError):
            build.check(1,3,3,bytes(27))
        with self.assertRaises(ValueError):
            build.check(1,3,3,b"\1"+bytes(26))
        with self.assertRaises(ValueError):
            build.check(0,3,3,b"\0")


if __name__ == "__main__":
    unittest.main()
