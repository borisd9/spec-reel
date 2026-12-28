"""Tests for finish.py with a fake runner: no hyperframes, no ffmpeg, no render."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import finish  # noqa: E402
import layout_check  # noqa: E402

STORYBOARD = """## Frame 1 — Intro
- src: compositions/intro.html
## Frame 2 — Feed
- src: compositions/feed.html
"""


class Fake:
    """Records every command; `fail` is a substring of a command line that returns 1; files appear as ffmpeg/render make them."""

    def __init__(self, fail=None, report=""):
        self.cmds, self.fail, self.report = [], fail, report

    def __call__(self, cmd, cwd, capture=False):
        line = " ".join(cmd)
        self.cmds.append(line)
        if self.fail and self.fail in line:
            return (1, self.report) if capture else 1
        cwd = Path(cwd)
        if "render" in cmd:
            (cwd / "renders").mkdir(exist_ok=True)
            (cwd / "renders/video.raw.mp4").write_text("raw")
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_text("out")
        return (0, self.report) if capture else 0

    def names(self):
        return [c.split(" -I ")[1].split(" ")[0].rsplit("/", 1)[-1] if " -I " in c else c.split(" ")[2] for c in self.cmds]


class SnapshotFake(Fake):
    """Also writes one still per --at time, named as hyperframes names them, unless `write` is False."""

    def __init__(self, write=True, **kw):
        super().__init__(**kw)
        self.write = write

    def __call__(self, cmd, cwd, capture=False):
        code = super().__call__(cmd, cwd, capture)
        if "snapshot" in cmd and self.write:
            out = Path(cwd) / cmd[cmd.index("-o") + 1]
            out.mkdir(parents=True, exist_ok=True)
            for i, t in enumerate(cmd[cmd.index("--at") + 1].split(",")):
                (out / f"frame-{i:02d}-at-{t}s.png").write_bytes(b"png")
        return code


# from a real run's review.log
CHECK_OUTPUT = """Layout
  ⚠ t=9.746, 10.121s content_overlap #oldway-t3 > span:nth-of-type(1) inside #oldway-t0 > span:nth-of-type(1) "wrong price" — Two text blocks overlap and may render unreadable.
  ℹ t=9.746s content_overlap #oldway-t1 > span:nth-of-type(1) inside #oldway-t2 > span:nth-of-type(1) "wrong price" — Two text blocks overlap and may render unreadable.
"""


class Gray:
    """A gray-buffer runner for layout_check: returns `px` for a still and counts those calls; `video` for a video."""

    def __init__(self, px, video=None):
        self.px, self.calls = px, 0
        self.video = video_frames((20, 10, 300, 160)) if video is None else video

    def __call__(self, cmd, capture=True):
        if "-vf" in cmd:
            return 0, self.video
        self.calls += 1
        return 0, bytes(self.px)


def gray_frame(ink=None):
    W, H = layout_check.W, layout_check.H
    px = bytearray([238]) * (W * H)
    for x0, y0, x1, y1 in ink or ():
        for y in range(y0, y1):
            px[y * W + x0:y * W + x1] = bytes([40]) * (x1 - x0)
    return px


def video_frames(box, n=200):
    """n equal raw frames of a draft video, with ink in `box`."""
    W, H = layout_check.VIDEO_W, layout_check.VIDEO_H
    px = bytearray([238]) * (W * H)
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        px[y * W + x0:y * W + x1] = bytes([40]) * (x1 - x0)
    return bytes(px) * n


FULL = (60, 40, 900, 480)
SPECK = (930, 20, 932, 22)


RENDER_SCRIPT = "\n".join(["hello", '@hf-progress {"pct": 1}', '@hf-progress {"pct": 3}', '@hf-progress {"pct": 26}',
                           "  ████░░░░  25%  Starting frame capture", '@hf-progress {"pct": 100}',
                           "@hf-progress not json", "bye"])


class RunCommandTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)

    def test_run_command_prints_a_render_bar_every_five_percent(self):
        out = io.StringIO()
        script = f"print({RENDER_SCRIPT!r})"
        with contextlib.redirect_stdout(out):
            code, output = finish.run_command([sys.executable, "-c", script], self._td.name, capture=True)
        shown = out.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual([line for line in shown.splitlines() if line.startswith("render  ")],
                         [f"render  {finish.progress_bar(n, 100, percent=True)}" for n in (1, 26, 100)])
        self.assertIn("hello", shown)
        self.assertIn("bye", shown)
        self.assertNotIn("@hf-progress", shown)
        self.assertNotIn("Starting frame capture", shown)
        for line in RENDER_SCRIPT.splitlines():
            self.assertIn(line, output)

    def test_run_command_returns_the_exit_code_without_capture(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(finish.run_command([sys.executable, "-c", "import sys; sys.exit(3)"], self._td.name), 3)

    def test_run_command_survives_a_non_utf8_byte(self):
        cmd = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'bad \\xff byte\\n')"]
        with contextlib.redirect_stdout(io.StringIO()):
            code, output = finish.run_command(cmd, self._td.name, capture=True)
        self.assertEqual(code, 0)
        self.assertIn("bad \ufffd byte", output)


class FinishTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.p = Path(self._td.name)
        (self.p / "compositions").mkdir()
        (self.p / "assets/voice").mkdir(parents=True)
        (self.p / "STORYBOARD.md").write_text(STORYBOARD)
        (self.p / "RUN.md").write_text("# Run\n\n## Answers\n- target: 60-90\n- pause: 1.5s\n")
        voices = []
        for frame, name in ((1, "intro"), (2, "feed")):
            (self.p / f"assets/voice/{frame:02d}.wav").write_text(f"voice {frame}")
            (self.p / f"compositions/{name}.html").write_text("<template></template>")
            voices.append({"frame": frame, "path": f"assets/voice/{frame:02d}.wav", "duration_s": 10.0, "words": []})
        (self.p / "audio_meta.json").write_text(json.dumps({"voices": voices}))

    def run_finish(self, *args, fake=None, probe=lambda _: 20.0, gray=None):
        fake = fake or Fake()
        err, out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = finish.main([str(self.p), *args], runner=fake, probe=probe,
                               gray_runner=gray or Gray(gray_frame([FULL])))
        return code, out.getvalue(), err.getvalue(), fake

    def test_review_runs_the_steps_in_order_on_every_scene_the_first_time(self):
        code, out, err, fake = self.run_finish("--review")
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.names(), ["adopt_voice.py", "adopt_voice.py", "build_index.py", "check", "snapshot",
                                        "snapshot", "render"])
        self.assertIn("render . --fps 10 --quality draft --quiet -o review/draft.mp4", fake.cmds[6])
        self.assertNotIn("near_empty", out)
        self.assertIn("--pause 1.5", fake.cmds[0])
        self.assertIn("--check", fake.cmds[1])
        self.assertIn("--at 9.5,19.5 --no-end", fake.cmds[4])
        self.assertIn("changed: intro, feed", out)

    def test_motion_times_cover_the_whole_scene(self):
        scenes = [("a", 0.0, 1.2, {}), ("b", 1.2, 0.2, {})]
        self.assertEqual(finish.motion_times(scenes, ["a"]), [0.5])
        self.assertEqual(finish.motion_times(scenes, ["b"]), [1.3])

    def test_review_takes_stills_of_the_middle_of_changed_scenes(self):
        code, _, err, fake = self.run_finish("--review")
        self.assertEqual(code, 0, err)
        for part in ("--at 0.5,1.5,", "-o review/motion"):
            self.assertIn(part, fake.cmds[5])

    def test_review_repeats_the_overlap_warnings_of_the_check(self):
        self.assertEqual(len(finish.overlap_warnings(CHECK_OUTPUT)), 1)
        code, out, err, _ = self.run_finish("--review", fake=Fake(report=CHECK_OUTPUT))
        self.assertEqual(code, 0, err)
        warning = "warning t=9.746, 10.121s content_overlap #oldway-t3"
        self.assertEqual(len([line for line in out.splitlines() if line.startswith(warning)]), 1, out)

    def test_review_goes_on_when_the_motion_stills_fail(self):
        code, out, err, _ = self.run_finish("--review", fake=Fake(fail="review/motion"))
        self.assertEqual(code, 0, err)
        self.assertIn("warning: no mid-scene stills", out)

    def test_review_warns_on_near_empty_moments(self):
        gray = Gray(gray_frame([FULL]), video=video_frames((20, 20, 100, 48)))
        code, out, err, _ = self.run_finish("--review", gray=gray)
        self.assertEqual(code, 0, err)
        self.assertIn("warning near_empty t=10.0-20.0: content covers as little as", out)

    def test_review_goes_on_when_the_draft_render_fails(self):
        code, out, err, _ = self.run_finish("--review", fake=Fake(fail="review/draft.mp4"))
        self.assertEqual(code, 0, err)
        self.assertIn("warning: near-empty moments not checked (npx exited non-zero)", out)
        (self.p / "compositions/feed.html").write_text("<template>edited</template>")
        code, out, err, _ = self.run_finish("--review", gray=Gray(gray_frame([FULL]), video=b""))
        self.assertEqual(code, 0, err)
        self.assertIn("warning: near-empty moments not checked", out)

    def test_review_warns_on_a_sparse_scene(self):
        gray = Gray(gray_frame([(40, 30, 330, 260)]))
        code, out, err, _ = self.run_finish("--review", fake=SnapshotFake(), gray=gray)
        self.assertEqual(code, 0, err)
        self.assertIn("warning frame_use frame-01-at-19.5s.png", out)
        self.assertNotIn("frame-00", out)

    def test_review_fails_on_specks(self):
        gray = Gray(gray_frame([FULL, SPECK]))
        code, out, err, _ = self.run_finish("--review", fake=SnapshotFake(), gray=gray)
        self.assertEqual(code, 1)
        self.assertIn("step 'layout check and stills' failed", err)
        self.assertIn("layout error", err)
        self.assertIn("error specks frame-01-at-19.5s.png", out)

    def test_review_skips_the_intro_still(self):
        self.run_finish("--review", fake=SnapshotFake())
        (self.p / "compositions/intro.html").write_text("<template>edited</template>")
        gray = Gray(gray_frame([FULL, SPECK]))
        code, _, err, fake = self.run_finish("--review", fake=SnapshotFake(), gray=gray)
        self.assertEqual(code, 0, err)
        self.assertEqual(gray.calls, 0)
        self.assertFalse(any(" render " in c for c in fake.cmds), fake.cmds)

    def test_review_ignores_old_stills(self):
        snaps = self.p / "review/snapshots"
        snaps.mkdir(parents=True)
        stale = snaps / "frame-00-at-99s.png"
        stale.write_bytes(b"png")
        old = time.time() - 3600
        os.utime(stale, (old, old))
        gray = Gray(gray_frame([FULL, SPECK]))
        code, out, err, _ = self.run_finish("--review", fake=SnapshotFake(write=False), gray=gray)
        self.assertEqual(code, 0, err)
        self.assertIn("warning: no still for intro", out)
        self.assertIn("warning: no still for feed", out)
        self.assertEqual(gray.calls, 0)

    def test_review_looks_only_at_what_changed_since_the_last_run(self):
        self.run_finish("--review")
        code, out, _, fake = self.run_finish("--review")
        self.assertEqual(code, 0)
        self.assertEqual(len(fake.cmds), 3)  # adopt, voice check, build: nothing to look at
        self.assertIn("no scene changed", out)
        (self.p / "assets/voice/02.wav").write_text("a new take")
        _, out, _, fake = self.run_finish("--review")
        self.assertIn("changed: feed", out)
        self.assertIn("--at 19.5 --no-end", fake.cmds[4])
        self.assertTrue(fake.cmds[5].split("--at ")[1].startswith("10.5,"), fake.cmds[5])
        (self.p / "compositions/intro.html").write_text("<template>edited</template>")
        _, out, _, fake = self.run_finish("--review")
        self.assertIn("changed: intro", out)
        self.assertNotIn("feed", out.split("changed:")[1].split("\n")[0])

    def test_facts_change_marks_every_scene(self):
        self.run_finish("--review")
        (self.p / "facts.json").write_text('{"ticket": "T-2"}')
        self.assertIn("changed: intro, feed", self.run_finish("--review")[1])

    def test_a_failing_step_stops_the_run_and_is_named(self):
        code, _, err, fake = self.run_finish("--review", fake=Fake(fail="--check"))
        self.assertEqual(code, 1)
        self.assertIn("step 'voice check' failed", err)
        self.assertEqual(len(fake.cmds), 2)  # nothing after the failed step

    def test_a_failing_layout_check_stops_before_the_stills_and_forgets_nothing(self):
        code, _, err, fake = self.run_finish("--review", fake=Fake(fail="hyperframes check"))
        self.assertEqual(code, 1)
        self.assertIn("layout check failed (overflow or lint): npx exited non-zero", err)
        self.assertFalse(any("snapshot" in c for c in fake.cmds))
        self.assertEqual(finish.read_state(self.p), {})  # the next run looks at everything again

    def test_fast_capture_problems_names_file_and_line(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.html").write_text("ok\nfilter: blur(4px)\n")
            (root / "b.html").write_text("tl.to(x, { onUpdate: () => {} })\n")
            problems = finish.fast_capture_problems([root / "a.html", root / "b.html", root / "gone.html"], root)
            self.assertEqual(len(problems), 2)
            self.assertIn("a.html:2", problems[0])
            self.assertIn("b.html:1", problems[1])
            self.assertEqual(finish.fast_capture_problems([root / "gone.html"], root), [])

    def test_blur_lint_fails_a_filter_and_allows_the_fade_helper(self):
        (self.p / "compositions/feed.html").write_text('f.blur(tl, "#a", 0.1);\ntl.to("#a", { filter: "blur(8px)" });')
        code, _, err, fake = self.run_finish("--review")
        self.assertEqual(code, 1)
        self.assertIn("step 'fast-capture lint' failed", err)
        self.assertIn("compositions/feed.html:2", err)
        self.assertNotIn("feed.html:1", err)
        self.assertEqual(len(fake.cmds), 3)

    def test_lint_fails_a_tween_callback_that_edits_the_page(self):
        (self.p / "compositions/feed.html").write_text("tl.fromTo(st, { n: 0 }, { n: 9, onUpdate: () => { el.textContent = 'x'; } });")
        code, _, err, _ = self.run_finish("--review")
        self.assertEqual(code, 1)
        self.assertIn("onUpdate callbacks are not seek-safe", err)
        self.assertIn("compositions/feed.html:1", err)

    def test_lint_fails_unseeded_random(self):
        (self.p / "compositions/feed.html").write_text("// no Math.random() here\nconst r = Math.random();")
        code, _, err, _ = self.run_finish("--review")
        self.assertEqual(code, 1)
        self.assertIn("Math.random is not seek-safe", err)
        self.assertIn("compositions/feed.html:2", err)
        self.assertNotIn("feed.html:1", err)

    def test_lint_fails_webgl(self):
        (self.p / "compositions/feed.html").write_text(
            'const g = c.getContext("2d");\nconst w = c.getContext("webgl2");\n'
            'import * as T from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";')
        code, _, err, _ = self.run_finish("--review")
        self.assertEqual(code, 1)
        self.assertIn("WebGL forces screenshot capture", err)
        self.assertIn("compositions/feed.html:2", err)
        self.assertIn("compositions/feed.html:3", err)
        self.assertNotIn("feed.html:1", err)

    def test_lint_fails_screenshot_only_effects(self):
        (self.p / "compositions/feed.html").write_text(
            ".a { mix-blend-mode: normal; z-index: 2; mask-image: radial-gradient(#000, transparent); "
            "-webkit-mask-image: none; }\n"
            'tl.fromTo(".b", { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0 0 0)" }, 0);\n'
            ".c { mix-blend-mode: multiply; }\n"
            'tl.to(".d", { rotationX: 30 }, 0);\n'
            'tl.to(".e", { maskImage: "none" }, 0);\n'
            "const shots = [{x: 960, y: 540, z: 1.4}]; .g { mask: radial-gradient(#000, transparent); }\n"
            'tl.to(".h", { backdropFilter: "blur(8px)" }, 0);\n'
            'tl.to(".i", { z: 100 }, 0); tl.fromTo(".j", { mask: "none" }, { mask: "x" }, 0);')
        code, _, err, _ = self.run_finish("--review")
        self.assertEqual(code, 1)
        self.assertIn("blend modes, backdrop filters, drop shadows and tweens of mask or 3D properties force "
                      "screenshot capture", err)
        for n in (3, 4, 5, 7, 8):
            self.assertIn(f"feed.html:{n}", err)
        self.assertNotIn("feed.html:1", err)
        self.assertNotIn("feed.html:2", err)
        self.assertNotIn("feed.html:6", err)

    def test_render_env_reaches_the_render(self):
        check = ("import os, sys; sys.exit(0 if os.environ.get('HF_DE_PARALLEL_ROUTER') == 'true'"
                 " and os.environ.get('HF_FAST_CAPTURE_INTERVAL_SS') == 'false' else 1)")
        self.assertEqual(finish.run_command([sys.executable, "-c", check], self.p), 0)

    def test_blur_lint_catches_css_filters_in_index_html(self):
        (self.p / "index.html").write_text("<style>.x { backdrop-filter: blur(var(--r)); }</style>")
        self.assertEqual(self.run_finish("--review")[0], 1)

    def test_final_renders_once_normalizes_checks_and_records(self):
        code, out, err, fake = self.run_finish("--final")
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.names()[:4], ["adopt_voice.py", "adopt_voice.py", "build_index.py", "render"])
        self.assertIn("render . -o renders/video.raw.mp4", fake.cmds[3])
        self.assertIn("qc_video.py", fake.cmds[4])
        self.assertIn("--normalize", fake.cmds[4])
        self.assertIn("--check 60-90", fake.cmds[5])
        self.assertTrue(all(c.startswith("ffmpeg") for c in fake.cmds[6:]))
        self.assertIn("-ss 6.0", fake.cmds[6])  # 60% of frame 1's 10 s
        self.assertTrue((self.p / "renders/video.mp4").exists())
        self.assertFalse((self.p / "renders/video.cover.mp4").exists())
        run_md = (self.p / "RUN.md").read_text()
        self.assertIn("- sync: voice total 20.000 s, MP4 20.000 s, difference 0.000 s", run_md)
        self.assertIn("- qc: pass", run_md)
        self.assertIn("- cover: 6.0 s", run_md)
        self.assertEqual(sorted(finish.read_state(self.p)), ["_facts", "feed", "intro"])
        self.assertIn("done in", out)

    def test_final_fills_the_caption_from_facts(self):
        (self.p / "facts.json").write_text('{"ticket": "T-2"}')
        (self.p / "renders").mkdir()
        (self.p / "renders/share-copy.template.txt").write_text("Ticket {{ticket}} lands next week.")
        self.assertEqual(self.run_finish("--final")[0], 0)
        self.assertEqual((self.p / "renders/share-copy.txt").read_text(), "Ticket T-2 lands next week.")

    def test_a_qc_failure_is_recorded_and_the_cover_still_goes_on(self):
        code, _, err, fake = self.run_finish("--final", fake=Fake(fail="--check 60-90"))
        self.assertEqual(code, 1)
        self.assertIn("video qc failed", err)
        self.assertTrue(any(c.startswith("ffmpeg") for c in fake.cmds))
        self.assertTrue((self.p / "renders/video.mp4").exists())
        run_md = (self.p / "RUN.md").read_text()
        self.assertIn("- qc: fail", run_md)
        self.assertIn("- cover: 6.0 s", run_md)

    def test_final_stops_before_rendering_when_the_build_fails(self):
        code, _, err, fake = self.run_finish("--final", fake=Fake(fail="build_index.py"))
        self.assertEqual(code, 1)
        self.assertIn("step 'build index.html' failed", err)
        self.assertFalse(any("render" in c for c in fake.cmds))

    def test_final_reports_a_sync_difference_above_two_seconds(self):
        self.run_finish("--final", probe=lambda f: 25.0)
        self.assertIn("report it before calling the run done", (self.p / "RUN.md").read_text())

    def test_final_needs_a_target_length(self):
        (self.p / "RUN.md").write_text("# Run\n")
        code, _, err, fake = self.run_finish("--final")
        self.assertEqual(code, 1)
        self.assertIn("--target", err)
        self.assertEqual(fake.cmds, [])
        self.assertEqual(self.run_finish("--final", "--target", "75")[0], 0)

    def test_usage(self):
        for bad in ([], ["--review", "--final"], ["--pause"], ["--pause", ""]):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(finish.main([str(self.p), *bad], runner=Fake()), 1)
            self.assertIn("usage: finish.py", err.getvalue())


if __name__ == "__main__":
    unittest.main()
