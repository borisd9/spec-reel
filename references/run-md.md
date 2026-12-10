# RUN.md

Every run folder has a `RUN.md` that records its stage, its answers and each approval. `SKILL.md` § Start or resume says when it is written and read.

## Template

```markdown
# Run <folder name>

stage: sources            # sources | digest | script | look | scenes | done

## Answers
- hyperframes: <path of the HyperFrames skill folder>
- sources: <links or paths as given>
- audience: ...
- intent: ...
- length: ...
- target: <seconds, or a range like 60-90; yolo: 75>
- voice source: qwen (speaker) | clone | own | discussion   tempo: <qwen_tempo>   (own: whether a tts_command was used, never its text)
- format: narration | discussion (A: Aiden|Ryan|clone|own, B: Aiden|Ryan|clone|own)   (a resume rebuilds the `--voice` flags from this)
- pause: <slide_pause_s>s   captions: off | on
- category: A | B | C   (absent in runs made before categories: the old jobs)
- mode: interactive | yolo

## Sources
- sources/01-<slug>.md  <original link>

## Demo
- public/demo-01.<ext>  <original link or path>  <length for a recording>   (or: skipped)

## Approvals
- gate 1 (digest): <time>  category <A|B|C>  sha256 <hash of capture/extracted/visible-text.txt>
- gate 2 (script): <time>  sha256 <hash of user_script.txt>
- gate 3 (look): <time>  <look name>  sha256 <hash of looks/<pick>/LOOK.md>

## Render
- voice total: <s>  storyboard padding: <s>  MP4: <s>  difference: <s>
- claim check: <n> lines, fixed <frame ids | none>
- qc: pass | <problems>
- cover: <s>
```

## Resume

Reuse the recorded `hyperframes` path after checking that it still exists; when it does not, search again. Before continuing, compare each approved file's SHA-256 with the one in `RUN.md`. When one differs, tell the user which file changed and re-open its gate: a changed digest re-opens gate 1 and then gate 2; so does a `category:` under `## Answers` that differs from the one on the gate 1 approval line, or a request for another category, because the arc and the digest headings depend on it; a changed `looks/<pick>/LOOK.md` re-opens gate 3 and then rebuilds every scene; a changed `user_script.txt` re-opens gate 2 and keeps the picked look (the intro scene is rebuilt in it when line 1 changed; no new samples).
