from pathlib import Path
import tempfile
import unittest
import energy
import engine
import fixture


class Engine(unittest.TestCase):
    def test_portable_fixture(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "fixture"
            row = fixture.generate(path, 4)
            self.assertEqual(row["parameters"], 64806144)
            self.assertEqual(engine.identity(path), "95db674d7d3a1de88c8d61d9215c967e2300bdddfd80d6a4769db78c163e554f")
            with self.assertRaises(FileExistsError):
                fixture.generate(path, 8)
            with self.assertRaises(ValueError):
                fixture.generate(path, 7)

    def test_prompts(self):
        inputs = engine.prompts(2048, 4, 4096)
        self.assertEqual(len(set(map(tuple, inputs))), 4)
        self.assertEqual(inputs[0][:128], engine.prompts(128, 1, 4096)[0])
        self.assertTrue(all(0 <= t < 4096 for row in inputs for t in row))

    def test_energy(self):
        points = [(t, 10 + t) for t in range(11)]
        self.assertEqual(energy.integrate(points, 10, 30)["J_per_output_token"], 5)
        for bad in ([], points[1:-1], points[:5] + points[6:], [(t, 10) for t in range(11)],
                    points[:-1] + [(10, float("nan"))]):
            with self.assertRaises(ValueError):
                energy.integrate(bad, 10, 30)

    def test_comparison(self):
        from compare import compare, summarize
        meta = dict(bench="mlx", sha256="fixture", architecture="qwen3_moe", bits=4,
                    backend="metal", runtime="a", mlx_lm="b", load_s=1)
        row = dict(**meta, matches_first=True, output_sha256="result", input_sha256="in",
                   batch=1, prompt_tokens=128, cached_tokens=0, tokens_per_lane=10,
                   pipeline=False, rep=0, first_token_ms=2, decode_aggregate_tps=1,
                   decode_per_lane_tps=1, prefill_incl_first_tps=64)
        ref = summarize([meta, row])
        self.assertEqual(compare(ref, ref)["comparisons"][0]["decode_ratio"], 1)
        for patch in ({"output_sha256": "other"}, {"cached_tokens": 127}, {"tokens_per_lane": 64}):
            with self.assertRaises(ValueError):
                compare(ref, summarize([meta, {**row, **patch}]))
        for patch in ({"matches_first": False}, {"first_token_ms": 0}, {"rep": 1}):
            with self.assertRaises(ValueError):
                summarize([meta, {**row, **patch}])

    def test_native_gates(self):
        import verify
        e = dict(cleanup_mask=True, modules=[True, True], sleep_off=True, lid_off=True,
                 external=[1], power=["Full"], panel=[300, 600], governors=["schedutil"])
        args = [e, {"changed": []}, dict(status="listed", apple_gpu=True, software_present=True)]
        verify.guard(*args, e)
        verify.guard(e, args[1], dict(status="missing"), e)
        for probe in (dict(status="error"), dict(status="listed", apple_gpu=False)):
            with self.assertRaises(ValueError):
                verify.guard(e, args[1], probe, e)
        for patch in ({"panel": [250, 600]}, {"governors": []}, {"external": [0]}, {"sleep_off": False}):
            with self.assertRaises(ValueError):
                verify.guard(*args, {**e, **patch})
        with self.assertRaises(ValueError):
            verify.gl([{"renderer": "llvmpipe"}])

    def test_thermal(self):
        import verify
        sample = dict(t=99, die_c=71.5, cap_khz=2000000, requested_khz=2000000)
        verify.thermal(100, sample)
        for patch in (dict(t=90), dict(t=120), dict(die_c=106), dict(die_c=float("nan")), dict(cap_khz=0)):
            with self.assertRaises(ValueError):
                verify.thermal(100, {**sample, **patch})

    def test_expert_comparison(self):
        from verify import experts
        rows = [dict(bench="expert-memory"), dict(bench="expert-replay", scope="native-apple",
                weights="fixture", weight_bytes=26738688, arithmetic=False, timestamp_bits=0)]
        def result(name, dispatches, median):
            return dict(bench="expert-block", schedule=name, dispatches=dispatches,
                        waits=5 if name=="separate" else 1, correct=True, max_rel_l2=1e-7,
                        max_peak_ratio=2e-7, down_reductions=2048 if dispatches==2 else 16384,
                        down_scratch_bytes=0 if dispatches==2 else 65536, median_us=median,
                        samples_us=[median]*22+[median*2,median*3])
        rows.extend([result("separate",5,50), result("recorded",5,40), result("fused",3,30),
                     result("down-mix",2,20)])
        summary = experts(rows)
        self.assertEqual(summary["submission"]["median_speedup"], 1.25)
        self.assertEqual(summary["gate_fusion"]["median_speedup"], 40/30)
        pair, = summary["comparisons"]
        self.assertEqual(pair["median_speedup"],1.5)
        self.assertEqual((pair["control_p95_us"],pair["candidate_p95_us"]),(60,40))
        self.assertIsNone(pair["gpu_command_speedup"])
        for patch in (dict(down_scratch_bytes=65536), dict(down_reductions=16384),
                      dict(samples_us=[20]*23), dict(samples_us=[20]*23+[float("nan")]),
                      dict(median_us=21), dict(correct=False), dict(max_rel_l2=1e-4),
                      dict(max_peak_ratio=1e-3), dict(gpu_command_median_us=2)):
            with self.assertRaises(ValueError):
                experts([*rows[:-1], {**rows[-1], **patch}])
        with self.assertRaises(ValueError):
            experts([rows[0], {**rows[1], "scope":"software-check"}, *rows[2:]])
        rows[1].update(arithmetic=True, timestamp_bits=64)
        rows.extend([result("fused-subgroup",3,12),result("down-mix-subgroup",2,16)])
        for r in rows[2:]:
            gpu = 4 if r["dispatches"]==2 else 8
            r.update(gpu_command_median_us=gpu, gpu_command_samples_us=[gpu]*12)
        pairs = experts(rows)["comparisons"]
        self.assertEqual([p["median_speedup"] for p in pairs],[1.5,.75])
        self.assertEqual(pairs[1]["gpu_command_speedup"],2)
        for bad in (rows[:-1], rows+[rows[-1]], rows[:-1]+[rows[-2]]):
            with self.assertRaises(ValueError):
                experts(bad)

    def test_reference_controls(self):
        import verify
        refs = Path(__file__).resolve().parents[1] / "results/macos-2026-12-11-eyelinux"
        for kind, name in [("energy", "energy8"), ("llama", "llama")]:
            reference = verify.read(refs / f"{name}.jsonl")
            rows = [{**r, "backend": "vulkan", "backends": "Vulkan", "gpu_info": "Apple M5 Max"}
                    for r in reference]
            verify.paired(kind, rows, reference)
            with self.assertRaises(ValueError):
                verify.paired(kind, rows[:1], reference)
            rows[-1].update(output_sha256="wrong", build_commit="wrong")
            with self.assertRaises(ValueError):
                verify.paired(kind, rows, reference)
