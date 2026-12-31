# Changelog

All notable changes to Spec Reel. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/). Before 1.0, any minor release may change the workflow, settings or file layout.

When you release, bump `version` in `SKILL.md` to match the newest entry here.

## [Unreleased]

### Added

- A system-diagram style (recommended first for category A), scripts/fetch_icon.py for Lucide and Simple Icons, and the layout check's pixel checks in finish.py --review.
- Evals: trigger prompts, stage and end-to-end cases, a layout check on stills, and eval-only yolo flags
- `finish.py --review` repeats the layout check's overlapping-text warnings next to its stills and writes contact sheets of the middle of each changed scene to `review/motion/`; the end-to-end eval counts the same overlaps.
- `finish.py --review` warns about near-empty moments, such as just after a cut or during a zoom, from a small draft of the video; the end-to-end eval counts them.
- The frame plan gives every diagram frame a `shot`, the box of each part on screen, and `--check-script` fails one that leaves too much of the frame empty (categories A and C). A category A or C run started before this needs the lines added when it is resumed at `scenes`.

### Changed

- Motion rules for every style: the intro acts out its line, parts answer when a token lands, copies leave one by one, close-ups grow out of the wide shot (references/handoff.md).
- Composition rules for every style: one hero element, one diagram that grows across the mechanism, a visible moving example, icons on nodes (references/handoff.md § Scenes).
- Skill description rewritten for triggering: 19 of 20 trigger prompts pass, up from 17 (evals/baseline.md).
- SKILL.md is about a quarter shorter: the RUN.md template and resume checks moved to references/run-md.md, the gate 3 detail to references/looks.md; handoff.md and motion-styles.md got a table of contents. No behavior change.
- Scripts hold attention: the intro states an outcome or a stake (no "This is a ..." announcement), the digest names a Stake and one Example the script follows, edge cases collapse to one line, delivery varies with each line's job (references/style.md § Hold attention).
- Category C's voice instruction is less flat: "Clear, confident analyst briefing leadership".
- Scripts are timed at 175 words per minute, the measured speed of the default voice (was 150), and a voice that misses the target length is reported right after voicing, not after the final render.

## [0.1.0] - 2026-12-09

First tagged release.

### Added

- Video categories at gate 1: concept map, analogous storyboard or analytical report (#16)
- A new look every run, picked at gate 3 from a 21-style motion graphics catalog (#13, #14, #15)
- Opt-in two-voice discussion mode, with sentences up to 30 words in plain A2 English (#12)
- Opt-in cloned voice and a tempo setting for Qwen3-TTS (#9)
- Yolo mode: a full run with no human interaction (#3)
- Optional demo scene from a mock or recording
- Title intro scene, cover frame, share caption and on-screen claim check (#2)
- Change-line tags, style rules, scene cards and video QC (#6)
- Progress bar while voicing and rendering (#19)
- Runs in any coding agent: finds HyperFrames by search and installs it when missing (#10)
- CI on every PR: tests, doc consistency, ruff, gitleaks and an internal-name scan (#4)

### Changed

- Ported to the HyperFrames explainer route, with review by stills and faster renders (#8)
- Every look renders on the fast parallel path (#18)
- Script words stay on voice timings, with a speech check and pause and caption settings (#1)

### Fixed

- Voice setup no longer stalls silently on a slow package index (#20)

[Unreleased]: https://github.com/borisd9/spec-reel/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/borisd9/spec-reel/releases/tag/v0.1.0
