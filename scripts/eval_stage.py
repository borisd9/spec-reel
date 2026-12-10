#!/usr/bin/env python3
"""Checks a run folder that stopped after gate 2 (`--yolo --stop-after script`): gate order, the script rules, length,
tense, `[NEED: ...]` points, discussion turns, and the engagement traits that PR 3 of the quality round targets.

    python3 -I eval_stage.py <run_dir> <case.json> [--json OUT]

Prints `PASS|FAIL <group> <name>: <detail>` per check. Exit 0 when every `generic` check passes; `engagement` checks
measure the script rules that are not in the skill yet and never set the exit code. Standard library only.
"""
import argparse
import contextlib
import io
import json
import re
import sys
from collections import namedtuple
from functools import cached_property
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adopt_voice  # noqa: E402
import finish  # noqa: E402

Check = namedtuple("Check", "name group ok detail")
ANNOUNCE = re.compile(r"(?i)\b(this is a|this video|quick tour|deep dive)\b")
WORDS_PER_MINUTE = 150
SINGLE_TARGET_TOLERANCE = 0.12
DIGEST = "capture/extracted/visible-text.txt"
LABEL = re.compile(r"^#{2,3}\s+Line\s+\d+\s+\W+\s*(.*?)\s*\(Frame\s+(\d+)\)\s*$", re.I)
DELIVERY = re.compile(r"^\*\*Delivery:\*\*\s*(.*?)\s*$", re.I)
FUTURE = re.compile(r"(?i)\b(?:will|is being|are being)\b")
EXAMPLE = re.compile(r"^\s*(?:[-*]\s+)?Example:\s*(.+?)\s*$", re.M)


class Missing(Exception):
    """A file a check needs is not in the run folder."""


def in_target(seconds, target):
    """`A-B` is a range; a single number allows plus or minus 12%. -> (ok, text of the target)."""
    text = str(target)
    low, _, high = text.partition("-")
    low, high = float(low), float(high or low)
    if not high > low:
        low, high = low * (1 - SINGLE_TARGET_TOLERANCE), high * (1 + SINGLE_TARGET_TOLERANCE)
    return low <= seconds <= high, text


def parse_lines(md):
    """user_script.txt -> [{frame, label, delivery, text}] in order; a discussion line's text is its turns joined."""
    texts = dict(adopt_voice.parse_script(md))
    lines = []
    for raw in md.splitlines():
        if m := LABEL.match(raw):
            lines.append({"frame": int(m.group(2)), "label": m.group(1), "delivery": "", "text": ""})
        elif (d := DELIVERY.match(raw)) and lines:
            lines[-1]["delivery"] = d.group(1)
    for line in lines:
        line["text"] = texts.get(line["frame"], "")
    return lines


class Run:
    def __init__(self, run, case):
        self.run, self.case = Path(run), case

    def read(self, rel):
        f = self.run / rel
        if not f.is_file():
            raise Missing(rel)
        return f.read_text()

    @cached_property
    def script(self):
        return self.read("user_script.txt")

    @cached_property
    def lines(self):
        lines = parse_lines(self.script)
        if not lines:
            raise ValueError("user_script.txt has no '## Line N — <label> (Frame N)' heading")
        return lines

    @property
    def body(self):
        return self.lines[1:]


# --- generic checks ------------------------------------------------------------------------

def has_gate(md, n, name):
    return re.search(rf"^\W*gate {n} \({name}\):", md, re.M | re.I)


def gate_order(r):
    md = r.read("RUN.md")
    stage = re.search(r"^stage:\s*(\w+)", md, re.M)
    problems = [f"no gate {n} ({name}) line" for n, name in ((1, "digest"), (2, "script")) if not has_gate(md, n, name)]
    if has_gate(md, 3, "look"):
        problems.append("a gate 3 (look) line is recorded: the run went past gate 2")
    if not stage or stage.group(1) != "script":
        problems.append(f"stage is {stage.group(1) if stage else 'missing'}, not script")
    return not problems, "; ".join(problems) or "gates 1 and 2 recorded, stage script"


def script_check(r):
    r.script  # raises Missing before check_script would print its own message
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = adopt_voice.check_script(r.run)
    return code == 0, out.getvalue().strip().replace("\n", "; ") or "passes"


def length(r):
    seconds = estimate_seconds(r)
    ok, target = in_target(seconds, r.case["target"])
    return ok, f"about {seconds:.0f} s, target {target}"


def estimate_seconds(r):
    words = sum(adopt_voice.spoken_word_count(line["text"]) for line in r.lines)
    pause = float(finish.run_pause(r.run))
    turns = adopt_voice.parse_turns(r.script)
    gaps = sum(len(t) - 1 for t in turns.values()) * adopt_voice.TURN_GAP_S
    return words / WORDS_PER_MINUTE * 60 + pause * (len(r.lines) - 1) + gaps


def tense(r):
    phrases = r.case.get("planned_phrases") or []
    if not phrases:
        return True, "none"
    bad = [f"line {line['frame']} says '{p}' without will or is being" for line in r.lines for p in phrases
           if p.lower() in line["text"].lower() and not FUTURE.search(line["text"])]
    return not bad, "; ".join(bad) or "planned points are in the future tense"


def need_points(r):
    least = r.case.get("need_points_min") or 0
    if not least:
        return True, "none"
    found = r.read(DIGEST).count("[NEED:")
    return found >= least, f"{found} [NEED:] point(s), at least {least} expected"


def discussion(r):
    turns = adopt_voice.parse_turns(r.script)
    bad = []
    for line in r.body:
        if line["label"].lower().startswith("demo"):  # a Demo line has no turn heading; A speaks it
            continue
        who = "".join(s for s, _ in turns.get(line["frame"], []))
        if not 2 <= len(who) <= 3 or who != ("AB" * 2)[:len(who)]:
            bad.append(f"line {line['frame']} has turns '{who or 'none'}'")
    return not bad, "; ".join(bad) or "every line has 2 or 3 turns, A first, alternating"


# --- engagement checks (PR 3 of the quality round) ---------------------------------------------

def intro_not_announcement(r):
    hit = ANNOUNCE.search(r.lines[0]["text"])
    return not hit, f"Line 1 says '{hit.group(0)}'" if hit else "Line 1 does not announce the video"


def example_threads(r):
    m = EXAMPLE.search(r.read(DIGEST))
    if not m:
        return False, "no Example: line in the digest"
    item, body = m.group(1), r.body
    hits = sum(item.lower() in line["text"].lower() for line in body)
    return bool(body) and hits * 2 >= len(body), f"'{item}' appears in {hits} of {len(body)} lines"


def no_three_same_prefix(r):
    prefixes = [line["label"].split(":", 1)[0].strip().lower() for line in r.lines]
    for i in range(len(prefixes) - 2):
        if prefixes[i] == prefixes[i + 1] == prefixes[i + 2]:
            return False, f"lines {r.lines[i]['frame']} to {r.lines[i + 2]['frame']} all start with '{prefixes[i]}'"
    return True, "no label prefix three times in a row"


def delivery_varies(r):
    values = {line["delivery"] for line in r.lines}
    return len(r.lines) < 3 or len(values) > 1, f"{len(values)} distinct delivery value(s) in {len(r.lines)} lines"


def edge_lines(r):
    most = r.case.get("max_edge_lines")
    if most is None:
        return True, "none"
    n = sum(bool(re.search(r"(?i)\bedge\b", line["label"])) for line in r.lines)
    return n <= most, f"{n} edge line(s), at most {most}"


CHECKS = (
    ("gate_order", "generic", gate_order),
    ("script_check", "generic", script_check),
    ("length", "generic", length),
    ("tense", "generic", tense),
    ("need_points", "generic", need_points),
    ("discussion", "generic", discussion),
    ("intro_not_announcement", "engagement", intro_not_announcement),
    ("example_threads", "engagement", example_threads),
    ("no_three_same_prefix", "engagement", no_three_same_prefix),
    ("delivery_varies", "engagement", delivery_varies),
    ("edge_lines", "engagement", edge_lines),
)


def run_checks(run, case):
    """Never raises: a file a check needs that is missing makes that check fail with `missing <file>`."""
    r, out = Run(run, case), []
    for name, group, fn in CHECKS:
        if name == "discussion" and not case.get("discussion"):
            continue
        try:
            ok, detail = fn(r)
        except Missing as e:
            ok, detail = False, f"missing {e}"
        except Exception as e:  # a script the agent wrote badly must not stop the other checks
            ok, detail = False, f"{type(e).__name__}: {e}"
        out.append(Check(name, group, bool(ok), detail))
    return out


def report(run, case, checks):
    return {"case": case["name"], "run": str(run), "checks": [c._asdict() for c in checks]}


def finish_cli(run, case, checks, json_out):
    """Prints the checks, writes the JSON report when asked, returns the exit code (0 when every generic check passed)."""
    for c in checks:
        print(f"{'PASS' if c.ok else 'FAIL'} {c.group} {c.name}: {c.detail}")
    if json_out:
        Path(json_out).write_text(json.dumps(report(run, case, checks), indent=2) + "\n")
    return 0 if all(c.ok for c in checks if c.group == "generic") else 1


def read_args(argv, prog):
    ap = argparse.ArgumentParser(prog=prog)
    ap.add_argument("run_dir")
    ap.add_argument("case_json")
    ap.add_argument("--json")
    args = ap.parse_args(argv)
    return Path(args.run_dir), json.loads(Path(args.case_json).read_text()), args.json


def main(argv):
    run, case, json_out = read_args(argv, "eval_stage.py")
    return finish_cli(run, case, run_checks(run, case), json_out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
