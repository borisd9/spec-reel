# Build, voice and render

After gate 2 (the approved script), this skill voices the script, plans the frames, builds one scene per line with the installed HyperFrames explainer route, and renders. Everything that can be a command is one (`scripts/`); this file says when to run which.

The explainer route is `<hyperframes dir>/references/types/explainer.md`, and `format.md`, `film.md` and `sound.md` in the same `references/` folder hold the render contract, the pacing and the sound rules.

When resuming at stage `scenes`, read this file and the explainer route again, then continue from `STORYBOARD.md`'s `status` lines.

Contents: Files this skill needs · The order, with what overlaps · STORYBOARD.md · Frame 1 · Scenes · Voicing · Speech check (Qwen3-TTS) · Voice check · Review and render: `finish.py` · After the render · Change requests

## Files this skill needs

At `init`, before anything else, find the HyperFrames skill folder. The first folder that has `references/types/explainer.md` wins:

```bash
for d in "<this skill's directory>/../hyperframes" .agents/skills/hyperframes .claude/skills/hyperframes ~/.agents/skills/hyperframes ~/.claude/skills/hyperframes; do
  test -f "$d/references/types/explainer.md" && { echo "$d"; break; }
done
```

When it prints nothing, ask once to install HyperFrames with `npx hyperframes skills`, then search again (yolo: `references/yolo.md`). On no, or when it is still not found, stop and name the command.

Call the folder found `<hyperframes dir>` and record it in `RUN.md`. Then check these exist, and stop naming each one that does not:

```bash
for f in SKILL.md references/types/explainer.md references/spec.md references/film.md references/format.md references/sound.md references/runtimes.md references/types/3d.md; do
  test -f "<hyperframes dir>/$f" || echo "missing: <hyperframes dir>/$f"
done
```

Also stop when `npx hyperframes check --help` fails: the layout check and the stills need a CLI that has `check` and `snapshot --at`.

## The order, with what overlaps

1. Gate 2 approves `user_script.txt`. Run the script check (below), then start voicing and adopting **in the background**: Qwen3-TTS and the transcription take minutes and nothing below needs them until the build.
2. Meanwhile write the three looks (gate 3, `SKILL.md` § Look); when `audio_meta.json` exists run `scripts/look_samples.py` and show the samples. After the pick, write `STORYBOARD.md`, get the frame plan reviewed (interactive mode), and write the scenes. Cues need `audio_meta.json` only when `build_index.py` runs.
3. When the voice is adopted (and the look is picked): length check, speech check, voice check, then `finish.py --review` and look at the stills.
4. After approval, `finish.py --final`.

## STORYBOARD.md

Write it into the run folder after `init`. Shape per `<hyperframes dir>/references/storyboard-format.md`. One frame per line of `user_script.txt`, in the same order, with the same spoken words (`voiceover`). In a discussion, a frame's `voiceover` is the joined text of its turns, in order. Labels, `Time` and `Delivery` may change, except that Line 1 stays labeled `Intro`.

```markdown
---
format: 1920x1080
duration: <target length from the run answers, e.g. 75s>
message: "<one sentence from the run answers: the one thing the video must say>"
arc: <the category's arc from references/categories.md; legacy run: Intro → Why → Change → Proof → Next>
audience: "<from the run answers>"
mode: collaborative        # autonomous in yolo mode
music: none
captions: <config captions>
---

## Frame 1 — Intro
- on_screen_title: "<the digest's Title, word for word>"
- src: compositions/intro.html
- voiceover: "<Line 1's spoken text>"
```

- Frame 1 is the intro: the approved title, and the intro line as the narration. The title is on screen from frame 0, because it becomes the cover, and it stays the largest text. **The intro shows the outcome.** Below the title, one small moving picture acts out the intro line. It is on screen within the first 0.5 s, without a word cue, and its result is visible before the line ends: the wrong price hits the gate, the gate turns orange and the live catalog stays clean. The picture uses the run's `Example:` item when there is one, the everyday picture in category B, and the number in category C. It holds labels, never a sentence, and shows only facts from the digest. A title over an empty frame, or a picture where nothing changes, is not an intro.
- Every frame has `src: compositions/<id>.html`, `<id>` a short readable name (`intro`, `rules`, `leak`). `build_index.py` reads the scene ids from these lines.
- Every other frame gets a scene card: `- scene_job:` one of the category's jobs, with the fields that job needs (`references/categories.md` § jobs: for example `before` and `after` on a `change` frame, `picture` and `real` on a `mapping` frame, `number` on a `progress` frame). A run with no category uses the legacy jobs: `why`, `change`, `proof` or `next`, and a `change` frame also has `- before:` and `- after:` (what was true, what is true now). Demo frames need no `scene_job`. A scene card also has `- shape:`, the shape of the line's information, one of `number`, `myth`, `before-after`, `converge`, `network`, `chosen`, `steps`, `screenshot`, `quote`, `chapter` (`<hyperframes dir>/references/types/explainer.md` § Shapes of information). Two frames in a row never share a shape; the intro and Demo frames have none.

  ```markdown
  ## Frame 3 — Retries
  - scene_job: change
  - shape: before-after
  - before: "A failed upload had to be restarted by hand."
  - after: "A failed upload retries on its own."
  ```

- **Plan the shots before the scenes.** In categories A and C, every frame except the intro, Demo and `number` frames also has `- shot:`, the box of each part on screen at the end of the scene, in pixels of the 1920x1080 frame after any camera move: `- shot: gate 120,140 760x800; live catalog 1040,140 760x340; owner 1040,600 760x340`. First list every part the whole diagram will ever hold and decide which side of the diagram each one is on, then choose what each frame shows. Parts change size as the diagram grows, but never swap sides. A part dimmed for a close-up is not listed. One row of boxes fills the width and leaves most of the height empty, so use two rows from three parts on:

  | Parts on screen | Layout |
  |---|---|
  | 1 | one large part with its detail inside, about 1680x800 |
  | 2 | side by side, each about 760x800 |
  | 3 | one tall part, two stacked beside it |
  | 4 | 2 x 2, each about 760x340 |
  | 5 or 6 | 3 x 2, each about 460x340 |
  | 7 or 8 | 4 x 2, each about 340x340 |

  With more than 8, show the diagram in parts. A chart, a screenshot or a quote is one part. Leave room between parts for the arrows and their labels.

- The screen and the voice do two jobs. The screen shows the noun or the number; the voice carries the sentence. They never show the same sentence.
- Each Demo frame names its demo file and builds around it, per `references/demo.md` § In the script and the scenes.

### Script check

Run it right after gate 2 and again once `STORYBOARD.md` exists:

```bash
python3 -I <this skill's directory>/scripts/adopt_voice.py . --check-script
```

It regenerates `SCRIPT.md` from `user_script.txt` (see Facts below), then fails when a turn heading is not exactly `### Turn — A` or `### Turn — B` (nothing after the letter), a turn has no text, text sits before a line's first turn, or turn headings exist and the header is missing or leaves out a speaker (the header is `**Voices:** A — <voice>; B — <voice>`, with `;` between the speakers; alternation and the 2 or 3 turns are style rules you check, not code checks). It also fails when the script does not open with `## Line 1 — Intro (Frame 1)`, when that line is longer than 20 written words, when any line has more than 30 written words (a discussion line's turns counted together), when a `public/demo-*` file has no Demo line, and, once `STORYBOARD.md` exists, when Frame 1 has no `on_screen_title`, a demo file has no frame naming it, or a frame other than the intro and the Demo frames has no `scene_job` (or a `change` frame has no `before` and `after`), has no `shape` (or one not on the list), or has the same `shape` as the frame before it (the intro and Demo frames skipped). When `RUN.md` has a `category:` line it also checks the frames against that category's jobs in arc order: a job that is not the category's, a job that comes after a later one, a missing field the job needs, and a required job with no frame all fail (`CATEGORY_JOBS` in `scripts/adopt_voice.py`); a run with no `category:` line keeps the legacy list and checks only the intro, the jobs and the shapes as before. In categories A and C it also fails a frame (not the intro, a Demo frame or a `number` frame) whose `shot` is missing, cannot be read, leaves the action-safe box, covers under 60% of the frame, or whose parts cover under 25%. It also **warns** (it does not fail) about words the voice may misread: identifiers with `_` or a hyphen and a digit, digits stuck to letters, lowercase acronyms. For each warning, reword the line or add a respelling (below). When it fails:

- a missing or empty `on_screen_title` is fixed by writing the approved title into Frame 1;
- a demo file with no frame naming it is fixed by adding its `asset_candidates` line to its Demo frame; a missing Demo line re-opens gate 2;
- a wording change the user asked for at the plan review is applied to `user_script.txt` first, gate 2 is re-approved and its new SHA-256 recorded in `RUN.md`;
- a missing `scene_job`, `before` or `after` is fixed by adding the line to that frame, taken from the approved digest;
- a missing or repeated `shape` is fixed by picking the shape that fits the line and differs from the frame before it;
- a failing `shot` is fixed by making the parts larger or using the next layout in the table, never by adding parts.

### Facts

One owner per fact. `user_script.txt` is the only script file you edit: `adopt_voice.py` and `qwen_voice.py` write `SCRIPT.md` from it, so never edit `SCRIPT.md`. A fact that appears in several places (a ticket number, a branch, a title) lives in `facts.json` at the run folder root, a flat `{"key": "text"}` object:

- the script and the caption write `{{key}}`; the script's is filled in when `SCRIPT.md` is generated (an unknown key fails, naming it), the caption's when `finish.py --final` writes `renders/share-copy.txt` from `renders/share-copy.template.txt` (when that file exists);
- scenes read it with `f.fact("key")`; `build_index.py` also declares each key as a composition variable;
- how it is spoken comes from the respellings (below), not from a second copy.

Changing a fact changes every scene on the next `finish.py` run. A spoken fact also needs its lines re-voiced: `qwen_voice.py --frames-with <word>`.

## Scenes

Read `<hyperframes dir>/references/types/explainer.md` first: one idea, one concrete example worked through, a diagram that grows, the voice as the clock. Then build one scene per frame:

1. Copy `assets/scene.template.html` to `compositions/<id>.html` and replace `SCENE_ID`. The run's look is `build/index.template.html` (copied from the picked look) and `SPEC.md`: scenes use its classes and the moves its `MOTION` line names. `build_index.py` writes the run's `index.html` from that copy. The old fade moves (`blur`, `rise`, `slide`, `pop`, `fade`, `exit`) stay only so older scenes still work. A look whose style `runtime` is `hf-seek` draws its canvas from timeline time, so its scenes follow `<hyperframes dir>/references/runtimes.md` and `<hyperframes dir>/references/types/3d.md` instead of building tweens.
2. **Cue by word text.** `at("feed")` is the start of the first "feed" in the line, `at("draft", 2)` of the second. It survives edits to the words before it. `w(i)` (by word index) still works but breaks when words are added. `build_index.py` checks every `at()` against the line's words and fails the build for a word that is not there.
3. **Nothing that stops fast capture.** No CSS filters (`blur`, `drop-shadow`, `backdrop-filter`): one makes the renderer fall back from fast capture to screenshot capture. `fx.blur` is a fade with a small rise and `fx.exit` a fade with a lift; use opacity and `y`. And every effect is a tween of elements, never a callback that edits the page (`onUpdate` writing `textContent`): callbacks do not run on a seek, so a frame captured by a jump differs from the sequential one, fast capture's self-check fails and the whole render restarts the slow way. `fx.type` types with one span per character for that reason. A random value differs between capture passes too: use `fx.rand(seed)`, never `Math.random()`. `finish.py` fails on a `blur(` with a size, on `onUpdate:` and on `Math.random(`, and on a `mix-blend-mode`, a backdrop filter, a drop shadow or a tween of `mask` or a 3D property (these force screenshot capture too).
4. Every name, number, date, status or capability on screen comes from the approved digest or `sources/`, and the tense matches the point's status tag (claim check, below). A concept the last-job scene (`remember`, `takeaway` or `plans`; `next` in a legacy run) names gets one sentence on what it will do (`references/style.md`).
5. Text stays inside the 90% action-safe box and is at least 28 px at 1080.
6. **One hero element** per scene: the diagram, number or picture the line is about, at least half the frame's width or height. Fill the frame with it, not with more elements.
7. **The hero enters first,** in the scene's first 0.5 s and without a word cue; word cues then add detail to it, so the voice stays the clock. The scene's first frame already holds something to look at: the last scene's diagram, or the hero's own shape. A cut never opens on a nearly empty frame.
8. **One diagram across the mechanism.** A run of `mechanism` or `change` frames shows one diagram that grows. Scenes are separate compositions, so each one starts by drawing the previous scene's final diagram state, then adds a node, a connector, a highlight or a camera move. Build each scene to its `shot`: at the end of the scene every part stands in its planned box, icon and label scaled up with it. When the boxes differ from the last scene's, the parts already on screen slide and scale to them in one move of about 0.5 s, connectors with them, before the new part enters; a node never jumps and never swaps sides with another. A diagram that does not fit with labels of 28 px or more is shown in parts, the camera panning between them. A close-up shows whole nodes only: a node the frame's edge would cut is moved out of the shot, and every label, connector verbs included, stays inside the 90% action-safe box without touching another label.
9. **The example moves.** The digest's `Example:` item (`references/style.md` § Hold attention) is a visible token, a small chip with its name, that travels through the diagram as the lines follow it.
10. **Icons on nodes.** A node is an icon plus a short label, never a label alone in a box. Get the icon with `scripts/fetch_icon.py` (§ Icons); when it fails, use a plain shape.
11. **Arrivals show.** A token travels along its connector's line, not straight across the frame, and the connector is drawn no later than the token passes. When the token lands, the part it reaches answers within 0.1 s: its outline takes the flow's colour, or one ring grows from it and fades (`scale` 1 to 1.08, `opacity` to 0, about 0.4 s). A check that fails, a store that saves and a person who is told each answer in their own way (a cross, a new row, a message). Nothing answers before the token lands.
12. **Copies leave one by one.** When one token becomes several, a copy is invisible until it leaves, and it leaves only when the one ahead has moved at least its own length away. Copies are never shown stacked at the start. A moving token does not cover a label; move the label off the line.
13. **A close-up grows out of the wide shot.** When the next scene is about a part already on screen, it opens on the diagram as the last scene left it. The other parts dim to about 0.25 opacity while the camera moves in on that part over 0.7 to 1.0 s, and the part's detail appears once the move is past halfway. While only one part is in the shot, it sits in the middle of the frame, not in one half with the other half empty.

These hold for every style; a style's own rules decide how the hero, the diagram and the token look.

### Icons

Lucide (ISC) for generic concepts (queue, database, user, check, clock) and Simple Icons (CC0) for brand and tech logos. Only the icon name is sent; the file is saved under `assets/icons/` and its SVG markup is printed, to paste inline so CSS `color` sets its colour:

    python3 -I <this skill's directory>/scripts/fetch_icon.py . lucide database
    python3 -I <this skill's directory>/scripts/fetch_icon.py . simple postgresql

Do not hand-edit `index.html`: `scripts/build_index.py` (run by `finish.py`; by hand: `python3 -I <this skill's directory>/scripts/build_index.py .`) writes it from `audio_meta.json`, `STORYBOARD.md` and `facts.json` (one host and one voice clip per frame, each slot the line's measured voice plus the pause).

### Claim check

Before the preview review, read every built scene (`compositions/<id>.html`) and list the text a viewer sees, including text that scripts type or reveal.

- **Must be grounded:** names, numbers, dates, statuses, capabilities and quotes. Each must appear in the approved digest (`capture/extracted/visible-text.txt`) or in `sources/`. Re-cased, shortened or split across elements is fine; invented is not.
- **Tense must match status:** a line about a `[planned]` or `[in progress]` point must read as future or ongoing ("will", "coming"), never as done. A "shipped" look (a done check mark, "now live", "released") on such a point is ungrounded.
- **A named concept needs its sentence:** a scene of the category's last job (`remember`, `takeaway` or `plans`; `next` in a legacy run) that names a job, check, flag or component the video never explained (and the voice does not explain either) is flagged. Add one sentence on what it will do, or stop naming it.
- **Free to invent:** framing and connective text that asserts nothing, such as "Here's what changes" or "Next up".
- **Fix an ungrounded line** with the cheapest edit to that scene's HTML, using the digest's own wording.

Record `claim check: <lines checked> lines, fixed <frame ids | none>` under `## Render` in `RUN.md`. Run it again, on the changed scenes, after any change request.

## Voicing

Both voice sources end the same way: one audio file per script line in `voice-in/`, then `adopt_voice.py`. In a discussion, a line with turn headings has one file per turn, `voice-in/NN.K.<ext>` (K = 1, 2, ... in script order, no plain `NN` file next to them); a line without turn headings keeps `voice-in/NN.<ext>`.

### Pronunciation

`qwen_voice.py` always respells these for the voice only (the script and captions keep the written form): `id` as `I-D`, `ids` as `I-Ds`, `PR` as `P R`, `v8` as `V-eight`. Config `pronunciations` adds to them or replaces one: pass `--say <written>=<spoken>` for each entry. So write `PR 12` in the script, not "P R twelve". A word the voice still gets wrong is fixed with one more `pronunciations` entry, never by respelling the written script.

### Qwen3-TTS (default)

Runs on this Mac (Apple Silicon) with Qwen3-TTS through MLX-Audio. The script text does not leave the machine. It runs from one persistent virtual environment, `<qwen venv>` = `${XDG_CACHE_HOME:-$HOME/.cache}/spec-reel/qwen-venv` (never inside the skill folder or a run folder), built once and then run directly: no uv resolver and no package index on later runs. Two steps, both from the project folder.

1. **Environment check (no network, under a second).**

   ```bash
   "<qwen venv>/bin/python" -c "import importlib.metadata as m, mlx_audio, mlx_audio.tts.utils, soundfile; assert m.version('mlx-audio') == '0.6.1'"
   ```

   Exit 0: voice (step 2). Any failure means the venv is missing, pins another `mlx-audio`, or was left half-built (the check imports what `qwen_voice.py` imports, so that case rebuilds too). Build it in the background, with `voice-env.log` in the project folder. The subshell gives `uv venv` (which may download Python 3.11) the same timeouts and log, and `--clear` replaces an existing venv:

   ```bash
   ( export UV_HTTP_TIMEOUT=1800 UV_HTTP_RETRIES=5
     uv venv --clear --python 3.11 "<qwen venv>" && \
     uv pip install -v --python "<qwen venv>/bin/python" mlx-audio==0.6.1 soundfile ) > voice-env.log 2>&1
   ```

   With `-v` the log gains a line per request, so a log that has not grown for 10 minutes is a stall, and its last lines name the request. Look at it every minute or two. On exit 0, run the check again, then voice. When it fails or stalls, stop and tell the user: "The voice environment did not build: the package index is slow or unreachable (see voice-env.log)." Then offer: wait and retry the same command, or the user's own engine (switch per the voice check below). Do not change the package index.
2. **Voice.** The model download below goes to Hugging Face, not through uv.

   ```bash
   "<qwen venv>/bin/python" <this skill's directory>/scripts/qwen_voice.py . --speaker <config qwen_speaker>
   ```

When the run's voice source is `clone`, add `--clone-audio "<config qwen_clone_audio>" --clone-transcript "<config qwen_clone_transcript>"` (then `--speaker` and `--instruct` are not needed): the lines are voiced in the speaker of that recording, one sentence at a time with a short pause between them. Add `--tempo <config qwen_tempo>` when it is not `1.0`: it slows (below 1) or speeds the voice after generation, without changing pitch.

**Discussion.** Always pass both `--voice A=<voice>` and `--voice B=<voice>`, where `<voice>` is one of the built-in names (`Aiden`, `Ryan`, case as written) or `clone` (it needs the clone flags above). Each turn is voiced in its speaker's voice into `voice-in/NN.K.wav`. A line without turn headings is voiced in A's voice into `voice-in/NN.wav`. A B turn with no `--voice B` fails before any model loads. A built-in speaker and the clone can mix in one run; every model the voices need loads once, before any voice file is replaced. The user's own engine is all-or-nothing: it voices both speakers. `--frames` and `--frames-with` re-voice every turn of a frame, and `--restore` puts back all of its turn files.

Append `--say <written>=<spoken>` for each entry of config `pronunciations`. Add `--instruct "<config qwen_instruct>"` when that value is set. Otherwise pass the run's category `instruct` from `references/categories.md` (a legacy run, with no `category:`, passes nothing and the script uses a calm, conversational narrator). A clone run or an own-engine run takes no instruct. A resume rebuilds the flag from `category:` in `RUN.md`. The first run downloads the model (about 4 GB) into the Hugging Face cache; later runs load it in seconds. It writes `voice-in/NN.wav` for every line (`NN.K.wav` for each turn of a discussion line), or only the lines named with `--frames <N...>` or `--frames-with <word>` (the frames whose spoken text has that word or its plural; pick frames by word, never by grep line numbers).

Before it replaces a file it copies it into `voice-takes/<timestamp>/`. `--restore <timestamp> --frames <N...>` puts a take back (without `--frames`, every file in it); the file it replaces is saved too. Never delete `voice-takes/`.

When it fails because the Mac is not Apple Silicon or MLX-Audio cannot load, stop, say so, and offer the user's own engine instead (switch per the voice check below). A build that is slow or stalled is the environment check's case above, not this one.

### The user's own engine

1. Parse the final `SCRIPT.md` and show the user each line as: frame number, spoken text, target file `voice-in/NN.<ext>` (`NN` is the two-digit frame number; `<ext>` is `wav`, `mp3`, `m4a` or `aiff`). For a discussion line, show each turn with its speaker and its target file `voice-in/NN.K.<ext>`.
2. Get the audio.
   - **The user names a TTS command** (or the config `tts_command` is set; a command named at run time overrides it for that run): write each line's text to a temp file and run the command once per line, one line at a time. `{text_file}` becomes that temp file and `{out}` becomes `voice-in/NN` with no extension; the command supplies its own extension, for example `say -v Samantha -f {text_file} -o {out}.aiff`. In a discussion the command runs once per turn, `{out}` becomes `voice-in/NN.K` and `{speaker}` becomes `A` or `B`. When the command has no `{speaker}`, ask once for a form with `{speaker}`; otherwise the user drops the turn files (yolo: `references/yolo.md`). A line without turn headings (the intro, a Demo line) runs once, with `{out}` = `voice-in/NN` and `{speaker}` = `A`. Spoken text reaches the command only through `{text_file}`, never inline. A command without both placeholders is completed by asking the user, never by putting the text inline. A command never contains a credential: it reads any key itself from an environment variable or a file outside the skill folder. Record in `RUN.md` only that a command was used, never its text.
   - **Otherwise** wait for the user to drop one file per line into `voice-in/`.

### Adopt (both sources)

From the project folder run:

```bash
python3 -I <this skill's directory>/scripts/adopt_voice.py . --pause <config slide_pause_s>
```

It writes `SCRIPT.md` from `user_script.txt`, converts each file to `assets/voice/NN.wav` (44.1 kHz mono; the turn files of a discussion line are joined in order into one WAV, with `TURN_GAP_S`, 0.3 s, of silence between turns), reads its length, gets word timings with `npx hyperframes transcribe`, and writes `audio_meta.json` and `audio_engine_meta.json`. A transcript is remembered by the converted WAV's SHA-256 in `voice-cache/<sha>.json`, so a re-run transcribes only the files that changed. It exits non-zero and lists the lines with a missing file, several files, an unreadable file, or no words (for a discussion line it names the turn, for example `frame 3 turn 2: missing`, and it refuses a plain file next to turn files, or turn files for a line with no turns); no meta file is written then. A re-run keeps any `bgm`, `sfx` and host entries already in the meta files and replaces only `voices`. It writes the script's own words onto the transcript timings, so captions and cues read as scripted, and lists any line where the transcript differs in a way a listener would hear (the transcript is saved in `voice_heard.json`).

### Length check

`adopt_voice.py` compares the voice's total length with `- target:` in `RUN.md`, by the same limits as the final video
check, and prints `warning voice_length` when it is outside. Fix it before you build a scene: later, every cue moves.

- **"re-voice every line with the current --tempo times X":** run `qwen_voice.py` again for all lines with that pace,
  then adopt again. Record the new tempo on the `voice source` line in `RUN.md`; the config stays as it is. Keep the
  run's tempo between 0.9 and 1.1. When it would leave that range, change the words instead.
- **"add" or "cut about N words":** change `user_script.txt` using only points from the approved digest, inside the
  per-line word limits. That re-opens gate 2 (yolo: record it again). Update the same lines' `voiceover` in
  `STORYBOARD.md`, run the script check, re-voice the changed lines and adopt again.
- **The user's own engine:** show the user the length and let them decide.

At most two rounds. When it is still outside, go on and say so in the report.

## Speech check (Qwen3-TTS)

Run `python3 -I <this skill's directory>/scripts/adopt_voice.py . --check-speech`. It lists real differences only: case, spaces and hyphens inside a word, digits for number words, and the respellings are not differences. It applies to the cloned voice exactly as to the built-in speaker. For each listed frame, re-voice it with `qwen_voice.py --frames <N...>` and re-run `adopt_voice.py . --pause <s>`; at most two retake rounds. If a frame still differs, open its `assets/voice/NN.wav` for the user and ask once: keep it, reword the line (re-opens gate 2), or add a `pronunciations` entry and retake. For the own engine, show the list and let the user decide.

## Voice check

```bash
python3 -I <this skill's directory>/scripts/adopt_voice.py . --check
```

It confirms that every frame whose storyboard `voiceover` is non-empty has a voice entry in `audio_meta.json` with an existing WAV and a non-empty `words` list. Silent frames are skipped. `finish.py` runs it; run it by hand after any re-voice.

**On failure:** stop before building. Say: "These scenes have no voice or word timings: <frame list>. Voice source: <Qwen3-TTS | cloned voice | your own engine>." Then offer the other voice source: the default Qwen3-TTS speaker when the clone failed, the user's own engine when Qwen3-TTS failed. On yes: record the new source in `RUN.md`, delete `audio_meta.json`, `audio_engine_meta.json`, `voice-in/`, `voice-cache/` and `assets/voice/`, and continue from the voicing step with the new source. A run never mixes Qwen3-TTS and the user's own engine.

## Review and render: `finish.py`

Each is one command from the project folder; it stops at the first failing step, names it, and prints each step's run time.

```bash
python3 -I <this skill's directory>/scripts/finish.py . --review
python3 -I <this skill's directory>/scripts/finish.py . --final
```

- `--review` (about half a minute): adopt, voice check, `build_index.py`, the blur lint, then `npx hyperframes check --at <times>` and `npx hyperframes snapshot --at <times> --no-end` on the scenes that changed since the last finish run. The times are the last 0.5 s of each changed scene. A scene counts as changed when its WAV hash or its `compositions/<id>.html` modification time differs from the state recorded under `## Finish state` in `RUN.md`, or when `facts.json` changed. An overflow, a lint error or a contrast failure fails the step. Then `scripts/layout_check.py`'s pixel checks run on the new stills (not Frame 1, Demo frames or `number` frames): a stray speck fails the step; a scene that uses little of the frame (`frame_use`, not checked in category B) or shows only its title (`empty_title`) prints a warning. Show the warnings next to the stills (yolo: list them in the report) and fix them by the composition rules in § Scenes. A `frame_use` warning means the scene was not built to its `shot`: rebuild it to those boxes. The layout check also reads the whole video for texts that cover each other; `--review` repeats each such `content_overlap` warning at the end, with the seconds and both selectors, and writes stills of every second of the changed scenes to `review/motion/`. Fix each overlap (§ Scenes, item 12) unless the look overlaps text on purpose. Read the contact sheets in `review/motion/` for what the last still cannot show: an intro where nothing happens, a token that lands with no answer, a close-up that cuts in, a half-empty frame. `--review` also renders a small draft (`review/draft.mp4`) and prints a `near_empty` warning for every moment when the content covers less than 30% of the frame for 0.2 s or longer, usually just after a cut or during a zoom. Fix each one before showing the stills: open the scene on the diagram as the last scene left it (§ Scenes, items 7 and 8), or keep the other parts at about 0.25 opacity until the close-up's detail is in (item 13). Keep a warning only when the pause is on purpose, and say so. An empty box is not content: a box is on screen only with its icon or text in it, so never close a gap with a blank placeholder. Before showing the stills, review them against the look. Check each still against `SPEC.md`'s BANNED line and the "Tells for this type" in `<hyperframes dir>/references/types/explainer.md`: a slide of bullets, icons in circles, three cards in a row, the whole diagram at once, the narrator's sentence on screen word for word, every element fading and rising. Fix each one found, run `--review` again, at most two rounds. Also check, for every scene: each text block stays on screen at least max(1 s, 0.3 s per word); no still shows a fallback font; the last frame holds the final scene with nothing animating. A default you find that BANNED lacks goes on `SPEC.md`'s BANNED line. The stills are in `review/snapshots/`: show them to the user and name what was fixed. This is the review loop: no full render.
- `--final` (one render): adopt, voice check, build, the blur lint, `npx hyperframes render . -o renders/video.raw.mp4`, then `renders/video.mp4` from it with the loudness normalized to -16 LUFS (`scripts/qc_video.py --normalize`), the video QC (`qc_video.py --check <target>`: H.264 `yuv420p` at 1920x1080, an audio stream, no black span of 0.5 s or more, length within 12% of the target), the cover, and the sync, QC and cover lines appended to `RUN.md`. The target comes from `- target:` under Answers in `RUN.md` (seconds, or a range like `60-90`; yolo: `75`), or `--target`.

The cover: chat apps and most players show a video's first frame as the thumbnail, and a raw render starts on a fade. `--final` pulls a frame about 60% through Frame 1's voice (the title fully on screen) into `renders/cover.jpg` and overlays it on frame 0 only; the length and the audio stay the same. Look at `renders/cover.jpg`; when the title is still animating in or a transition shows, move the time by 0.3 seconds and make it again by hand with `ffmpeg -ss <s> -i renders/video.raw.mp4 -frames:v 1 -q:v 2 renders/cover.jpg` and the same overlay filter.

Speed, measured on a 3-minute, 17-scene video: with CSS blur filters the render took 3 m 30 s to 3 m 54 s (screenshot capture); without them, fast capture takes 1 m 55 s on one worker, and 45 s with `HF_DE_PARALLEL_ROUTER=true`, which `finish.py` sets for the render (same frames, PSNR 72 dB). The render log must not hold a `fast capture falls back to screenshot capture` line; when it does, a scene breaks fast capture: look for a callback that edits the page. WebGL always falls back (`webgl-context detected`), so the fast-capture lint fails it. Any other fallback makes `look_samples.py` print "slower render" next to that look. Transcription uses Whisper `medium.en` explicitly (`--engine whisper`): Parakeet was no faster on this video (42 s against 43 s for 17 files) and misheard more words. Segmented capture (`HF_SEGMENTED_CAPTURE`, `--resume`) failed on this video (`suspect small frame`), so it is not used. On HyperFrames 0.8.209, a 4-minute, 15-scene `swiss` run: `clipPath` wipes put their frames on screenshot capture and held the render to one worker (200 s); `HF_FAST_CAPTURE_INTERVAL_SS=false`, which `finish.py` also sets, keeps them on fast capture at 3 workers (63 s, lowest frame 53.5 dB against the default). A `mix-blend-mode` sends the whole render to screenshot capture (118 s), so the lint fails it, with backdrop filters, drop shadows and tweens of mask or 3D properties.

A sync difference above 2 seconds (voice total against the MP4's length) is written to `RUN.md` with a note; report it to the user before marking the run `done`. A QC failure does not stop `--final`: it records `qc: fail` in `RUN.md`, still adds the cover, and exits non-zero at the end. Report it to the user before marking the run `done`. Any other failing step stops the command; `SKILL.md` § Scenes says which failures to fix without asking.

## After the render

1. Write `renders/share-copy.txt`: one to three sentences to post with the video in a team channel, for the run's audience and intent. Every claim in it comes from the approved digest; it names no customer or person and carries no personal data, link to an internal page or credential. Plain words, no "excited to share". Check it against `references/style.md` and fix what fails. A fact in it that lives in `facts.json` is written `{{key}}` in `renders/share-copy.template.txt` instead, so `finish.py --final` keeps it in step.
2. Set `RUN.md` stage to `done`.
3. Report: the MP4 path, its length, the sync difference, the QC result, the cover time, the caption text, and the frame ids, so the user can ask for a single-scene change or a caption edit.

## Change requests

A change request at the preview rebuilds only the scenes the user names, plus any scene whose length changes. It never starts a full render. "Another look" re-opens gate 3 (three new looks, or changes to one with `look_samples.py --look <folder>`), and then every scene is rebuilt.

1. Edit the named `compositions/<id>.html`. When a scene's spoken text changed: update that line in `user_script.txt` only, record its new SHA-256 and the change time in `RUN.md` as the user's approval of that edit, re-voice it (Qwen3-TTS: `--frames <N>`, or `--frames-with <word>` for a pronunciation fix; own engine: replace `voice-in/NN.<ext>`, or `voice-in/NN.K.<ext>` for each turn of a discussion line).
2. Run `finish.py . --review`. Show the stills of the changed scenes. A length change moves every later scene; the cues follow the words, so only a scene whose own words changed needs editing.
3. Run the claim check on the changed scenes.
4. Render with `finish.py . --final` only after the user approves, or once at the end in yolo mode.

**A change that brings a new source** (a link or file the digest did not use):

1. Save it under `sources/` per `references/sources.md` (next number, same format).
2. Add its points to the digest (`capture/extracted/visible-text.txt`) with their status tags; a fact it lacks is `[NEED: ...]`.
3. Record the re-opened gate 1 in `RUN.md` under `## Approvals`: the time and the new SHA-256 (interactive: the user approves the extended digest; yolo: `auto (yolo)`).
4. Rewrite the affected script lines (gate 2 re-opens for them), re-voice them, rebuild the scenes, run the claim check on the changed frames.

Every voice generation in a run, including re-voicing, goes through the run's chosen voice source. A run never mixes Qwen3-TTS and the user's own engine (a built-in speaker and the clone may share a discussion).
