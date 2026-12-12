# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import probe


class Capacity(unittest.TestCase):
    def setUp(self):
        self.memory = dict.fromkeys(probe.LEDGER, 0)

    def test_zero_is_disabled_and_held_limit_never_refuses(self):
        self.memory.update(held_limit=1, user_resident=7)
        self.assertEqual(probe.allowance(self.memory), {"status": "no_admission_limit"})

    def test_active_device_limits_charge_kernel_and_distinct_user_totals(self):
        self.memory.update(limit=100, user_committed=20, user_unreclaimable=3,
                           kernel_resident=8, unreclaimable_limit=85)
        self.assertEqual(probe.allowance(self.memory)["bytes"], 72)
        self.memory["unreclaimable_limit"] = 80
        self.assertEqual(probe.allowance(self.memory)["bytes"], 69)
        self.memory["kernel_resident"] = 500
        self.assertEqual(probe.allowance(self.memory)["bytes"], 0)

    def test_missing_charges_are_unknown(self):
        del self.memory["limit"]
        self.assertEqual(probe.allowance(self.memory), {"status": "incomplete"})
        self.memory["limit"] = 500
        del self.memory["user_committed"]
        self.assertEqual(probe.allowance(self.memory), {"status": "incomplete"})

    def test_v10_planning_case(self):
        mib = 1 << 20
        self.memory.update(client_unreclaimable_limit=62511*mib, unreclaimable_limit=83766*mib,
                           kernel_resident=1024*mib, user_unreclaimable=3000*mib)
        case = probe.allowance(self.memory)
        self.assertEqual(case["binding"], ["client_unreclaimable_limit"])
        self.assertAlmostEqual(case["after_all_bytes"]/mib, 3332.22, places=2)
        self.assertAlmostEqual(case["after_text_bytes"]/mib, 27040.22, places=2)
        self.memory["client_limit"] = 40000*mib
        case = probe.allowance(self.memory)
        self.assertLess(case["after_all_bytes"], 0)
        self.assertGreater(case["after_text_bytes"], 0)

    def test_decode_excludes_lexical_indexer_and_other_modalities(self):
        table = {name: {"data_offsets": (8, 10)} for name in (
            "language_model.x", "language_model.ngram.q", "language_model.1.indexer.q",
            "vision_tower.x", "mtp.x")}
        self.assertEqual(probe.payloads(table, "language_model.ngram."),
                         {"all": 10, "text": 2, "ngram": 2})


class Hardware(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.gpu = self.root / "sys/class/drm/renderD128/device"
        self.smc = self.root / "sys/class/hwmon/hwmon0"

    @staticmethod
    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def seed(self, n):
        self.write(self.gpu / "agx_stats", f"busy_ns {10*n}\npstate_status valid\nachieved_frequency_hz 123")
        self.write(self.gpu / "gpu_memory", f"refused {3*n}\nprivate_id hidden")
        self.write(self.gpu / "power/runtime_status", "active")
        self.write(self.gpu / "power/runtime_active_time", str(n*500))
        self.write(self.gpu / "power/runtime_suspended_time", str(n*1500))
        self.write(self.smc / "name", "macsmc_hwmon")
        self.write(self.smc / "power1_label", "Total System Power")
        self.write(self.smc / "power1_input", str(n*8_000_000))
        self.write(self.root / "sys/class/power_supply/abc/online", "1")
        self.write(self.root / "proc/stat", f"intr {5*n} 20 1 4\nctxt {6*n}\nbtime 123")
        self.write(self.root / "proc/vmstat", f"pgmajfault {n}\nworkingset_refault_file {n*2}")
        self.write(self.root / "proc/pressure/memory", f"some avg10=0.00 total={n*40}\nfull total=1")

    def test_two_seconds_with_one_transition(self):
        self.seed(1)
        def transition(duration):
            if duration == 1:
                self.seed(2)

        with patch("probe.time.monotonic", side_effect=[0, 0, 0.5, 0.5, 1.5, 1.5, 2]), \
                patch("probe.time.sleep", side_effect=transition):
            result = probe.sample(self.root, 2)
        self.assertEqual(result["pstr_median_w"], 12)
        self.assertEqual(result["pstr_samples"], 2)
        self.assertEqual(result["external"], [True, True])
        self.assertEqual(result["gpu_end"]["achieved_hz"], 123)
        self.assertEqual(result["gpu_runtime_active_ms"], 500)
        self.assertEqual(result["gpu_runtime_suspended_ms"], 1500)
        self.assertEqual(result["gpu_refusals"], 3)
        self.assertEqual(result["gpu_busy_ns"], 10)
        self.assertEqual(result["host_delta"], dict(ctxt=6, intr=5, stall_us=40,
                                                    pgmajfault=1, workingset_refault_file=2))
        for value in ("hidden", "private_id", "renderD", "abc", str(self.root)):
            self.assertNotIn(value, json.dumps(result))

    def timed(self, seconds=20, *, stall=0, **options):
        now = 0
        def sleep(duration):
            nonlocal now
            self.assertGreater(duration, 0)
            now += duration + (stall if now == 0 else 0)
        with patch("probe.time.monotonic", side_effect=lambda: now), \
                patch("probe.time.sleep", side_effect=sleep) as sleeps:
            row = probe.sample(self.root, seconds, **options)
        self.assertEqual(row["probe_sleeps"], sleeps.call_count)
        return row

    def test_one_sleep_without_power_polling(self):
        missing = self.timed()
        self.assertEqual(missing["probe_sleeps"], 1)
        self.assertEqual(missing["seconds"], 20)
        self.assertEqual(missing["pstr_mode"], "unavailable")
        self.assertIsNone(missing["probe_voluntary_switches"])
        self.seed(1)
        with patch("probe.total_power", side_effect=AssertionError("unexpected SMC discovery")):
            quiet = self.timed(endpoints_only=True)
        self.assertEqual(quiet["probe_sleeps"], 1)
        self.assertEqual(quiet["pstr_mode"], "off")
        self.assertEqual(quiet["pstr_samples"], 0)
        self.assertIsNone(quiet["pstr_median_w"])
        self.assertEqual(quiet["host_delta"]["ctxt"], 0)
        self.assertEqual(quiet["gpu_busy_ns"], 0)

    def test_polling_and_late_wakeup(self):
        self.seed(1)
        regular = self.timed()
        self.assertEqual((regular["probe_sleeps"], regular["pstr_samples"]), (21, 20))
        delayed = self.timed(5, stall=2.6)
        self.assertEqual(delayed["seconds"], 5)
        self.assertEqual((delayed["probe_sleeps"], delayed["pstr_samples"]), (4, 2))
        overrun = self.timed(5, stall=5)
        self.assertEqual((overrun["probe_sleeps"], overrun["pstr_samples"]), (1, 0))
        self.assertEqual(overrun["seconds"], 5.5)
        self.write(self.smc / "power1_input", "")
        lost = self.timed()
        self.assertEqual((lost["probe_sleeps"], lost["pstr_samples"]), (2, 0))

    def test_name_once_per_chip(self):
        self.seed(1)
        for i in range(2, 17):
            self.write(self.smc / f"power{i}_label", "another rail")
        with patch("probe.read", wraps=probe.read) as read:
            self.assertEqual(probe.total_power(self.root), self.smc / "power1_input")
            self.assertEqual(sum(c.args[0].name == "name" for c in read.call_args_list), 1)

    def thread(self, tid, start, voluntary, forced):
        task = self.root / "proc/31248/task" / str(tid)
        self.write(task / "stat", f"{tid} (private ) name) S " + "0 "*18 + f"{start} 0 0")
        self.write(task / "status", f"Name: private-name\nvoluntary_ctxt_switches: {voluntary}\n"
                   f"nonvoluntary_ctxt_switches: {forced}\n")

    def test_task_counters_are_anonymous_and_optional(self):
        self.thread(31248, 100, 20, 3)
        self.thread(31249, 200, 50, 7)
        own = self.root / "proc/self/status"
        self.write(own, "voluntary_ctxt_switches: 10")
        def change(_):
            self.thread(31248, 100, 25, 5)
            self.thread(31249, 200, 58, 7)
            self.write(own, "voluntary_ctxt_switches: 11")
        with patch("probe.time.sleep", side_effect=change):
            result = probe.sample(self.root, 20, endpoints_only=True, task_pid=31248)
        self.assertEqual(result["probe_voluntary_switches"], 1)
        self.assertEqual(result["task_switches"], dict(threads=2, voluntary=13, nonvoluntary=2))
        for value in ("private", "31248", "31249", str(self.root)):
            self.assertNotIn(value, json.dumps(result))
        self.assertIsNone(self.timed(task_pid=500)["task_switches"])

    def test_task_replacement_reset_and_incomplete_samples_are_unknown(self):
        self.thread(31248, 100, 20, 3)
        before = probe.tasks(self.root, 31248)
        for start, n in [(101, 70), (100, 18), (100, "bad")]:
            self.thread(31248, start, n, 3)
            self.assertIsNone(probe.task_delta(before, probe.tasks(self.root, 31248)))
        self.thread(31248, 100, 20, 3)
        self.thread(31249, 201, 5, 7)
        self.assertIsNone(probe.task_delta(before, probe.tasks(self.root, 31248)))

    def test_compare_idle_buffers_all_windows(self):
        rows = []
        def sample(root, seconds, **options):
            self.assertEqual(seconds, 20)
            rows.append(options["endpoints_only"])
            return {"endpoints": rows[-1]}
        with patch("probe.sys.platform", "linux"), patch("probe.sys.argv", ["probe", "--compare-idle"]), \
                patch("probe.total_power", return_value=self.smc / "power1_input"), \
                patch("probe.sample", side_effect=sample), patch("builtins.print") as output:
            output.side_effect = lambda _: self.assertEqual(len(rows), 3)
            probe.main()
        self.assertEqual(rows, [False, True, False])
        self.assertEqual(output.call_count, 3)

    def test_unsupported_and_reset_do_not_look_idle(self):
        self.seed(2)
        start = probe.gpu_snapshot(self.gpu)
        self.seed(1)
        self.write(self.gpu / "agx_stats", "busy_ns stale\npstate_status unsupported\nachieved_frequency_hz 0")
        self.write(self.gpu / "power/runtime_status", "unsupported")
        end = probe.gpu_snapshot(self.gpu)
        h = probe.host_snapshot(self.root)
        result = probe.report((h, h), (start, end), [], 1)
        self.assertIsNone(end["achieved_hz"])
        self.assertIsNone(result["gpu_busy_ns"])
        self.assertIsNone(result["gpu_runtime_active_ms"])
        self.assertIsNone(result["gpu_refusals"])
        self.assertIsNone(result["pstr_median_w"])

    def test_no_or_ambiguous_devices(self):
        self.assertIsNone(probe.gpu_device(self.root))
        self.assertEqual(probe.gpu_snapshot(None), {})
        self.assertIsNone(probe.total_power(self.root))
        self.seed(1)
        self.write(self.root / "sys/class/drm/renderD129/device/agx_stats", "unsupported")
        self.write(self.smc / "power2_label", "SMC PSTR")
        self.assertIsNone(probe.gpu_device(self.root))
        self.assertIsNone(probe.total_power(self.root))

    def test_malformed_fields_never_escape(self):
        self.write(self.gpu / "gpu_memory", "limit 4\nlimit 8\nuser_kept -1\nrefused 2 3")
        self.write(self.gpu / "agx_stats", "busy_ns 18446744073709551616\npstate_status hidden")
        self.write(self.gpu / "power/runtime_status", "hidden")
        gpu = probe.gpu_snapshot(self.gpu)
        self.assertIsNone(gpu["busy_ns"])
        self.assertTrue(all(v is None for v in gpu["memory"].values()))
        self.assertNotIn("hidden", json.dumps(gpu))
