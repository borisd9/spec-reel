"""Tests for eval_run.py with a fake agent that writes canned run folders: no agent, no ffmpeg."""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_run  # noqa: E402
import test_eval_stage as canned  # noqa: E402

CASE = {**canned.CASE, "name": "01-tense", "sources": ["sources/plan.md"]}


class FakeAgent:
    """One behavior per call: good, gate3 (went past gate 2), nofolder, crash."""

    def __init__(self, *behaviors):
        self.behaviors, self.calls = list(behaviors), []

    def __call__(self, cmd, cwd, timeout):
        self.calls.append((cmd, cwd, timeout))
        behavior = self.behaviors.pop(0)
        if behavior == "crash":
            return 2, "boom"
        if behavior != "nofolder":
            run = Path(re.search(r"--output-root (\S+)", cmd[-1]).group(1)) / "spec-reel-2026-12-09"
            (run / "capture/extracted").mkdir(parents=True)
            (run / "RUN.md").write_text(canned.RUN_MD + ("- gate 3 (look): auto (yolo) 10:02 x sha256 c\n" if behavior == "gate3" else ""))
            (run / "capture/extracted/visible-text.txt").write_text(canned.DIGEST)
            (run / "user_script.txt").write_text(canned.script(canned.good_lines()))
        return 0, "done"


class EvalRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.skill = Path(self.tmp.name) / "skill"
        self.case_dir = Path(self.tmp.name) / "cases/01-tense"
        (self.case_dir / "sources").mkdir(parents=True)
        (self.case_dir / "case.json").write_text(json.dumps(CASE))
        (self.case_dir / "sources/plan.md").write_text("plan")
        self.skill.mkdir()

    def run_case(self, agent, runs=3):
        return eval_run.run_case(self.skill, self.case_dir, "stage", runs, ["agent", "-p"], agent)

    def test_invocation_flags(self):
        out = Path("/tmp/out")
        stage = eval_run.invocation(self.skill, self.case_dir, CASE, out, "stage")
        self.assertIn(f"Read {self.skill / 'SKILL.md'} and follow it as the spec-reel skill, invoked with: --yolo "
                      f"--stop-after script --output-root /tmp/out ", stage)
        self.assertTrue(stage.endswith(str(self.case_dir.resolve() / "sources/plan.md")))
        self.assertNotIn("discussion", stage)
        e2e = eval_run.invocation(self.skill, self.case_dir, {**CASE, "discussion": True}, out, "e2e")
        self.assertNotIn("--stop-after", e2e)
        self.assertIn("--output-root /tmp/out discussion /", e2e)

    def test_two_of_three_passes_the_case(self):
        agent = FakeAgent("good", "gate3", "good")
        results = self.run_case(agent)
        s = eval_run.summarize(results)["01-tense"]
        self.assertEqual((s["runs"], s["passed"], s["case_pass"], s["checks"]["gate_order"]), (3, 2, True, 2))
        self.assertTrue(all(c[1].parent == self.skill.resolve() / "evals/out/01-tense" for c in agent.calls))
        self.assertTrue(all(c[2] == 3600 for c in agent.calls))

    def test_one_of_three_fails_the_case(self):
        s = eval_run.summarize(self.run_case(FakeAgent("good", "gate3", "gate3")))["01-tense"]
        self.assertEqual((s["passed"], s["case_pass"]), (1, False))

    def test_missing_run_folder_is_recorded_and_next_run_continues(self):
        results = self.run_case(FakeAgent("nofolder", "crash", "good"))
        self.assertEqual(len(results), 3)
        for bad in results[:2]:
            self.assertEqual([(c["name"], c["ok"]) for c in bad["checks"]], [("agent", False)])
        self.assertIn("exited with 2: boom", results[1]["checks"][0]["detail"])
        self.assertTrue(all(c["ok"] for c in results[2]["checks"] if c["group"] == "generic"))

    def test_old_run_output_is_deleted_first(self):
        old = self.skill.resolve() / "evals/out/01-tense/stage-1/spec-reel-2026-01-01"
        old.mkdir(parents=True)
        results = self.run_case(FakeAgent("good"), runs=1)
        self.assertFalse(old.exists())
        self.assertEqual(results[0]["checks"][0]["name"], "agent")
        self.assertTrue(results[0]["checks"][0]["ok"])

    def test_table_lists_every_check(self):
        out = Path(self.tmp.name) / "res/stage.json"
        argv = [str(self.case_dir), "--tier", "stage", "--agent", "agent -p", "--skill-dir", str(self.skill), "--out", str(out)]
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            code = eval_run.main(argv, FakeAgent("good", "good", "gate3"))
        self.assertEqual(code, 0)
        text = printed.getvalue()
        for name in ("agent", "gate_order", "script_check", "length", "intro_not_announcement", "edge_lines"):
            self.assertIn(name, text)
        self.assertIn("| 01-tense | 2/3 |", text)
        self.assertEqual(len(json.loads(out.read_text())["results"]), 3)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(eval_run.main(argv, FakeAgent("crash", "crash", "good")), 1)


if __name__ == "__main__":
    unittest.main()
