# Eval baseline

Measured 2026-12-09 on branch `quality-round` (skill text equal to `main` at 6bdbb29 apart from the eval-only yolo flags), HyperFrames 0.9.96, Qwen3-TTS speaker Aiden, agent `claude -p`. Commands: `evals/README.md`.

## Stage tier (3 runs per case, stopped after gate 2)

Generic checks decide a run; engagement checks measure what PR 3 targets and never fail a run.

| case | runs passed | gate_order | script_check | length | tense | need_points | discussion | intro_not_announcement | example_threads | no_three_same_prefix | delivery_varies | edge_lines |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-tense | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | - | 1/3 | 0/3 | 3/3 | 2/3 | 3/3 |
| 02-need | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | - | 0/3 | 0/3 | 3/3 | 1/3 | 3/3 |
| 03-long | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | - | 3/3 | 0/3 | 2/3 | 3/3 | 2/3 |
| 04-discussion | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 | 0/3 | 3/3 |

Engagement totals over 12 runs: intro not an announcement 4/12, example threaded 0/12 (no digest has an `Example:` line yet), no three same prefixes 11/12, delivery varies 6/12, edge lines within limit 2/3 on `03-long`.

## End-to-end tier (1 run, case `01-system`, category A, look `isometric`)

| check | result |
|---|---|
| qc | pass |
| cover | 4.75 s |
| length | 69.3 s, target 60-90 |
| layout errors | none |
| layout warnings | 24: `frame_use` 22, `empty_title` 1, `dead_stretch` 1 |

The `frame_use` threshold (55%) was checked on 2026-12-10 and kept. The 22 flagged frames are really sparse: most hold one small diagram in the left half of the frame and leave the right half empty. The 21 review stills of the 2026-11-10 run mostly clear 55% (19 of 21; range 51-70%), even though that run looked unprofessional: its problem is style, not empty space. A frame-use check cannot catch that, so PR 4 judges style by eye.

## Trigger tier

Measured 2026-12-10 with the skill-creator description optimizer (`scripts.run_loop`, 5 iterations max, 3 runs per prompt, trigger threshold 0.5) on `evals/triggers.json`: 12 prompts to tune on, 8 held out. Model `claude-opus-5-5`. The runs used `--setting-sources project`, so an installed copy of spec-reel could not compete; the video skills that do compete (hyperframes, hyperframes-cli, hyperframes-registry, media-use, reverse-any-video, style-sampling, slideshow, slice-video-frames, show-me) were copied into the test project.

| Description | Tune set | Held out | Total | Length |
|---|---|---|---|---|
| Before (main) | 10/12 | 7/8 | 17/20 | 755 chars |
| After (applied) | 11/12 | 8/8 | 19/20 | 842 chars |

Every negative passed both times. The old description missed three positives: the two-voice podcast request, the RFC video for new hires and the weekly-sync video. The new one missed "make a video explaining this plan" in 2 of 3 runs. With 3 runs per prompt, a 2-prompt gain is small.

A check on 12 fresh prompts written after the tuning (6 to trigger, 6 not, none from `evals/triggers.json`; among them an own-TTS request, a logo reveal and a narration-free promo video) gave the old description 8/12 and the new one 12/12. The old one missed four of the six positives; both passed every negative.

The optimizer's eval script registers the skill as a command in a shared `.claude/commands` folder, and parallel workers saw each other's copies: the first run scored 0-1 of 3 on every positive. The scores above come from a patched copy that gives each run its own project folder.
