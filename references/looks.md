# Looks (gate 3)

The detail of `SKILL.md` § Look (gate 3): what each look folder holds, fonts, the samples, how to show them and what happens on the pick.

## Look files

Each look folder holds:

- `LOOK.md`: the look's name, `STYLE: <id>` (the catalog style it starts from), one line on why it fits this subject, and three lines in numbers, not adjectives, as `<hyperframes dir>/references/spec.md` describes them. `LOOK:` is the ground (hex, texture and how much), the ink, one accent and where it may appear, the display face with weight, size in px and tracking, the body face the same, the medium, light and depth. `MOTION:` is the eases by role (enter, move, exit), the durations, and how this medium moves (paper is cut and lifted, ink is printed). `LOOK:` and `MOTION:` take the style's palette, fonts and numbers unchanged; the look may change only the accent's hue, to fit a brand a source brings. `BANNED:` is the style's `avoid` line, plus `references/motion-styles.md` § Default avoid list, plus the defaults in `spec.md` § BANNED by default;
- `index.template.html`: a copy of `assets/index.template.html`, restyled. The root variables, the `@font-face` rules and the shared classes change. The placeholders and `fx.at`, `fx.fact` and `fx.type` stay as they are. Add the moves the `MOTION` line names to `fx`, under new names, each a `fromTo` tween. The old fade moves (`blur`, `rise`, `slide`, `pop`, `fade`, `exit`) stay so older scenes still work; new scenes use the look's moves. No CSS filters, no `mix-blend-mode`, no tweens of `mask` or 3D properties, no `onUpdate`, no `Math.random()`: a style's randomness comes from `fx.rand(seed)`, its 12 fps steps from `fx.stepped(d)`, its cubic-bezier eases from `CustomEase` (see `references/motion-styles.md`);
- `compositions/intro.html`: Frame 1 built in this look, with the approved title and the moving picture of the intro line (`references/handoff.md` § STORYBOARD.md).

## Fonts

Start from the style's `fonts:` line; a look may use any Google Fonts family, in any weight. The families HyperFrames bundles resolve by name; name them (Inter, Montserrat, Outfit, Nunito, Oswald, League Gothic, Archivo Black, Space Mono, IBM Plex Mono, JetBrains Mono, EB Garamond, Playfair Display, Source Code Pro, Noto Sans JP, Roboto, Open Sans, Lato, Poppins), and Space Grotesk comes from `assets/fonts/`. For any other family, run the fetch command below before writing the look, and paste its printed rules into the look's `index.template.html` next to the existing `@font-face` rules. Inter, Space Grotesk and JetBrains Mono are never the display face. Fetching sends only the family name and the weights to Google; the script text never leaves the machine. When the fetch fails, use a bundled family.

```bash
python3 -I <this skill's directory>/scripts/fetch_font.py . "<Family>" <weights>
```

## Samples

When `audio_meta.json` exists, render the samples, one intro per look:

```bash
python3 -I <this skill's directory>/scripts/look_samples.py .
```

The render prints `render  ███░░ 45%` every 5%: run it in the background, check it about every 30 seconds, and give the user the latest bar in one line each time. The script prints `rendering <look> (i/n)` before each look's bars, so name that look in your line (`Look 2/3 ██████░░ 60%`).

`--look <folder name>` redoes one look. The script fails before any render when a look has a filter, an `onUpdate` or a `Math.random()`, lacks a file, or cues a word the intro does not say; fix the look's own files and run it again. A look whose render fell back to screenshot capture is printed with "slower render".

## Showing the samples

Open the three `looks/<n>-<slug>/intro.mp4` files for the user (`open` on macOS). For each, list its name, the line on why it fits, and its path. Put your recommendation first, with the reason in one clause: the style from the category's `looks` whose `fits` best matches the approved digest (name the category in the reason). Show "slower render" next to a look that has it.

## On the pick

On the pick:

- copy `looks/<pick>/index.template.html` to `build/index.template.html` and `looks/<pick>/compositions/intro.html` to `compositions/intro.html`;
- write `SPEC.md` at the run folder root: the picked `LOOK.md` lines (including `STYLE:`, which the last-three-runs rule reads), plus `GOAL`, `OUTPUT` (1920 x 1080, 30 fps) and `TIME` from the run answers. `SHOTS` and `QA` are added once `STORYBOARD.md` exists. `SPEC.md` is a working file and is not hashed;
- record the approval in `RUN.md` (time, look name, SHA-256 of `looks/<pick>/LOOK.md`). Nothing edits `LOOK.md` after the pick.
