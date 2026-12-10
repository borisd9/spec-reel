#!/usr/bin/env python3
"""Runs eval cases N times through a coding agent, checks each run folder, and prints a Markdown table.

    python3 -I eval_run.py <case_dir>... --tier stage|e2e [--runs N] --agent "<command>" [--skill-dir DIR] [--out FILE]

A case dir holds `case.json` and its `sources/`. Each run writes into evals/out/<case>/<tier>-<i>/ (deleted first),
by invoking `<agent command> "<prompt>"` with a 60-minute timeout. A case passes when at least 2 of every 3 runs pass
all their generic checks. The runs cost agent tokens and take minutes; the e2e tier renders a full video.
Standard library only. The agent and every checker command go through injectable runners, which tests replace.
"""
import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_e2e  # noqa: E402
import eval_stage  # noqa: E402
import finish  # noqa: E402
from eval_stage import Check  # noqa: E402

AGENT_TIMEOUT_S = 60 * 60
DEFAULT_RUNS = {"stage": 3, "e2e": 1}


def run_agent(cmd, cwd, timeout):
    """-> (exit code, combined output). A timeout is exit code 124."""
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout} s"
    except OSError as e:
        return 127, str(e)
    return r.returncode, r.stdout + r.stderr


def invocation(skill_dir, case_dir, case, out, tier):
    flags = ["--yolo"] + (["--stop-after", "script"] if tier == "stage" else []) + ["--output-root", str(out)]
    words = flags + (["discussion"] if case.get("discussion") else []) + [str(Path(case_dir).resolve() / s) for s in case["sources"]]
    return f"Read {Path(skill_dir) / 'SKILL.md'} and follow it as the spec-reel skill, invoked with: {' '.join(words)}"


def one_run(skill_dir, case_dir, case, tier, i, agent_cmd, runner, check):
    out = Path(skill_dir).resolve() / "evals/out" / case["name"] / f"{tier}-{i}"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    code, output = runner(agent_cmd + [invocation(Path(skill_dir).resolve(), case_dir, case, out, tier)], out, AGENT_TIMEOUT_S)
    folders = sorted(f for f in out.glob("spec-reel-*") if f.is_dir())
    last = output.strip().splitlines()[-1] if output.strip() else "no output"
    if code != 0:
        problem = f"the agent exited with {code}: {last}"
    elif len(folders) != 1:
        problem = f"{len(folders)} spec-reel-* folders in {out}, expected 1: {last}"
    else:
        return eval_stage.report(folders[0], case, [Check("agent", "generic", True, "ok"), *check(folders[0], case)])
    return eval_stage.report(out, case, [Check("agent", "generic", False, problem)])


def run_case(skill_dir, case_dir, tier, runs, agent_cmd, runner, checkers=None):
    case = json.loads((Path(case_dir) / "case.json").read_text())
    checkers = checkers or {"stage": eval_stage.run_checks, "e2e": lambda run, c: eval_e2e.run_checks(run, c, finish.run_command)}
    return [one_run(skill_dir, case_dir, case, tier, i, agent_cmd, runner, checkers[tier]) for i in range(1, runs + 1)]


def summarize(results):
    """{case: {runs, passed, case_pass, checks: {name: runs that passed it}}}; a run that never got to a check failed it."""
    out = {}
    for r in results:
        s = out.setdefault(r["case"], {"runs": 0, "passed": 0, "checks": {}})
        s["runs"] += 1
        s["passed"] += all(c["ok"] for c in r["checks"] if c["group"] == "generic")
        for c in r["checks"]:
            s["checks"][c["name"]] = s["checks"].get(c["name"], 0) + bool(c["ok"])
    for s in out.values():
        s["case_pass"] = s["passed"] * 3 >= s["runs"] * 2
    return out


def table(summary):
    names = list(dict.fromkeys(n for s in summary.values() for n in s["checks"]))
    rows = [["case", "runs passed", *names]]
    for case, s in summary.items():
        rows.append([case, f"{s['passed']}/{s['runs']}", *(f"{s['checks'][n]}/{s['runs']}" if n in s["checks"] else "-" for n in names)])
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([lines[0], "|" + "---|" * len(rows[0]), *lines[1:]])


def main(argv, runner=run_agent):
    ap = argparse.ArgumentParser(prog="eval_run.py")
    ap.add_argument("case_dirs", nargs="+")
    ap.add_argument("--tier", choices=sorted(DEFAULT_RUNS), required=True)
    ap.add_argument("--runs", type=int)
    ap.add_argument("--agent", required=True)
    ap.add_argument("--skill-dir", default=str(HERE.parent))
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    runs = args.runs or DEFAULT_RUNS[args.tier]
    results = []
    for case_dir in args.case_dirs:
        results += run_case(args.skill_dir, case_dir, args.tier, runs, shlex.split(args.agent), runner)
    summary = summarize(results)
    print(table(summary))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps({"results": results, "summary": summary}, indent=2) + "\n")
    return 0 if all(s["case_pass"] for s in summary.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
