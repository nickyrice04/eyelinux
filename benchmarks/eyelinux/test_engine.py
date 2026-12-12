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
