"""Tests for layout_check.py on synthetic gray frames: no ffmpeg, no real stills."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import layout_check as lc  # noqa: E402

W, H = lc.W, lc.H


def frame(ground=238):
    return bytearray([ground]) * (W * H)


def rect(px, x0, y0, x1, y1, value=40):
    """Fill x0 <= x < x1, y0 <= y < y1."""
    for y in range(y0, y1):
        px[y * W + x0:y * W + x1] = bytes([value]) * (x1 - x0)


def diagram(px, value=40):
    rect(px, 60, 40, 900, 480, value)


def checks(findings, severity=None):
    return sorted(f.check for f in findings if severity in (None, f.severity))


class Fake:
    """Returns the frame registered for the still's file name; (1, b"") for an unknown one."""

    def __init__(self, frames):
        self.frames = frames

    def __call__(self, cmd, capture=True):
        px = self.frames.get(Path(cmd[cmd.index("-i") + 1]).name)
        return (0, bytes(px)) if px is not None else (1, b"")


def video(kinds):
    """Raw 320x180 frames: "f" a full one, "s" a sparse one (a block on 4% of the frame)."""
    out = bytearray()
    for kind in kinds:
        px = bytearray([238]) * (lc.VIDEO_W * lc.VIDEO_H)
        x1, y1 = (300, 160) if kind == "f" else (100, 48)
        for y in range(20, y1):
            px[y * lc.VIDEO_W + 20:y * lc.VIDEO_W + x1] = bytes([40]) * (x1 - 20)
        out += px
    return bytes(out)


class VideoFake:
    def __init__(self, out, code=0):
        self.out, self.code, self.cmds = out, code, []

    def __call__(self, cmd, capture=True):
        self.cmds.append(cmd)
        return self.code, self.out


class NearEmptyTests(unittest.TestCase):
    def found(self, kinds, scenes=((0.0, 10.0, False),)):
        return lc.near_empty("v.mp4", list(scenes), "A", VideoFake(video(kinds)))

    def test_a_sparse_run_gives_one_finding(self):
        fake = VideoFake(video("ffsssff"))
        got = lc.near_empty("v.mp4", [(0.0, 10.0, False)], "A", fake)
        self.assertEqual(got, [lc.Finding("t=0.2-0.5", "near_empty", "warning",
                                          "content covers as little as 4% of the frame for 0.3 s")])
        self.assertEqual(fake.cmds, [["ffmpeg", "-loglevel", "error", "-i", "v.mp4", "-vf", "fps=10,scale=320:180",
                                      "-f", "rawvideo", "-pix_fmt", "gray", "-"]])

    def test_one_frame_is_too_short_and_a_run_at_the_end_counts(self):
        self.assertEqual(self.found("ffsff"), [])
        self.assertEqual([f.still for f in self.found("ffss")], ["t=0.2-0.4"])

    def test_exempt_and_unlisted_frames_do_not_count(self):
        self.assertEqual(self.found("sssfff", [(0.0, 0.3, True), (0.3, 0.3, False)]), [])
        self.assertEqual(self.found("fffsss", [(0.0, 0.3, False)]), [])

    def test_nothing_to_check_runs_nothing(self):
        fake = VideoFake(video("sss"))
        self.assertEqual(lc.near_empty("v.mp4", [(0.0, 1.0, False)], "B", fake), [])
        self.assertEqual(lc.near_empty("v.mp4", [(0.0, 1.0, True)], "A", fake), [])
        self.assertEqual(lc.near_empty("v.mp4", [], "A", fake), [])
        self.assertEqual(fake.cmds, [])

    def test_a_failing_ffmpeg_raises(self):
        for fake in (VideoFake(video("f"), code=1), VideoFake(b"short")):
            with self.assertRaises(ValueError):
                lc.near_empty("v.mp4", [(0.0, 1.0, False)], "A", fake)


class LayoutCheckTests(unittest.TestCase):
    def test_ground_is_the_border_mode_light_and_dark(self):
        light, dark = frame(238), frame(20)
        diagram(light)
        diagram(dark, 230)
        self.assertEqual(lc.ground(light), 238)
        self.assertEqual(lc.ground(dark), 20)

    def test_full_diagram_passes(self):
        px = frame()
        diagram(px)
        self.assertEqual(lc.check_still(Path("a.png"), px), [])

    def test_dark_ground_passes_too(self):
        px = frame(20)
        diagram(px, 230)
        self.assertEqual(lc.check_still(Path("a.png"), px), [])

    def test_small_top_left_cluster_warns_frame_use(self):
        px = frame()
        rect(px, 40, 30, 330, 260)
        found = lc.check_still(Path("a.png"), px)
        self.assertEqual(checks(found), ["frame_use"])
        self.assertEqual(checks(found, "error"), [])

    def test_title_only_warns_empty_title(self):
        px = frame()
        rect(px, 40, 30, 500, 90)
        self.assertEqual(checks(lc.check_still(Path("a.png"), px)), ["empty_title", "frame_use"])

    def test_progress_bar_is_ignored(self):
        px = frame()
        rect(px, 40, 30, 500, 90)
        rect(px, 0, 525, W, 530)
        self.assertIn("empty_title", checks(lc.check_still(Path("a.png"), px)))

    def test_isolated_speck_is_an_error(self):
        px = frame()
        diagram(px)
        rect(px, 930, 20, 932, 22)
        found = lc.check_still(Path("a.png"), px)
        self.assertEqual(checks(found), ["specks"])
        self.assertEqual(found[0].severity, "error")
        self.assertIn("(1860, 40)", found[0].detail)

    def test_dot_near_content_is_not_a_speck(self):
        px = frame()
        diagram(px)
        rect(px, 905, 200, 907, 202)
        self.assertEqual(lc.check_still(Path("a.png"), px), [])

    def test_textured_ground_warns_instead_of_failing(self):
        px = frame()
        for x in range(100, 900, 40):
            for y in range(50, 480, 45):
                px[y * W + x] = 40
        found = lc.check_still(Path("a.png"), px)
        self.assertEqual(checks(found, "error"), [])
        self.assertEqual(checks(found), ["texture"])

    def test_exempt_frames(self):
        self.assertTrue(lc.exempt(1, {}))
        self.assertTrue(lc.exempt(4, {"demo": True}))
        self.assertTrue(lc.exempt(5, {"shape": "number"}))
        self.assertFalse(lc.exempt(3, {"shape": "steps"}))

    def sparse_stills(self):
        px = frame()
        rect(px, 40, 30, 330, 260)
        runner = Fake({"a.png": px, "b.png": px})
        return [(Path("a.png"), True), (Path("b.png"), False)], runner

    def test_scene_findings_skips_exempt_stills(self):
        items, runner = self.sparse_stills()
        found = lc.scene_findings(items, "A", runner)
        self.assertEqual([(f.still, f.check) for f in found], [("b.png", "frame_use")])

    def test_scene_findings_category_b_has_no_frame_use(self):
        items, runner = self.sparse_stills()
        self.assertEqual(checks(lc.scene_findings(items, "B", runner)), [])

    def test_scene_findings_reports_unreadable_still(self):
        found = lc.scene_findings([(Path("a.png"), False)], "A", lambda cmd, capture=True: (1, b""))
        self.assertEqual([(f.check, f.severity) for f in found], [("read", "error")])

    def test_hf_findings_maps_layout_and_craft(self):
        check = {"layout": {"findings": [{"severity": "error", "code": "text_overlap", "message": "m", "time": 20}]},
                 "craft": {"findings": [{"code": "text_below_floor", "severity": "warning", "message": "m", "time": 0},
                                        {"code": "other", "severity": "warning", "message": "m"}]}}
        found = lc.hf_findings(check)
        self.assertEqual([(f.check, f.severity, f.still) for f in found],
                         [("layout", "error", "t=20"), ("text_below_floor", "warning", "t=0")])

    def test_hf_findings_reports_overlapping_text_as_a_warning(self):
        item = {"code": "content_overlap", "time": 9.75, "selector": "#a", "containerSelector": "#b", "message": "m"}
        check = {"layout": {"findings": [{**item, "severity": "warning"}, {**item, "severity": "info"},
                                         {**item, "severity": "warning", "code": "text_occluded"}]}}
        self.assertEqual(lc.hf_findings(check), [lc.Finding("t=9.75", "content_overlap", "warning", "#a over #b: m")])

    def test_main_exit_codes_and_skip(self):
        clean, dirty = frame(), frame()
        diagram(clean)
        diagram(dirty)
        rect(dirty, 930, 20, 932, 22)
        with tempfile.TemporaryDirectory() as d:
            for n in ("a.png", "b.png"):
                (Path(d) / n).write_bytes(b"png")
            runner = Fake({"a.png": clean, "b.png": dirty})
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(lc.main([d], runner), 1)
                self.assertEqual(lc.main([d, "--skip", "b.png"], runner), 0)
            self.assertIn("error specks b.png:", out.getvalue())
            self.assertIn("layout check: 1 error(s), 0 warning(s)", out.getvalue())

    def test_main_reads_check_json_and_reports_unreadable_stills(self):
        clean = frame()
        diagram(clean)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.png").write_bytes(b"png")
            (Path(d) / "bad.png").write_bytes(b"png")
            report = Path(d) / "check.json"
            report.write_text(json.dumps({"craft": {"findings": [{"code": "dead_stretch", "message": "m", "time": 4}]}}))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = lc.main([d, "--check-json", str(report)], Fake({"a.png": clean}))
        self.assertEqual(code, 1)
        self.assertIn("error read bad.png", out.getvalue())
        self.assertIn("warning dead_stretch t=4: m", out.getvalue())

    def test_gray_pixels_rejects_bad_ffmpeg(self):
        with self.assertRaises(ValueError):
            lc.gray_pixels(Path("a.png"), lambda cmd, capture=True: (1, b""))
        with self.assertRaises(ValueError):
            lc.gray_pixels(Path("a.png"), lambda cmd, capture=True: (0, b"short"))


if __name__ == "__main__":
    unittest.main()
