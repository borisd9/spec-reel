# Evals

Repeatable measures of spec-reel's output, so a change can show a before and after. The numbers on `main` are in `evals/baseline.md`.

The runs cost agent tokens and take minutes. The end-to-end tier renders a full video with real Qwen3-TTS, so it runs locally only. CI runs only the unit tests of the checkers, with fakes.

## Tiers

| Tier | Folder | What it checks | Needs |
|---|---|---|---|
| Trigger | `triggers.json` | 10 prompts that should start the skill and 10 that should not | the `skill-creator` description optimizer |
| Stage | `stage/*` | the run folder after gate 2 (`--yolo --stop-after script`) | an agent; no TTS, no render |
| End to end | `e2e/*` | a finished run: QC and cover recorded, MP4 length, layout of stills every 2 s | an agent, Qwen3-TTS, a full render |

**Stage checks** (`scripts/eval_stage.py`). Generic, and they set the exit code: gate order in `RUN.md` (gates 1 and 2 recorded, no gate 3, stage `script`), `adopt_voice.py --check-script`, estimated length against the case's `target`, planned points in the future tense, `[NEED: ...]` points present, discussion turns. Engagement, measured but never failing a run: the intro is not an announcement, one `Example:` item appears in at least half the lines, no three lines with the same label prefix, delivery varies, at most `max_edge_lines` edge lines. These are expected to fail until the script rules of PR 3 land.

**End-to-end checks** (`scripts/eval_e2e.py`). QC and cover lines in `RUN.md`, MP4 length, then stills every 2 s through `scripts/layout_check.py`: frame use, empty title and specks, plus the layout and craft findings of `npx hyperframes check --json`. Specks and layout errors fail the case; frame use, empty title, near-empty moments, overlapping text and craft findings are counted as warnings. Output goes under `<run>/eval/`.

A case passes when at least 2 of every 3 runs pass all generic checks.

## Run

```bash
python3 -I scripts/eval_run.py evals/stage/* --tier stage --agent "claude -p --permission-mode bypassPermissions" --out evals/out/stage.json
python3 -I scripts/eval_run.py evals/e2e/01-system --tier e2e --agent "claude -p --permission-mode bypassPermissions" --out evals/out/e2e.json
```

Each run writes into `evals/out/<case>/<tier>-<n>/`, which git ignores. The agent is told to read this checkout's `SKILL.md`, so the run uses this branch's text and not an installed copy. `--runs N` changes the run count (3 for stage, 1 for e2e). To check one run folder by hand:

```bash
python3 -I scripts/eval_stage.py <run folder> evals/stage/01-tense/case.json
python3 -I scripts/layout_check.py <folder of PNG stills>
```

## Trigger set

`triggers.json` is a list of `{"query": "...", "should_trigger": true|false}`. Give it to the `skill-creator` description optimizer with this skill's `SKILL.md`; apply the new description only when the score improves and the description stays at most 1024 characters. Record the before and after scores in `evals/baseline.md`.

## Fixtures

The plans are invented (a fictional app called Parcel Hub) and name no real company, product or person. Never copy a real run folder into `evals/`: real runs contain internal names.
