#!/usr/bin/env python3
"""Checks a finished run folder: QC and cover recorded, MP4 length, and the layout checks on stills taken every 2 s.

    python3 -I eval_e2e.py <run_dir> <case.json> [--json OUT]

Snapshots, stills and the `hyperframes check` report go under <run_dir>/eval/, never into renders/. Same output and
exit rules as eval_stage.py. Standard library only; every external command goes through a runner that tests replace.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adopt_voice  # noqa: E402
import eval_stage  # noqa: E402
import finish  # noqa: E402
import layout_check  # noqa: E402
from eval_stage import Check, Missing  # noqa: E402

STEP_S = 2.0
STILL_INDEX = re.compile(r"^frame-(\d+)-at-")


def sample_plan(scenes, storyboard_md):
    """[(time, scene id, exempt)] every STEP_S from 0 to the end. Exempt: Frame 1, a Demo frame, a `number` shape."""
    cards = adopt_voice.scene_cards(storyboard_md)
    end = scenes[-1][1] + scenes[-1][2] if scenes else 0.0
    plan, t = [], 0.0
    while t < end:
        sid, _, _, voice = next((s for s in scenes if s[1] <= t < s[1] + s[2]), scenes[-1])
        card = cards.get(voice["frame"], {})
        plan.append((t, sid, layout_check.exempt(voice["frame"], card)))
        t += STEP_S
    return plan


def read_md(run, rel):
    f = Path(run) / rel
    if not f.is_file():
        raise Missing(rel)
    return f.read_text()


def qc(run, case):
    values = re.findall(r"^\s*-\s*qc:\s*(.*?)\s*$", read_md(run, "RUN.md"), re.M)
    return bool(values) and values[-1].startswith("pass"), values[-1] if values else "no '- qc:' line in RUN.md"


def cover(run, case):
    m = re.search(r"^\s*-\s*cover:\s*(\d+(?:\.\d+)?\s*s)", read_md(run, "RUN.md"), re.M)
    return bool(m), m.group(1) if m else "no '- cover: <s> s' line in RUN.md"


def video_length(run, case, probe):
    video = Path(run) / "renders/video.mp4"
    if not video.is_file():
        raise Missing("renders/video.mp4")
    seconds = probe(video)
    ok, target = eval_stage.in_target(seconds, case["target"])
    return ok, f"{seconds:.1f} s, target {target}"


def hyperframes_json(text):
    """The JSON object in `hyperframes check --json` output; the runner may have merged log lines around it."""
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON in the hyperframes check output")
    return json.JSONDecoder().raw_decode(text[start:])[0]


def layout_findings(run, runner, gray_runner):
    run = Path(run)
    storyboard = read_md(run, "STORYBOARD.md")
    read_md(run, "audio_meta.json")
    scenes = finish.load_scenes(run)
    plan = sample_plan(scenes, storyboard)
    times = ",".join(f"{t:g}" for t, _, _ in plan)
    (run / "eval").mkdir(exist_ok=True)
    if runner(["npx", "hyperframes", "snapshot", ".", "--at", times, "--no-end", "-o", "eval/stills"], run) != 0:
        raise ValueError("hyperframes snapshot exited non-zero")
    _, text = runner(["npx", "hyperframes", "check", ".", "--json", "--at", times, "--no-cache"], run, capture=True)
    (run / "eval/check.json").write_text(text)
    report = hyperframes_json(text)
    findings = layout_check.hf_findings(report)
    stills = sorted((run / "eval/stills").glob("frame-*.png"))
    if not stills:
        raise ValueError("hyperframes snapshot made no stills in eval/stills")
    items = []
    for still in stills:
        i = int(STILL_INDEX.match(still.name).group(1)) if STILL_INDEX.match(still.name) else -1
        items.append((still, plan[i][2] if 0 <= i < len(plan) else False))
    category = adopt_voice.run_category(run)
    findings += layout_check.scene_findings(items, category, gray_runner)
    cards = adopt_voice.scene_cards(storyboard)
    spans = [(start, d, layout_check.exempt(v["frame"], cards.get(v["frame"], {}))) for _, start, d, v in scenes]
    findings += layout_check.near_empty(run / "renders/video.mp4", spans, category, gray_runner)
    return findings


def run_checks(run, case, runner, gray_runner=layout_check.run_command, probe=finish.probe_length):
    """Never raises: a file a check needs that is missing makes that check fail with `missing <file>`."""
    steps = (("qc", qc), ("cover", cover), ("length", lambda r, c: video_length(r, c, probe)))
    out = []
    for name, fn in steps:
        try:
            ok, detail = fn(run, case)
        except Missing as e:
            ok, detail = False, f"missing {e}"
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {e}"
        out.append(Check(name, "generic", bool(ok), detail))
    try:
        findings = layout_findings(run, runner, gray_runner)
    except Missing as e:
        return out + [Check("layout_errors", "generic", False, f"missing {e}"), Check("layout_warnings", "generic", True, "not run")]
    except Exception as e:
        return out + [Check("layout_errors", "generic", False, f"{type(e).__name__}: {e}"),
                      Check("layout_warnings", "generic", True, "not run")]
    errors = [f for f in findings if f.severity == "error"]
    warnings = Counter(f.check for f in findings if f.severity == "warning")
    return out + [
        Check("layout_errors", "generic", not errors,
              "; ".join(f"{f.check} {f.still}: {f.detail}" for f in errors) or "none"),
        Check("layout_warnings", "generic", True,
              f"{sum(warnings.values())} warning(s): " + ", ".join(f"{k} {v}" for k, v in sorted(warnings.items())) if warnings else "none")]


def main(argv, runner=finish.run_command, gray_runner=layout_check.run_command, probe=finish.probe_length):
    run, case, json_out = eval_stage.read_args(argv, "eval_e2e.py")
    return eval_stage.finish_cli(run, case, run_checks(run, case, runner, gray_runner, probe), json_out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
