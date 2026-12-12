# SPDX-License-Identifier: MIT
"""Exercise the one-start trial with invented images and a temporary directory only."""
import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import focus
import stage


class Trial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.esp = Path(tmp.name)
        self.base = self.esp / 'aurora/v10'
        self.base.mkdir(parents=True)
        self.default = self.base.parent / 'stage2.bin'
        self.quiet = self.base.parent / 'stage2-v10-j716s-quiet.bin'
        self.rescue = self.base.parent / 'stage2.bin.v9'
        self.marker = self.esp / stage.MARK
        self.lines = (b'boot=00000000-0000-0000-0000-000000000001;aurora/v10/Image.gz;'
                      b'aurora/v10/t6050-j716c-j716s.dtb;aurora/v10/initramfs.cpio.gz\n'
                      b'chosen.bootargs=' + focus.ARGS +
                      b'root=PARTUUID=00000000-0000-0000-0000-000000000002 '
                      b'rootflags=subvol=@,noatime,compress=zstd\n')
        self.default.write_bytes(b'V' + self.lines)
        self.quiet.write_bytes(b'Q' + self.lines)
        self.rescue.write_bytes(b'R' + self.lines.replace(b'v10/', b'v9/').replace(
            b'j716c-j716s', b'j716c'))
        (self.base / 't6050-j716c-j716s.dtb').write_bytes(b'tree')
        (self.base / 'Image.gz').write_bytes(gzip.compress(b'kernel'))
        self.startup = b'#!/usr/bin/bash\n# Find the btrfs root\n' + focus.SWITCH
        self.init = focus.entry('init', self.startup, 1, 0o100755)
        archive = self.init + focus.entry('TRAILER!!!', b'', 0, 0)
        (self.base / 'initramfs.cpio.gz').write_bytes(gzip.compress(archive))
        pins = patch.multiple(focus, HEAD=1, VERBOSE=focus.digest(b'V'), QUIET=focus.digest(b'Q'),
                              V9=focus.digest(b'R'), TREE=focus.digest(b'tree'),
                              KERNEL=focus.digest(b'kernel'), INITRD=focus.digest(archive))
        pins.start()
        self.addCleanup(pins.stop)
        usage = patch.object(stage.shutil, 'disk_usage', return_value=Mock(free=stage.MIN_FREE*2))
        self.usage = usage.start().return_value
        self.addCleanup(usage.stop)
        self.files = stage.files_for(self.esp, {'theme/hold.png': b'frame'})
        self.writes = []

    def publish(self, path, data):
        self.writes.append(path.relative_to(self.esp).as_posix())
        with path.open('xb') as out:
            out.write(data)

    def test_preserves_boot_target_and_original_init(self):
        expected = self.lines.replace(b'aurora/v10/initramfs.cpio.gz', focus.IMAGE.encode())
        self.assertEqual(self.files[focus.TRIAL],
                         b'Q' + focus.logo_record() + expected.replace(focus.ARGS, focus.FOCUS_ARGS))
        raw = gzip.decompress(self.files[focus.IMAGE])
        self.assertTrue(raw.startswith(self.init))
        self.assertEqual(len(raw) % 512, 0)
        self.assertEqual(raw.count(focus.HOOK + focus.SWITCH), 1)
        self.assertIn(b'focus/theme/hold.png\0', raw)
        self.assertEqual(raw.count(b'TRAILER!!!\0'), 1)

    def test_changed_inputs_rejected_independently(self):
        for path in (self.default, self.quiet, self.rescue, self.base / 'Image.gz',
                     self.base / 'initramfs.cpio.gz', self.base / 't6050-j716c-j716s.dtb'):
            with self.subTest(file=path.name):
                original = path.read_bytes()
                path.write_bytes(gzip.compress(b'other') if path.suffix == '.gz' else original + b'?')
                with self.assertRaises(ValueError):
                    stage.files_for(self.esp, {})
                path.write_bytes(original)

    def test_rejects_unknown_boot_arguments_even_on_matching_images(self):
        lines = self.lines.replace(b'loglevel=4', b'loglevel=4 extra=1')
        with self.assertRaisesRegex(ValueError, 'boot lines'):
            focus.trial_stage(b'V' + lines, b'Q' + lines, self.rescue.read_bytes())

    def test_requires_trailer_and_one_switch(self):
        with self.assertRaisesRegex(ValueError, 'trailer'):
            focus.extend(self.init, self.startup, {})
        for startup in (b'', self.startup + focus.SWITCH):
            with self.assertRaisesRegex(ValueError, 'switch_root'):
                focus.extend(self.init + focus.entry('TRAILER!!!', b'', 0, 0), startup, {})

    def test_marker_last_cancel_then_reuse_verified_files(self):
        stage.arm(self.esp, self.files, self.publish)
        self.assertEqual(self.writes, [focus.IMAGE, focus.TRIAL, stage.MARK])
        self.assertEqual(self.marker.read_bytes(), b'armed\naurora/stage2-focus2.bin\n')
        stage.cancel(self.esp, Path.unlink)
        self.assertEqual(stage.status(self.esp), 'clear')
        self.writes.clear()
        stage.arm(self.esp, self.files, self.publish)
        self.assertEqual(self.writes, [stage.MARK])
        self.assertEqual(self.default.read_bytes(), b'V' + self.lines)

    def test_first_spent_archived_only_after_full_verification(self):
        self.marker.write_bytes(focus.FIRST_SPENT)
        with self.assertRaises(ValueError):
            stage.arm(self.esp, self.files, self.publish)
        self.assertFalse(self.writes)
        def archive(src, dst):
            self.assertEqual(self.writes, [focus.IMAGE, focus.TRIAL])
            self.assertEqual(src.read_bytes(), focus.FIRST_SPENT)
            src.rename(dst)
        state = stage.status(self.esp)
        self.assertEqual(state, 'first-spent')
        stage.arm(self.esp, self.files, self.publish, state, archive)
        stage.verified(self.esp, self.files)
        self.assertEqual((self.esp/stage.RETIRED).read_bytes(), focus.FIRST_SPENT)
        self.assertEqual(self.writes[-1], stage.MARK)

    def test_first_spent_collision_and_race(self):
        self.marker.write_bytes(focus.FIRST_SPENT)
        backup = self.esp/stage.RETIRED
        backup.write_bytes(b'existing')
        with self.assertRaises(ValueError):
            stage.plan(self.esp, self.files, 'first-spent')
        self.assertEqual(backup.read_bytes(), b'existing')
        backup.unlink()
        def race(path, data):
            self.publish(path, data)
            self.marker.write_bytes(b'armed\nother\n')
        with self.assertRaises(ValueError):
            stage.arm(self.esp, self.files, race, 'first-spent', Path.rename)
        self.assertEqual(self.marker.read_bytes(), b'armed\nother\n')
        self.assertFalse(backup.exists())

    def test_no_replacement_or_foreign_cancellation(self):
        for data in (b'armed\nother\n', b'partial', focus.MARKER.replace(b'armed', b'spent'),
                     focus.MARKER):
            self.marker.write_bytes(data)
            with self.assertRaises(ValueError):
                stage.arm(self.esp, self.files, self.publish)
            if data != focus.MARKER:
                with self.assertRaises(ValueError):
                    stage.cancel(self.esp, Path.unlink)
            self.assertEqual(self.marker.read_bytes(), data)
        self.assertFalse(self.writes)

    def test_no_write_on_collision_symlink_or_low_space(self):
        self.usage.free = stage.MIN_FREE + sum(map(len, self.files.values())) - 1
        with self.assertRaisesRegex(ValueError, 'free space'):
            stage.arm(self.esp, self.files, self.publish)
        self.usage.free = stage.MIN_FREE*2
        path = self.esp / focus.TRIAL
        path.write_bytes(b'foreign')
        with self.assertRaisesRegex(ValueError, 'Different candidate'):
            stage.arm(self.esp, self.files, self.publish)
        path.unlink()
        path.symlink_to(self.default)
        with self.assertRaisesRegex(ValueError, 'Unexpected'):
            stage.arm(self.esp, self.files, self.publish)
        self.assertFalse(self.writes)

    def test_corrupt_readback_never_arms(self):
        with self.assertRaisesRegex(ValueError, 'readback'):
            stage.arm(self.esp, self.files, lambda p, data: self.publish(p, data[:-1]))
        self.assertEqual(stage.status(self.esp), 'clear')

    def test_marker_arriving_during_publish_is_preserved(self):
        def race(path, data):
            self.publish(path, data)
            if path == self.esp / focus.TRIAL:
                self.marker.write_bytes(focus.MARKER)
        with self.assertRaisesRegex(ValueError, 'Marker changed'):
            stage.arm(self.esp, self.files, race)
        self.assertNotIn(stage.MARK, self.writes)


class DeviceSelection(unittest.TestCase):
    def test_temporary_mount_readonly_and_cleanup_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / 'mount-parent'
            mount = parent / 'efi'
            info = dict(MountPoint=str(mount), FilesystemType='msdos', Internal=True,
                        Content='EFI', DeviceIdentifier='fixture', TotalSize=stage.ESP_SIZE-4096)
            for flags in (stage.os.ST_RDONLY, 0):
                parent.mkdir(mode=0o700)
                with (patch.object(stage, 'device', return_value='fixture'),
                      patch.object(stage, 'partition', return_value='fixture'),
                      patch.object(tempfile, 'mkdtemp', return_value=str(parent)) as create,
                      patch.object(stage, 'sudo') as command,
                      patch.object(stage, 'disk_info', return_value=info),
                      patch.object(Path, 'is_mount', side_effect=[True, False]),
                      patch.object(stage.os, 'statvfs', return_value=Mock(f_flag=flags))):
                    if flags:
                        with stage.mounted(readonly=True) as esp:
                            self.assertEqual(esp, mount)
                    else:
                        with self.assertRaisesRegex(ValueError, 'access mode'):
                            with stage.mounted(readonly=True):
                                self.fail('Unexpected writable EFI mount accepted')
                    create.assert_called_once_with(dir='/private/tmp', prefix='focus-mount-')
                    self.assertEqual(command.call_args_list[0].args, (
                        stage.DISKUTIL, 'mount', 'readOnly', '-mountPoint', str(mount), 'fixture'))
                    command.assert_called_with(stage.DISKUTIL, 'unmount', 'fixture')
                    self.assertFalse(parent.exists())

    @patch.object(stage, 'disk_info')
    def test_only_one_internal_unmounted_partition_of_expected_size(self, info):
        part = dict(Content='EFI', Size=stage.ESP_SIZE, DeviceIdentifier='fixture')
        good = dict(Internal=True, TotalSize=stage.ESP_SIZE)
        def probe(parts, details):
            info.side_effect = [{'AllDisksAndPartitions': [{'Partitions': parts}]}, details]
            return stage.device()
        self.assertEqual(probe([part], good), 'fixture')
        for parts in ([], [part, part], [dict(part, Size=1)], [dict(part, Content='data')]):
            with self.assertRaises(ValueError):
                probe(parts, good)
        for bad in (dict(Internal=False), dict(TotalSize=1), dict(MountPoint='/occupied')):
            with self.assertRaises(ValueError):
                probe([part], dict(good, **bad))
