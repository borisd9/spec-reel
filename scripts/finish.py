#!/usr/bin/env python3
"""Everything after a change, in one command. Stops at the first failing step and names it; a video QC failure
is recorded instead, so the cover and RUN.md still follow, and the exit code is non-zero.

    python3 -I finish.py <project_dir> --review    # about half a minute: adopt, voice check, build, lint, layout check, stills
    python3 -I finish.py <project_dir> --final     # adopt, check, build, lint, render, loudness, QC, cover, RUN.md

--review looks only at the scenes that changed since the last finish run (their voice file or their
compositions/<id>.html, or facts.json for every scene), runs `hyperframes check` at the last half second of
each (overflow, lint, contrast) and writes a still of that moment to review/snapshots/. It repeats that check's
overlapping-text warnings at the end and writes contact sheets of stills every second to review/motion/.
It also makes a small draft (review/draft.mp4) and warns about near-empty moments of the changed scenes.
--final renders renders/video.raw.mp4 once, then makes renders/video.mp4 (loudness
normalized, title cover on frame 0), fills renders/share-copy.txt from renders/share-copy.template.txt when
there is one, and appends the sync, QC and cover lines to RUN.md.
Options: --pause SECONDS (default: RUN.md `pause:`, else 1.0), --target SECONDS|MIN-MAX (default: RUN.md `- target:`).

Standard library only. Every external command goes through `runner`, which tests replace.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import layout_check  # noqa: E402
from adopt_voice import fill_facts, load_facts, progress_bar, run_category, scene_cards  # noqa: E402
from build_index import layout, scene_ids  # noqa: E402

# A CSS blur drops the renderer from fast capture to screenshot capture (about 2x slower). `f.blur(tl, ...)` is
# the scenes' fade helper and is fine: only a blur() with a size is the filter.
BLUR = re.compile(r"(?<![\w.])blur\(\s*(?:\d|var\()")
# A tween callback that changes the page does not run on a seek, so a frame captured by a direct jump differs from
# the sequential one and fast capture's self-check fails (it then re-renders everything the slow way).
CALLBACK = re.compile(r"\bonUpdate\s*:")
# A seek re-runs nothing, so a value drawn at random differs between capture passes. A line that is only a comment is skipped.
RANDOM = re.compile(r"^(?!\s*//).*\bMath\.random\s*\(")
# A WebGL context always makes the renderer fall back to screenshot capture, about 2x slower.
WEBGL = re.compile(r"""getContext\(\s*["'](?:webgl2?|experimental-webgl)["']|\bthree(?:\.module)?(?:\.min)?\.js\b""")
# The parallel router and keeping clipPath wipes on fast capture: timings in references/handoff.md (the Speed note).
# HF_FAST_CAPTURE_INTERVAL_SS=false turns off HyperFrames' whole timeline at-risk check, not only for clipPath, the one
# property measured safe; SCREENSHOT fails the others.
RENDER_ENV = {"HF_DE_PARALLEL_ROUTER": "true", "HF_FAST_CAPTURE_INTERVAL_SS": "false"}
# Fails the other properties that check would have caught, plus the CSS effects that send the whole render to screenshot capture.
SCREENSHOT = re.compile(r"mix-blend-mode\s*:(?!\s*normal)|\bmixBlendMode\s*:|backdrop-filter\s*:(?!\s*none)|\bbackdropFilter\s*:"
                        r"|\bdrop-shadow\("
                        r"|(?<![\w-])(?:maskImage|rotationX|rotationY|rotateX|rotateY|translateZ)\s*:"
                        # bare z and mask only inside a tween call: camera data and the CSS mask shorthand are not slow
                        r"|\.(?:to|from|fromTo|set)\(.*(?<![\w-])(?:z|mask)\s*:")
LINT_RULES = (
    (BLUR, "filter blur() turns fast capture off; use opacity and y instead"),
    (CALLBACK, "onUpdate callbacks are not seek-safe and make fast capture fall back; build the effect from tweens of "
               "elements (see fx.type)"),
    (RANDOM, "Math.random is not seek-safe; use fx.rand(seed)"),
    (WEBGL, "WebGL forces screenshot capture (about 2x slower); draw with Canvas 2D or SVG"),
    (SCREENSHOT, "blend modes, backdrop filters, drop shadows and tweens of mask or 3D properties force screenshot "
                 "capture (slower); use opacity, clipPath or 2D transforms"),
)
STILL_INDEX = re.compile(r"^frame-(\d+)-at-")
STATE_HEAD = "## Finish state"
SYNC_LIMIT_S = 2.0
MOTION_STEP_S = 1.0
OVERLAP_WARNING = re.compile(rf"^\s*⚠\s+(t=\S.*\b{layout_check.OVERLAP}\b.*)$")


def run_command(cmd, cwd, capture=False):
    """Run a render. Prints a bar line each 5% and the other output; returns the exit code, or (code, output) if capture."""
    # Text mode reads HyperFrames' redrawn "\r" bar as lines, and its per-frame @hf-progress JSON is thinned to 5% steps.
    kept, step = [], -1
    with subprocess.Popen(cmd, cwd=cwd, env={**RENDER_ENV, **os.environ}, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1) as proc:
        for line in proc.stdout:
            if capture:
                kept.append(line)
            if line.startswith("@hf-progress "):
                try:
                    pct = int(json.loads(line[len("@hf-progress "):])["pct"])
                except (ValueError, KeyError, TypeError):
                    continue
                if pct // 5 > step:
                    step = pct // 5
                    print(f"render  {progress_bar(pct, 100, percent=True)}", flush=True)
            elif "█" not in line and "░" not in line:
                print(line, end="", flush=True)
    code = proc.returncode
    return (code, "".join(kept)) if capture else code


def probe_length(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       check=True, capture_output=True, text=True)
    return float(r.stdout.strip())


# --- what changed since the last run ---------------------------------------------------------

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16] if Path(path).exists() else ""


def scene_state(p, scenes):
    """{scene id: {wav, html}, "_facts": hash}: what the scenes were made from."""
    state = {sid: {"wav": sha(p / v["path"]), "html": (p / "compositions" / f"{sid}.html").stat().st_mtime_ns}
             for sid, _, _, v in scenes}
    return {**state, "_facts": sha(p / "facts.json")}


def read_state(p):
    m = re.search(rf"^{STATE_HEAD}\nfinish-state: (\{{[^\n]*\}})$", (p / "RUN.md").read_text(), re.M) \
        if (p / "RUN.md").exists() else None
    return json.loads(m.group(1)) if m else {}


def write_state(p, state):
    run_md = p / "RUN.md"
    text = run_md.read_text() if run_md.exists() else ""
    block = f"{STATE_HEAD}\nfinish-state: {json.dumps(state, sort_keys=True)}\n"
    text = re.sub(rf"^{STATE_HEAD}\n.*?(?=^## |\Z)", "", text, flags=re.S | re.M)
    run_md.write_text(text.rstrip("\n") + "\n\n" + block)


def changed_scenes(old, new):
    everything = old.get("_facts") != new["_facts"]
    return [sid for sid in new if sid != "_facts" and (everything or old.get(sid) != new[sid])]


def load_scenes(p):
    meta = json.loads((p / "audio_meta.json").read_text())
    return layout(meta["voices"], scene_ids((p / "STORYBOARD.md").read_text()))


def sample_times(scenes, changed):
    """Seconds into the video of each changed scene's last 0.5 s, when its reveals are done. Earlier samples
    catch elements that have not appeared yet, and the layout check reports those as invisible text."""
    return [round(start + (d - 0.5 if d > 1 else d / 2), 2) for sid, start, d, _ in scenes if sid in changed]


def motion_times(scenes, changed):
    """Seconds into the video every MOTION_STEP_S through each changed scene, at least one per scene."""
    times = []
    for sid, start, d, _ in scenes:
        if sid in changed:
            inside, t = [], start + MOTION_STEP_S / 2
            while t < start + d:
                inside.append(round(t, 2))
                t += MOTION_STEP_S
            times += inside or [round(start + d / 2, 2)]
    return times


def overlap_warnings(text):
    """The text-overlap warnings in `hyperframes check` output; they cover more seconds than the --at samples."""
    return [m.group(1) for line in text.splitlines() if (m := OVERLAP_WARNING.match(line))]


# --- the steps -----------------------------------------------------------------------------------

def fast_capture_problems(files, root):
    """The fast-capture lint messages for `files` (paths shown relative to `root`); missing files are skipped."""
    lines = [(f"{f.relative_to(root)}:{n}", line) for f in files if f.exists()
             for n, line in enumerate(f.read_text().splitlines(), 1)]
    return [f"{message}: " + ", ".join(hits) for pattern, message in LINT_RULES
            if (hits := [where for where, line in lines if pattern.search(line)])]


class Finish:
    def __init__(self, p, runner, probe, pause_s, target, gray_runner=layout_check.run_command):
        self.p, self.run, self.probe, self.pause_s, self.target = p, runner, probe, pause_s, target
        self.gray = gray_runner
        self.old_state = read_state(p)
        self.scenes, self.state, self.qc = None, None, "pass"

    def cmd(self, *argv):
        """A step that runs one command in the project folder; a non-zero exit fails it."""
        return lambda: None if self.run([str(a) for a in argv], self.p) == 0 else f"{argv[0]} exited non-zero"

    def py(self, script, *args):
        return self.cmd(sys.executable, "-I", HERE / script, self.p, *args)

    def hf(self, *args):
        return self.cmd("npx", "hyperframes", *args)

    def lint_fast_capture(self):
        files = [self.p / "index.html", *sorted((self.p / "compositions").glob("*.html"))]
        return "; ".join(fast_capture_problems(files, self.p)) or None

    def load(self):
        self.scenes = load_scenes(self.p)
        self.state = scene_state(self.p, self.scenes)

    def review_scenes(self):
        self.load()
        changed = changed_scenes(self.old_state, self.state)
        if not changed:
            print("no scene changed since the last finish run: nothing to look at")
            return None
        print("changed: " + ", ".join(changed))
        at = sample_times(self.scenes, changed)
        print("looking at: " + ", ".join(f"{sid} {t} s" for sid, t in zip(changed, at)))
        times = ",".join(map(str, at))
        code, report = self.run(["npx", "hyperframes", "check", ".", "--at", times], self.p, capture=True)
        if code != 0:
            return "layout check failed (overflow or lint): npx exited non-zero"
        started = time.time()
        error = self.hf("snapshot", ".", "--at", times, "--no-end", "-o", "review/snapshots")()
        if error:
            return error
        print("stills: " + str(self.p / "review/snapshots"))
        self.motion_stills(changed)
        self.near_empty(changed)
        for line in overlap_warnings(report):  # repeated here: in the check's own output they are easy to miss
            print(f"warning {line}")
        return self.pixel_checks([(s[0], s[3]["frame"]) for s in self.scenes if s[0] in changed], started)

    def motion_stills(self, changed):
        """Stills from the middle of each changed scene, to look at. Never fails the step."""
        times = ",".join(map(str, motion_times(self.scenes, changed)))
        error = self.hf("snapshot", ".", "--at", times, "--no-end", "-o", "review/motion")()
        if error:
            print(f"warning: no mid-scene stills ({error})")
        else:
            print(f"mid-scene stills: {self.p / 'review/motion'} (look at the contact sheets)")

    def near_empty(self, changed):
        """Warns about nearly empty moments of the changed scenes, from a small draft. Never fails the step."""
        cards = scene_cards((self.p / "STORYBOARD.md").read_text())
        scenes = [(start, d, layout_check.exempt(v["frame"], cards.get(v["frame"], {})))
                  for sid, start, d, v in self.scenes if sid in changed]
        category = run_category(self.p)
        if category == "B" or all(is_exempt for _, _, is_exempt in scenes):
            return
        try:
            error = self.hf("render", ".", "--fps", str(layout_check.VIDEO_FPS), "--quality", "draft", "--quiet",
                            "-o", "review/draft.mp4")()
            findings = [] if error else layout_check.near_empty(self.p / "review/draft.mp4", scenes, category, self.gray)
        except (OSError, ValueError) as e:
            error = str(e)
        if error:
            print(f"warning: near-empty moments not checked ({error})")
            return
        for f in findings:
            print(f"{f.severity} {f.check} {f.still}: {f.detail}")

    def new_still(self, i, started):
        """The newest still of this run for sample i; an older run's still with the same index is not one."""
        found = [f for f in (self.p / "review/snapshots").glob("frame-*.png")
                 if (m := STILL_INDEX.match(f.name)) and int(m.group(1)) == i and f.stat().st_mtime >= started]
        return max(found, key=lambda f: f.stat().st_mtime, default=None)

    def pixel_checks(self, changed_frames, started):
        cards = scene_cards((self.p / "STORYBOARD.md").read_text())
        items = []
        for i, (sid, frame) in enumerate(changed_frames):
            still = self.new_still(i, started)
            if still is None:
                print(f"warning: no still for {sid}")
                continue
            items.append((still, layout_check.exempt(frame, cards.get(frame, {}))))
        findings = layout_check.scene_findings(items, run_category(self.p), self.gray)
        for f in findings:
            print(f"{f.severity} {f.check} {f.still}: {f.detail}")
        n = sum(f.severity == "error" for f in findings)
        return f"{n} layout error(s) in the stills (specks or an unreadable still)" if n else None

    def remember(self):
        self.load()
        write_state(self.p, self.state)

    def normalize(self):
        shutil.copy(self.p / "renders/video.raw.mp4", self.p / "renders/video.mp4")
        return self.py("qc_video.py", "--normalize")()

    def video_qc(self):
        """Records, never stops: a video off its target length is still a video, so the cover and RUN.md follow."""
        if self.py("qc_video.py", "--check", self.target)():
            self.qc = "fail (qc_video.py listed the problems above)"
        return None

    def cover(self):
        """The intro title on frame 0 (handoff.md: a moment about 60% through frame 1's voice)."""
        video, jpg, out = (self.p / "renders" / n for n in ("video.mp4", "cover.jpg", "video.cover.mp4"))
        t = round(self.scenes[0][2] * 0.6, 2)
        before = self.probe(video)
        steps = [("ffmpeg", "-y", "-loglevel", "error", "-ss", t, "-i", video, "-frames:v", 1, "-q:v", 2, jpg),
                 ("ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", jpg, "-filter_complex",
                  "[0:v][1:v]overlay=0:0:enable='eq(n,0)'[v]", "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
                  "-crf", 18, "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out)]
        for step in steps:
            if self.run([str(a) for a in step], self.p) != 0:
                return "ffmpeg exited non-zero"
        out.replace(video)
        after = self.probe(video)
        self.cover_s = t
        return None if abs(after - before) < 0.2 else f"the cover changed the length: {before:.3f} s -> {after:.3f} s"

    def caption(self):
        """renders/share-copy.txt from renders/share-copy.template.txt, when the run has one: its {{facts}} follow facts.json."""
        template = self.p / "renders/share-copy.template.txt"
        if template.exists():
            (self.p / "renders/share-copy.txt").write_text(fill_facts(template.read_text(), load_facts(self.p)))

    def record(self):
        voice = sum(s[2] for s in self.scenes)
        mp4 = self.probe(self.p / "renders/video.mp4")
        diff = abs(mp4 - voice)
        note = f"  (above {SYNC_LIMIT_S:g} s: report it before calling the run done)" if diff > SYNC_LIMIT_S else ""
        with (self.p / "RUN.md").open("a") as f:
            f.write(f"\n## Final render {time.strftime('%Y-%m-%d %H:%M')}\n"
                    f"- sync: voice total {voice:.3f} s, MP4 {mp4:.3f} s, difference {diff:.3f} s{note}\n"
                    f"- qc: {self.qc}\n- cover: {self.cover_s} s\n- video: renders/video.mp4\n")
        write_state(self.p, self.state)
        print(f"video: {self.p / 'renders/video.mp4'}  ({mp4:.1f} s, sync difference {diff:.3f} s)")
        return None

    def steps(self, mode):
        common = [("adopt", self.py("adopt_voice.py", "--pause", self.pause_s)),
                  ("voice check", self.py("adopt_voice.py", "--check")),
                  ("build index.html", self.py("build_index.py")),
                  ("fast-capture lint", self.lint_fast_capture)]
        if mode == "--review":
            return common + [("layout check and stills", self.review_scenes), ("remember", self.remember)]
        return common + [
            ("load scenes", self.load),
            ("render", self.hf("render", ".", "-o", "renders/video.raw.mp4")),
            ("loudness", self.normalize),
            ("video qc", self.video_qc),
            ("cover", self.cover),
            ("caption", self.caption),
            ("RUN.md", self.record),
        ]


def run_target(p):
    m = re.search(r"^\s*-\s*target\s*:\s*(\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?)", (p / "RUN.md").read_text(), re.M) \
        if (p / "RUN.md").exists() else None
    return m.group(1) if m else None


def run_pause(p):
    m = re.search(r"^\s*-?\s*pause\s*:\s*(\d+(?:\.\d+)?)", (p / "RUN.md").read_text(), re.M) \
        if (p / "RUN.md").exists() else None
    return m.group(1) if m else "1.0"


def main(argv, runner=run_command, probe=probe_length, gray_runner=layout_check.run_command):
    args = list(argv)
    opts = {}
    for flag in ("--pause", "--target"):
        if flag in args:
            i = args.index(flag)
            opts[flag] = args[i + 1] if i + 1 < len(args) else ""
            del args[i:i + 2]
    modes = [a for a in args if a in ("--review", "--final")]
    rest = [a for a in args if a not in modes]
    if len(modes) != 1 or len(rest) != 1 or "" in opts.values():
        print("usage: finish.py <project_dir> --review|--final [--pause SECONDS] [--target SECONDS|MIN-MAX]",
              file=sys.stderr)
        return 1
    p = Path(rest[0])
    target = opts.get("--target") or run_target(p)
    if modes[0] == "--final" and not target:
        print("finish: no target length: pass --target SECONDS (or MIN-MAX), or put '- target: ...' under Answers in RUN.md",
              file=sys.stderr)
        return 1
    f = Finish(p, runner, probe, opts.get("--pause") or run_pause(p), target, gray_runner)
    total = time.monotonic()
    for n, (name, step) in enumerate(f.steps(modes[0]), 1):
        print(f"[{n}] {name}", flush=True)
        started = time.monotonic()
        try:
            error = step()
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as e:
            error = f"{type(e).__name__}: {e}"
        print(f"    {name}: {time.monotonic() - started:.1f} s", flush=True)
        if error:
            print(f"finish: step '{name}' failed: {error}", file=sys.stderr)
            return 1
    print(f"finish {modes[0][2:]}: done in {time.monotonic() - total:.1f} s")
    if f.qc != "pass":
        print("finish: the video is made, but video qc failed; RUN.md records it", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
