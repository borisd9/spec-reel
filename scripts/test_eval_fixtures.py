"""The eval fixtures and the docs that point at them: every case parses, every source exists, the trigger set is balanced."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASE_KEYS = {"name", "sources", "target", "discussion", "planned_phrases", "need_points_min", "max_edge_lines"}


class EvalFixtureTests(unittest.TestCase):
    def test_every_case_is_complete(self):
        cases = sorted((ROOT / "evals").glob("stage/*/case.json")) + sorted((ROOT / "evals").glob("e2e/*/case.json"))
        self.assertEqual(len(cases), 5)
        for f in cases:
            case = json.loads(f.read_text())
            self.assertEqual(set(case), CASE_KEYS, f)
            self.assertEqual(case["name"], f.parent.name)
            self.assertTrue(case["sources"], f)
            for s in case["sources"]:
                text = (f.parent / s).read_text()
                self.assertTrue(300 <= len(text.split()) <= 600, f"{f.parent / s}: {len(text.split())} words")

    def test_triggers_are_ten_and_ten(self):
        data = json.loads((ROOT / "evals/triggers.json").read_text())
        queries = [d["query"] for d in data]
        self.assertTrue(all(q.strip() for q in queries))
        self.assertEqual(len(set(queries)), len(queries))
        self.assertEqual([sum(d["should_trigger"] is flag for d in data) for flag in (True, False)], [10, 10])

    def test_eval_flags_are_documented_and_output_is_ignored(self):
        yolo = (ROOT / "references/yolo.md").read_text()
        self.assertIn("--stop-after script", yolo)
        self.assertIn("--output-root", yolo)
        self.assertIn("evals/out/", (ROOT / ".gitignore").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
