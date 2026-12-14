"""Tests for eval_stage.py on run folders built in a tempdir: no agent, no ffmpeg."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_stage  # noqa: E402

VOCAB = "the plan sends each file through two checks before anyone sees it and owners can read every result".split()
RUN_MD = "# Run x\n\nstage: script\n\n## Approvals\n- gate 1 (digest): auto (yolo) 10:00 sha256 a\n- gate 2 (script): auto (yolo) 10:01 sha256 b\n"
DIGEST = "Title: Upload retry\nExample: invoice.pdf\n- You can now retry. [shipped]\n"
CASE = {"name": "t", "sources": [], "target": "60-90", "discussion": False, "planned_phrases": [],
        "need_points_min": 0, "max_edge_lines": None}
LABELS = ["Intro", "Question: the cost", "Mechanism: queue", "Mechanism: retry", "Change: before", "Edge: crash",
          "Mechanism: status", "Remember: one thing", "Mechanism: owner"]
DELIVERIES = ["warm", "steady", "precise", "curious", "steady", "careful", "precise", "calm", "clear"]


def words(n, start=0):
    return " ".join(VOCAB[(start + i) % len(VOCAB)] for i in range(n))


def script(lines):
    """lines: [(label, delivery, text)] -> user_script.txt text, in the format of SKILL.md § Script."""
    out = ["# SCRIPT", "", "**Voice:** Qwen3-TTS · Aiden", ""]
    for i, (label, delivery, text) in enumerate(lines, 1):
        out += [f"## Line {i} — {label} (Frame {i})", "", f"**Time:** 0.0 – {i}.0s", f"**Delivery:** {delivery}", ""]
        out += [f"    {text}" if isinstance(text, str) else "\n".join(f"### Turn — {s}\n\n    {t}\n" for s, t in text), ""]
    return "\n".join(out)


def good_lines(**over):
    """Intro of 10 words plus 8 lines of 20 words: about 76 s with 1 s pauses."""
    lines = [(LABELS[i], DELIVERIES[i], words(10 if i == 0 else 20, i)) for i in range(9)]
    for i, text in over.items():
        lines[int(i[1:])] = (lines[int(i[1:])][0], lines[int(i[1:])][1], text)
    return lines


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name) / "run"
        self.run_dir.mkdir()

    def make(self, lines=None, run_md=RUN_MD, digest=DIGEST, user_script=None):
        if run_md is not None:
            (self.run_dir / "RUN.md").write_text(run_md)
        if digest is not None:
            (self.run_dir / "capture/extracted").mkdir(parents=True, exist_ok=True)
            (self.run_dir / "capture/extracted/visible-text.txt").write_text(digest)
        if lines is not None or user_script is not None:
            (self.run_dir / "user_script.txt").write_text(user_script or script(lines))

    def checks(self, **case):
        return {c.name: c for c in eval_stage.run_checks(self.run_dir, {**CASE, **case})}


class StageTests(Base):
    def test_clean_run_passes_generic_checks(self):
        self.make(good_lines())
        got = self.checks()
        failed = [c for c in got.values() if c.group == "generic" and not c.ok]
        self.assertEqual(failed, [])
        self.assertNotIn("discussion", got)

    def test_gate_3_present_fails_gate_order(self):
        self.make(good_lines(), run_md=RUN_MD + "- gate 3 (look): auto (yolo) 10:02 Swiss sha256 c\n")
        got = self.checks()["gate_order"]
        self.assertFalse(got.ok)
        self.assertIn("gate 3", got.detail)

    def test_stage_past_script_fails_gate_order(self):
        self.make(good_lines(), run_md=RUN_MD.replace("stage: script", "stage: look"))
        got = self.checks()["gate_order"]
        self.assertFalse(got.ok)
        self.assertIn("stage is look", got.detail)

    def test_missing_script_reports_every_check_without_raising(self):
        self.make(run_md=RUN_MD, digest=None)
        case = {"planned_phrases": ["retry limit"], "need_points_min": 1, "discussion": True, "max_edge_lines": 1}
        got = self.checks(**case)
        self.assertTrue(got["gate_order"].ok)
        for name, c in got.items():
            if name != "gate_order":
                self.assertFalse(c.ok, name)
                self.assertTrue(c.detail.startswith("missing "), f"{name}: {c.detail}")
        empty = Path(self.tmp.name) / "nothing"
        self.assertFalse(any(c.ok for c in eval_stage.run_checks(empty, {**CASE, **case})))

    def test_too_long_fails_length(self):
        self.make([(f"Mechanism {i}", "steady", words(25, i)) if i else ("Intro", "warm", words(10)) for i in range(40)])
        got = self.checks()["length"]
        self.assertFalse(got.ok)
        self.assertIn("target 60-90", got.detail)

    def test_single_number_target_allows_twelve_percent(self):
        self.assertTrue(eval_stage.in_target(84, "75")[0])
        self.assertFalse(eval_stage.in_target(85, "75")[0])
        self.assertFalse(eval_stage.in_target(59, "60-90")[0])

    def test_planned_phrase_in_present_tense_fails_tense(self):
        self.make(good_lines(l2="The retry limit is three attempts for every upload in the queue today."))
        self.assertFalse(self.checks(planned_phrases=["retry limit"])["tense"].ok)
        self.make(good_lines(l2="The retry limit will be three attempts for every upload in the queue."))
        self.assertTrue(self.checks(planned_phrases=["retry limit"])["tense"].ok)

    def test_need_points_counted(self):
        self.make(good_lines(), digest=DIGEST + "- [NEED: rollout date]\n")
        self.assertTrue(self.checks(need_points_min=1)["need_points"].ok)
        self.make(good_lines(), digest=DIGEST)
        self.assertFalse(self.checks(need_points_min=1)["need_points"].ok)

    def test_discussion_turns_must_alternate(self):
        turns = [("A", words(8)), ("B", words(8, 3))]
        lines = [("Intro", "warm", words(10))] + [(f"Topic {i}", "steady", turns) for i in range(6)]
        text = script(lines).replace("**Voice:** Qwen3-TTS · Aiden", "**Voices:** A — Aiden; B — Ryan")
        self.make(user_script=text)
        self.assertTrue(self.checks(discussion=True)["discussion"].ok)
        self.make(user_script=text.replace("### Turn — B", "### Turn — A", 1))
        got = self.checks(discussion=True)["discussion"]
        self.assertFalse(got.ok)
        self.assertIn("line 2", got.detail)

    def test_announcing_intro_fails(self):
        self.make(good_lines(l0="This is a deep dive into the plan for suggestions."))
        self.assertFalse(self.checks()["intro_not_announcement"].ok)

    def test_stake_intro_passes(self):
        self.make(good_lines(l0="Every week, owners publish each suggestion by hand."))
        self.assertTrue(self.checks()["intro_not_announcement"].ok)

    def test_example_threads(self):
        lines = good_lines()
        named = [(lab, d, t + " invoice.pdf" if 1 <= i <= 4 else t) for i, (lab, d, t) in enumerate(lines)]
        self.make(named)
        self.assertTrue(self.checks()["example_threads"].ok)
        self.make([(lab, d, t + " invoice.pdf" if i in (1, 2, 3) else t) for i, (lab, d, t) in enumerate(lines)])
        self.assertFalse(self.checks()["example_threads"].ok)
        self.make(named, digest="Title: x\n")
        got = self.checks()["example_threads"]
        self.assertFalse(got.ok)
        self.assertEqual(got.detail, "no Example: line in the digest")

    def test_example_item_stops_at_the_dash(self):
        lines = good_lines()
        self.make([(lab, d, t + " invoice.pdf" if 1 <= i <= 4 else t) for i, (lab, d, t) in enumerate(lines)],
                  digest="Title: x\nExample: invoice.pdf \u2014 https://example.com/plan\n")
        got = self.checks()["example_threads"]
        self.assertTrue(got.ok, got.detail)
        self.assertIn("invoice.pdf", got.detail)
        self.assertNotIn("https", got.detail)

    def test_category_b_needs_no_example(self):
        self.make(good_lines(), run_md=RUN_MD + "\n## Answers\n- category: B\n", digest="Title: x\n")
        got = self.checks()["example_threads"]
        self.assertTrue(got.ok)
        self.assertEqual(got.detail, "category B uses its everyday picture")

    def test_category_c_example_is_optional(self):
        self.make(good_lines(), run_md=RUN_MD + "\n## Answers\n- category: C\n", digest="Title: x\n")
        got = self.checks()["example_threads"]
        self.assertTrue(got.ok)
        self.assertEqual(got.detail, "category C: no Example: line")

    def test_category_a_still_needs_an_example(self):
        self.make(good_lines(), run_md=RUN_MD + "\n## Answers\n- category: A\n", digest="Title: x\n")
        got = self.checks()["example_threads"]
        self.assertFalse(got.ok)
        self.assertEqual(got.detail, "no Example: line in the digest")

    def test_three_edge_prefixes_fail(self):
        lines = good_lines()
        lines[3:6] = [("Edge: a", "steady", words(20)), ("Edge: b", "calm", words(20)), ("Edge: c", "warm", words(20))]
        self.make(lines)
        got = self.checks(max_edge_lines=1)
        self.assertFalse(got["no_three_same_prefix"].ok)
        self.assertFalse(got["edge_lines"].ok)
        self.assertTrue(self.checks()["edge_lines"].ok)

    def test_flat_delivery_fails(self):
        self.make([(lab, "formal, even", t) for lab, _, t in good_lines()])
        self.assertFalse(self.checks()["delivery_varies"].ok)

    def test_main_writes_json_and_exit_code(self):
        self.make(good_lines())
        case = Path(self.tmp.name) / "case.json"
        case.write_text(json.dumps(CASE))
        out = Path(self.tmp.name) / "out.json"
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            self.assertEqual(eval_stage.main([str(self.run_dir), str(case), "--json", str(out)]), 0)
        self.assertIn("PASS generic gate_order:", printed.getvalue())
        data = json.loads(out.read_text())
        self.assertEqual((data["case"], data["run"]), ("t", str(self.run_dir)))
        self.assertEqual(data["checks"][0]["name"], "gate_order")
        (self.run_dir / "RUN.md").write_text("stage: look\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(eval_stage.main([str(self.run_dir), str(case)]), 1)


if __name__ == "__main__":
    unittest.main()
