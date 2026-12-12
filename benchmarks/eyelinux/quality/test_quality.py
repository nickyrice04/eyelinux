# SPDX-License-Identifier: MIT
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality as q


class Quality(unittest.TestCase):
    def test_oracles(self):
        for key, (_, expected) in q.CASES.items():
            with self.subTest(key):
                answer = expected if isinstance(expected, str) else json.dumps(expected)
                self.assertTrue(q.score(key, " " + answer + "\n"))
                self.assertFalse(q.score(key, "Result: " + answer))
                self.assertFalse(q.score(key, ""))

    def test_json(self):
        self.assertTrue(q.score("json/record", '{"count": 3, "city":"Lima"}'))
        for text in ('{"open":true,"open":false}', '{"open":0}', '{"open":false,"x":0}',
                     '{"open":NaN}', '{"open":"false"}', '```json\n{"open":false}\n```'):
            self.assertFalse(q.score("json/boolean", text))
        self.assertFalse(q.score("json/record", '{"city":"Lima","count":3.0}'))
        self.assertFalse(q.score("json/nested", '{"pair":[7,2]}'))

    def test_exact(self):
        self.assertFalse(q.score("math/words", "17 + 25 = 42"))
        self.assertFalse(q.score("tools/quoted", "ALLOW"))
        self.assertFalse(q.score("tools/edit", '{"action":"edit"}'))
        self.assertFalse(q.score("code/list", "print(9)"))

    def test_custom_code(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
            root = Path(tmp)
            (root / "config.json").write_text("{}")
            (root / "tokenizer_config.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "safetensors"):
                q.local_config(root)
            (root / "model.safetensors").touch()
            for name in ("config.json", "tokenizer_config.json"):
                for key in ("model_file", "auto_map"):
                    (root / name).write_text(json.dumps({key: "custom"}))
                    with self.assertRaisesRegex(ValueError, "custom code"):
                        q.local_config(root)
                (root / name).write_text("{}")

    def setUp(self):
        rows = {k: {"pass": k == "code/list", "input_sha256": k, "output_sha256": k}
                for k in q.CASES}
        self.stock = dict(protocol={"temperature": 0}, rows=rows, scores=q.totals(rows),
                          sha256="stock")
        self.variant = deepcopy(self.stock)
        self.variant["sha256"] = "variant"

    def test_same_total_different_answers(self):
        rows = self.variant["rows"]
        for key in ("code/list", "math/change"):
            rows[key]["pass"] = not rows[key]["pass"]
            rows[key]["output_sha256"] = "different"
        self.variant["scores"] = q.totals(rows)
        diff = q.compare(self.stock, self.variant)
        self.assertEqual(diff["gains"], ["math/change"])
        self.assertEqual(diff["losses"], ["code/list"])
        self.assertEqual(diff["unchanged"], 18)
        self.assertEqual(len(diff["changed_text"]), 2)

    def test_incompatible(self):
        for mutate in (lambda x: x["rows"].pop("tools/read"),
                       lambda x: x["rows"]["math/change"].update(input_sha256="changed"),
                       lambda x: x["rows"]["math/change"].update({"pass": 0}),
                       lambda x: x["protocol"].update(temperature=1),
                       lambda x: x["scores"].update(correct=9)):
            variant = deepcopy(self.variant)
            mutate(variant)
            with self.assertRaises(ValueError):
                q.compare(self.stock, variant)


if __name__ == "__main__":
    unittest.main()
