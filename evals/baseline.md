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

## PR 2 (slimmer SKILL.md), 2026-12-10

Stage tier, same cases and agent. Every generic check: 3/3 on every case, as before.

| Engagement check (runs passed) | 01-tense | 02-need | 03-long | 04-discussion | Total (baseline) |
|---|---|---|---|---|---|
| intro_not_announcement | 1/3 | 2/3 | 0/3 | 1/3 | 4/12 (4/12) |
| example_threads | 0/3 | 0/3 | 0/3 | 0/3 | 0/12 (0/12) |
| no_three_same_prefix | 3/3 | 3/3 | 1/3 | 3/3 | 10/12 (11/12) |
| delivery_varies | 1/3 | 2/3 | 2/3 | 0/3 | 5/12 (6/12) |
| edge_lines (03-long only) | - | - | 3/3 | - | 3/3 (2/3) |

One cell breaks the plan's rule (no check down by more than 1 run in a case): `intro_not_announcement` on 03-long, 3/3 to 0/3. The Script section of `SKILL.md` is byte-identical before and after, and its intro rule gives "This is a quick tour of ..." as the example; all three new 03-long intros copy that form ("This is a quick tour of the catalog gate ..."). The totals are equal (4/12), so this reads as run-to-run variance on a rule that invites the announcement, which PR 3 replaces.

## PR 3 (scripts that hold attention), 2026-12-13

Stage tier, same cases and agent. Every generic check: 3/3 on every case.

| Engagement check | Baseline | PR 2 | PR 3, first run | PR 3, final |
|---|---|---|---|---|
| intro_not_announcement | 4/12 | 4/12 | 12/12 | 12/12 |
| example_threads | 0/12 | 0/12 | 2/12 | 11/12 |
| no_three_same_prefix | 11/12 | 10/12 | 12/12 | 12/12 |
| delivery_varies | 6/12 | 5/12 | 12/12 | 12/12 |
| edge_lines (03-long) | 2/3 | 3/3 | 3/3 | 3/3 |

In the first run the scripts did follow one example (the photo), but the digest's `Example:` line held a long description ("one product photo upload that loses its connection halfway") that no line repeats word for word. `references/style.md` § Hold attention now asks for the two to four words every line will say (`Example: the photo`); the final column is after that change. The one miss: "the photo" in 3 of 7 lines.

## PR 4 (professional scenes), 2026-12-14

End-to-end tier, same case and agent. The gate picked the new `system-diagram` look, and the run fetched 16 Lucide icons with `scripts/fetch_icon.py`.

| check | Baseline | PR 4 |
|---|---|---|
| qc | pass | pass |
| cover | 4.75 s | 4.32 s |
| length | 69.3 s | 71.2 s |
| layout errors | none | none |
| layout warnings | 24 of 35 stills: `frame_use` 22, `empty_title` 1, `dead_stretch` 1 | 15 of 36 stills: `frame_use` 15 |

By eye: one diagram now grows across the mechanism (owner, Parcel Hub, gate with price/photos/text checks, live catalog, held, support), node positions hold from scene to scene, every node has an icon and a label, connectors carry verbs and numbered badges, and the `price change` chip travels through it. The close-up scenes fill the frame. The remaining `frame_use` warnings are the wide shots of the whole diagram: it leaves much of the frame empty, though its labels are readable (about 28-30 px in the full-size stills).

Second run, after adding a zoom-to-fit rule (a wide shot fills at least 80% of the frame's width; `references/handoff.md` § Scenes item 8 and `system-diagram`'s rules): `frame_use` 6 of 33 stills (from 15 of 36), no other warnings, layout errors none, cover 4.01 s, 64.8 s. QC failed on length only: the yolo target is 75 s plus or minus 12% (66-84 s) and the voice came out at 64.8 s; the eval's own length check (60-90 s) passed. By eye the wide shots now span the frame, but the close-ups crop nodes and connector labels at the frame's edge (a "reaches" label runs into "submits").

Third run (2026-12-23), after adding a close-up rule (no node or label cut at the frame's edge; same two places): QC pass, 67.1 s, cover 2.91 s, layout errors none, `frame_use` 6 of 34 stills, no other warnings. By eye no node or label is cut at the edge in any still, and no connector label touches another. Left: in one still (10 s) three copies of the `wrong price` chip overlap each other and the connector's label while they travel.

## Scene motion, 2026-12-23

End-to-end tier, same case, agent and look (`system-diagram`), one run, against the third PR 4 run.

| check | PR 4, third run | Scene motion |
|---|---|---|
| qc | pass | pass |
| cover | 2.91 s | 3.1 s |
| length | 67.1 s | 66.5 s |
| layout errors | none | none |
| `content_overlap` (counted from this change on) | 2 | 1 |
| `frame_use` | 6 of 34 stills | 8 of 34 stills |

By eye: the intro now acts out its line. The new price reaches the gate, the gate turns orange with a cross by 2 s, and the live catalog stays on the old price and turns green before the line ends; before, a chip stopped at a gate and nothing reacted. Parts answer when a token lands, in every scene. The copies of `wrong price` leave one by one along the connectors and no longer pile up. The one overlap counted, at 10 s, is a copy sliding out from behind the catalog's box, which reads as intended.

Left: the change did not lower `frame_use` (the flagged stills are wide shots with an empty lower part, and moments in the middle of a move). The camera moves into the gate and the owner, but the other parts vanish instead of dimming, so the frame is almost empty for about half a second. The cut at 12.5 s still opens on one box beside an empty half, for about half a second instead of about 3 s. At 40 s one chip briefly covers another. HyperFrames rated both overlaps `info` in the run's own review, so `--review` did not repeat them. The voice first came out at 65.0 s and the run slowed it to 0.94 to pass the length check.

## Near-empty check, 2026-12-27

End-to-end tier, same case, agent and look (`system-diagram`), one run, against the scene motion run.

| check | Scene motion | Near-empty check |
|---|---|---|
| qc | pass | pass |
| cover | 3.1 s | 4.34 s |
| length | 66.5 s | 71.0 s |
| layout errors | none | none |
| `near_empty` (counted from this change on) | 6 | 0 |
| `content_overlap` | 1 | 0 |
| `frame_use` | 8 of 34 stills | 17 of 36 stills |

The run's first `--review` warned about three near-empty stretches (15.4-20.4, 23.9-25.6 and 34.3-37.5 s, 9.9 s in all); it fixed them in two rounds and the finished video has none. By eye the parts are in place almost at once after every cut (the second scene still fades in), and the camera moves no longer pass through an almost empty frame.

Left: `frame_use` got worse. From 15 to 40 s the diagram is a band across the upper or middle part of the frame, with the rest empty. `--review` printed that warning for three scenes in all four rounds and the run rendered anyway, so the wording that gets `near_empty` fixed ("Fix each one before showing the stills") is missing for `frame_use`. One gap was closed with an empty box: the stored record stands blank from 15 to 21 s until its text arrives.

Second run, after making `frame_use` a must-fix in the `--review` instructions and banning blank placeholder boxes: the case failed. QC failed on length (62.6 s against a 66 s minimum; the voice came out short and the run did not lengthen it), and one still had 4 `specks`, which are the corners where dimmed, overlapping boxes cross, not stray marks. `near_empty` 0 again (the first review warned about 15.3-19.2 s and the run fixed it), `content_overlap` 0, no blank boxes. `frame_use` 18 of 32 stills: the run saw the warning for four scenes, fixed one by leaving the previous scene's diagram dimmed in the corner, and rendered with three left. The must-fix wording did not work, probably because by the review the diagram's size and layout are already set in every scene, so it was taken out again; the ban on blank boxes stays. The content's average share of the frame is 63% in the scene motion run, 51% in the first near-empty run and 52% in this one.

## Voice length and planned shots, 2026-12-30

End-to-end tier, same case, agent and look (`system-diagram`), one run with both changes, against the second near-empty run.

| check | Near-empty, run 2 | Voice length and planned shots |
|---|---|---|
| case | fail | pass |
| qc | fail (length) | pass |
| length (target 75 s) | 62.6 s | 74.8 s |
| cover | 3.91 s | 3.58 s |
| layout errors | 4 `specks` | none |
| `near_empty` | 0 | 0 |
| `content_overlap` | 0 | 0 |
| `frame_use` | 18 of 32 stills | 1 of 38 stills |
| `dead_stretch` | 0 | 1 |

The script had 199 words and the voice spoke 176 words per minute, so the first take fitted at tempo 1.0 and the `voice_length` warning never fired in this run. All seven frames that need a `shot` had one, and the scenes were built to it: content is about 88% x 74% of the frame from the first diagram scene on. The one flagged still is at 6 s, as the second scene fades in.

Left: the frame is filled by large boxes more than by what is in them. The share of the frame's grid cells (32 x 18) that hold text, an icon, a line or a chip is 19%, against 15 and 17% in the near-empty runs but 25% in the scene motion run. The close-up of the gate opens as one large box with only its name and the token, for about two seconds, until the first check appears. Chips stop on a box's edge and touch an arrow's label. In the intro nothing moves from 2.0 to 5.9 s.
