"""Tests for eval_e2e.py with a fake runner: no npx, no ffmpeg, no render."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_e2e  # noqa: E402
import layout_check as lc  # noqa: E402

STORYBOARD = """## Frame 1 — Intro
- src: compositions/intro.html
## Frame 2 — Number
- src: compositions/count.html
- shape: number
## Frame 3 — Demo
- src: compositions/demo.html
- asset_candidates: public/demo-01.mp4 — the upload
## Frame 4 — Flow
- src: compositions/flow.html
- shape: steps
"""
DURATIONS = {1: 4.0, 2: 6.0, 3: 4.0, 4: 6.0}  # 0-4 intro, 4-10 number, 10-14 demo, 14-20 flow
RUN_MD = "stage: done\n- category: A\n\n## Final render\n- qc: pass\n- cover: 2.4 s\n"
CASE = {"name": "e", "target": "15-25"}


def synthetic(kind):
    px = bytearray([238]) * (lc.W * lc.H)
    boxes = {"clean": [(60, 40, 900, 480)], "cluster": [(40, 30, 330, 260)],
             "speck": [(60, 40, 900, 480), (930, 20, 932, 22)]}[kind]
    for x0, y0, x1, y1 in boxes:
        for y in range(y0, y1):
            px[y * lc.W + x0:y * lc.W + x1] = bytes([40]) * (x1 - x0)
    return bytes(px)


def video(box, n=200):
    """n equal raw 320x180 frames with ink in `box`."""
    px = bytearray([238]) * (lc.VIDEO_W * lc.VIDEO_H)
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        px[y * lc.VIDEO_W + x0:y * lc.VIDEO_W + x1] = bytes([40]) * (x1 - x0)
    return bytes(px) * n


class Fake:
    """snapshot writes one placeholder PNG per time; check returns a canned report; ffmpeg returns `kinds[still name]`, or `video` for the video."""

    def __init__(self, kinds=None, report=None, snapshot_code=0, box=(20, 10, 300, 160)):
        self.video = video(box)
        self.cmds, self.kinds, self.snapshot_code = [], kinds or {}, snapshot_code
        self.report = report if report is not None else {"layout": {"findings": []}, "craft": {"findings": []}}

    def __call__(self, cmd, cwd=None, capture=False):
        self.cmds.append(cmd)
        if cmd[0] == "ffmpeg" and "-vf" in cmd:
            return 0, self.video
        if cmd[0] == "ffmpeg":
            return 0, synthetic(self.kinds.get(Path(cmd[cmd.index("-i") + 1]).name, "clean"))
        if "snapshot" in cmd:
            out = Path(cwd) / "eval/stills"
            out.mkdir(parents=True, exist_ok=True)
            for i, t in enumerate(cmd[cmd.index("--at") + 1].split(",")):
                (out / f"frame-{i:02d}-at-{float(t):g}s.png").write_bytes(b"png")
            (out / "contact-sheet.jpg").write_bytes(b"jpg")
            return self.snapshot_code
        return 0, "log line\n" + json.dumps(self.report)


class E2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name)
        voices = [{"frame": f, "duration_s": d, "path": f"voice-in/{f}.wav", "words": []} for f, d in DURATIONS.items()]
        (self.run_dir / "audio_meta.json").write_text(json.dumps({"voices": voices}))
        (self.run_dir / "STORYBOARD.md").write_text(STORYBOARD)
        (self.run_dir / "RUN.md").write_text(RUN_MD)
        (self.run_dir / "renders").mkdir()
        (self.run_dir / "renders/video.mp4").write_bytes(b"mp4")

    def checks(self, fake, run_md=None, probe=lambda v: 20.0):
        if run_md:
            (self.run_dir / "RUN.md").write_text(run_md)
        got = eval_e2e.run_checks(self.run_dir, CASE, fake, fake, probe)
        return {c.name: c for c in got}

    def test_sample_plan_exempts_intro_demo_and_number(self):
        scenes = [("intro", 0.0, 4.0, {"frame": 1}), ("count", 4.0, 6.0, {"frame": 2}),
                  ("demo", 10.0, 4.0, {"frame": 3}), ("flow", 14.0, 6.0, {"frame": 4})]
        plan = eval_e2e.sample_plan(scenes, STORYBOARD)
        self.assertEqual([t for t, _, _ in plan], [float(t) for t in range(0, 20, 2)])
        self.assertEqual({sid for _, sid, exempt in plan if not exempt}, {"flow"})
        self.assertEqual([sid for _, sid, _ in plan][:3], ["intro", "intro", "count"])

    def test_clean_run_passes_everything(self):
        fake = Fake()
        got = self.checks(fake)
        self.assertTrue(all(c.ok for c in got.values()), got)
        self.assertEqual(list(got), ["qc", "cover", "length", "layout_errors", "layout_warnings"])
        snapshot = next(c for c in fake.cmds if "snapshot" in c)
        self.assertNotIn("--keep", snapshot)
        self.assertFalse((self.run_dir / "renders/video.raw.mp4").exists())
        self.assertTrue((self.run_dir / "eval/check.json").is_file())

    def test_category_b_drops_frame_use(self):
        kinds = {"frame-07-at-14s.png": "cluster"}
        a = self.checks(Fake(kinds))
        self.assertIn("frame_use 1", a["layout_warnings"].detail)
        b = self.checks(Fake(kinds), run_md=RUN_MD.replace("category: A", "category: B"))
        self.assertEqual(b["layout_warnings"].detail, "none")

    def test_qc_fail_fails(self):
        got = self.checks(Fake(), run_md=RUN_MD.replace("qc: pass", "qc: fail (black from 1.0s to 2.0s)"))
        self.assertFalse(got["qc"].ok)

    def test_speck_still_fails_layout_errors(self):
        got = self.checks(Fake({"frame-08-at-16s.png": "speck"}))
        self.assertFalse(got["layout_errors"].ok)
        self.assertIn("specks frame-08-at-16s.png", got["layout_errors"].detail)

    def test_exempt_stills_are_not_pixel_checked(self):
        got = self.checks(Fake({"frame-00-at-0s.png": "speck", "frame-03-at-6s.png": "speck"}))
        self.assertTrue(got["layout_errors"].ok)

    def test_hyperframes_layout_error_fails_and_craft_warns(self):
        report = {"layout": {"findings": [{"severity": "error", "code": "text_overlap", "message": "m", "time": 16}]},
                  "craft": {"findings": [{"code": "text_below_floor", "message": "m", "time": 0}]}}
        got = self.checks(Fake(report=report))
        self.assertFalse(got["layout_errors"].ok)
        self.assertTrue(got["layout_warnings"].ok)
        self.assertIn("text_below_floor 1", got["layout_warnings"].detail)

    def test_warnings_never_fail(self):
        fake = Fake({f"frame-{i:02d}-at-{2 * i}s.png": "cluster" for i in range(7, 10)})
        got = self.checks(fake)
        self.assertTrue(got["layout_warnings"].ok)
        self.assertIn("frame_use 3", got["layout_warnings"].detail)
        out = Path(self.tmp.name) / "case.json"
        out.write_text(json.dumps(CASE))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(eval_e2e.main([str(self.run_dir), str(out)], fake, fake, lambda v: 20.0), 0)

    def test_near_empty_moments_are_counted(self):
        got = self.checks(Fake(box=(20, 20, 100, 48)))
        self.assertTrue(got["layout_warnings"].ok)
        self.assertIn("near_empty 1", got["layout_warnings"].detail)

    def test_length_outside_target_fails(self):
        self.assertFalse(self.checks(Fake(), probe=lambda v: 40.0)["length"].ok)

    def test_snapshot_failure_and_missing_files_are_reported_not_raised(self):
        got = self.checks(Fake(snapshot_code=1))
        self.assertFalse(got["layout_errors"].ok)
        self.assertIn("snapshot", got["layout_errors"].detail)
        empty = Path(self.tmp.name) / "none"
        every = eval_e2e.run_checks(empty, CASE, Fake(), Fake(), lambda v: 20.0)
        self.assertFalse(any(c.ok for c in every if c.name != "layout_warnings"))
        self.assertTrue(all(c.detail.startswith("missing ") for c in every if not c.ok))


if __name__ == "__main__":
    unittest.main()
