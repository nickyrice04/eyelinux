"""No real app, installer, desktop, Wine prefix or emulator is ever launched."""
import contextlib
import io
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import eyeimport as ei


def pe(machine=0x8664, flags=2, subsystem=2):
    out = bytearray(512)
    out[:2] = b"MZ"
    struct.pack_into("<I", out, 60, 128)
    struct.pack_into("<4sHHIIIHHH", out, 128, b"PE\0\0", machine, 1, 0, 0, 0, 240, flags,
                     0x10b if machine == 0x14c else 0x20b)
    struct.pack_into("<H", out, 128+24+68, subsystem)
    return out


class ImportTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.tmp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.dict(os.environ, XDG_DATA_HOME=str(self.tmp/"Data & $Test")))
        stack.enter_context(patch.object(ei, "SYSTEM", self.tmp))
        self.invoked = stack.enter_context(patch.object(ei.subprocess, "run"))
        self.exe = self.tmp/"setup.exe"
        self.exe.write_bytes(pe())
        self.root, self.desktop = ei.paths("app")

    def mock_linux(self):
        for p in (patch.object(ei, "target"), patch.object(ei, "available", return_value=["userpages", "muvm"])):
            p.start()
            self.addCleanup(p.stop)

    def test_macos_block(self):
        with patch.object(ei.sys, "platform", "darwin"):
            with self.assertRaises(ValueError):
                ei.register(self.exe, "Example", "app", "userpages")
        self.assertFalse(self.root.exists())
        self.invoked.assert_not_called()

    def test_format(self):
        self.assertEqual(ei.inspect_file(self.exe), "x86_64")
        self.exe.write_bytes(pe(0x14c))
        self.assertEqual(ei.inspect_file(self.exe), "x86")
        for data in (pe(0xaa64), pe(flags=0x2002), pe(subsystem=1), pe()[:200], pe()[:7], bytes(256)):
            self.exe.write_bytes(data)
            with self.assertRaises(ValueError):
                ei.inspect_file(self.exe)
        link = self.tmp/"bad.exe"
        link.symlink_to(self.exe)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            ei.inspect_file(link)

    def test_header_only_dmg(self):
        self.mock_linux()
        dmg = self.tmp/"Firefox-1.0.dmg"
        dmg.write_bytes(bytes(512))
        with self.assertRaises(ValueError):
            ei.inspect_file(dmg)
        dmg.write_bytes(b"koly"+bytes(508))
        self.assertEqual(ei.describe(dmg), ("dmg", None))
        with self.assertRaises(ValueError):
            ei.register(dmg, "Firefox", "app", "native", native="firefox")
        (self.tmp/"firefox.desktop").touch()
        with patch.object(ei.shutil, "which", return_value="/usr/bin/gio"):
            ei.register(dmg, "Firefox", "app", "native", native="firefox")
            argv, _ = ei.command(ei.load_app("app")[0], self.root)
            self.assertEqual(argv, ["gio", "launch", str(self.tmp/"firefox.desktop")])
        self.assertFalse((self.root/"program.exe").exists())
        self.invoked.assert_not_called()

    def test_setup_lifecycle(self):
        self.mock_linux()
        ei.register(self.exe, "Example", "app", "userpages", setup=True)
        self.invoked.assert_not_called()
        self.assertTrue(self.desktop.is_file())
        self.assertNotIn("setup.exe", self.desktop.read_text())
        ei.run("app", False)
        argv = self.invoked.call_args.args[0]
        env = self.invoked.call_args.kwargs["env"]
        self.assertEqual(argv, ["userpages", "4k", "FEXInterpreter", "/usr/bin/wine", str(self.root/"program.exe")])
        self.assertEqual(env["WINEPREFIX"], str(self.root/"prefix"))
        self.assertNotIn("shell", self.invoked.call_args.kwargs)
        with self.assertRaises(ValueError):
            ei.run("app", False)
        with self.assertRaises(ValueError):
            ei.finish("app", None)
        drive = self.root/"prefix/drive_c"
        program = drive/"Program Files"/"App & test"/"Example.exe"
        program.parent.mkdir(parents=True)
        program.write_bytes(pe())
        (drive/"windows").mkdir()
        (drive/"windows"/"unused.exe").write_bytes(pe())
        (drive/"link").symlink_to(self.tmp, target_is_directory=True)
        ei.finish("app", None)
        self.assertIn("Example.exe", self.out.getvalue())
        self.assertNotIn("unused.exe", self.out.getvalue())
        for wrong in ("link/setup.exe", "../../program.exe", str(self.exe)):
            with self.assertRaises(ValueError):
                ei.finish("app", wrong)
        ei.finish("app", str(program.relative_to(drive)))
        ei.run("app", False)
        self.assertEqual(self.invoked.call_args.args[0][-1], str(program))
        program.write_bytes(pe()+b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            ei.run("app", False)
        ei.detach("app")
        self.assertFalse(self.desktop.exists())
        self.assertTrue(program.exists())

    def test_muvm(self):
        self.mock_linux()
        ei.register(self.exe, "Owner's App", "app", "muvm")
        argv, _ = ei.command(ei.load_app("app")[0], self.root)
        self.assertEqual(argv[:2], ["muvm", "--emu=fex"])
        self.assertIn("-e=WINEPREFIX", argv)
        self.invoked.assert_not_called()

    def test_custom_icon(self):
        self.mock_linux()
        icon = self.tmp/"icon.png"
        header = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"
        icon.write_bytes(header + struct.pack(">II", 4096, 100))
        with self.assertRaises(ValueError):
            ei.register(self.exe, "Example", "app", "muvm", icon=icon)
        icon.write_bytes(header + struct.pack(">II", 64, 64))
        ei.register(self.exe, "Example", "app", "muvm", icon=icon)
        self.assertEqual(icon.read_bytes(), (self.root/"icon.png").read_bytes())
        self.assertIn("icon.png", self.desktop.read_text())
        self.invoked.assert_not_called()

    def test_auto_route(self):
        with (patch.object(ei.sys, "platform", "linux"),
              patch.object(ei.platform, "machine", return_value="aarch64"),
              patch.object(ei.shutil, "which", side_effect=lambda x: x),
              patch.object(ei.os, "sysconf", return_value=16384),
              patch.object(Path, "read_text", return_value="quiet user4k=off") as config):
            self.assertEqual(ei.available(), ["muvm"])
            config.return_value = "quiet user4k=on"
            self.assertEqual(ei.available(), ["userpages", "muvm"])
            with patch.object(ei.os, "sysconf", return_value=4096):
                self.assertEqual(ei.available(), ["fex", "muvm"])
        self.invoked.assert_not_called()

    def test_appimage(self):
        self.mock_linux()
        path = self.tmp/"App.AppImage"
        header = bytearray(64)
        header[:6] = b"\x7fELF\x02\x01"
        header[8:11] = b"AI\x02"
        header[18:20] = b"\xb7\x00"
        path.write_bytes(header)
        ei.register(path, "Linux app", "app", "appimage")
        argv, env = ei.command(ei.load_app("app")[0], self.root)
        self.assertEqual((argv, env), ([str(self.root/"program.AppImage")], {}))
        self.assertTrue(os.access(argv[0], os.X_OK))
        header[18:20] = b"\x3e\x00"
        path.write_bytes(header)
        with self.assertRaises(ValueError):
            ei.inspect_file(path)
        self.invoked.assert_not_called()

    def test_integrity(self):
        self.mock_linux()
        for key in ("../wrong", ".", " -bad", "%U", ""):
            with self.assertRaises(ValueError):
                ei.paths(key)
        for name in ("ok\nExec=bad", "ok\rExec=bad", "hidden\u202e", " name"):
            with self.assertRaises(ValueError):
                ei.register(self.exe, name, "app", "userpages")
        with self.assertRaises(ValueError):
            ei.quoted("/path %f")
        ei.register(self.exe, "100% $Test", "app", "userpages")
        self.desktop.write_text("someone else's launcher")
        with self.assertRaises(ValueError):
            ei.register(self.exe, "test", "app", "userpages")
        with self.assertRaises(ValueError):
            ei.detach("app")
        self.assertEqual(self.desktop.read_text(), "someone else's launcher")
        self.invoked.assert_not_called()

    def test_copy_failure(self):
        self.mock_linux()
        with patch.object(ei.shutil, "copyfile", side_effect=OSError):
            with self.assertRaises(OSError):
                ei.register(self.exe, "test", "app", "userpages")
        self.assertFalse(self.desktop.exists())
        self.assertFalse(self.root.exists())
        self.invoked.assert_not_called()

    def test_open_cancel(self):
        self.mock_linux()
        with patch.object(ei.sys, "argv", ["tool", "open", str(self.exe)]):
            with patch("builtins.input", side_effect=["setup", "abort"]):
                with self.assertRaisesRegex(ValueError, "Cancelled"):
                    ei.main()
        self.assertFalse(self.root.exists())
        self.invoked.assert_not_called()
