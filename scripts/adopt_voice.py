#!/usr/bin/env python3
"""Adopt narration files (Qwen3-TTS or the user's own engine) into a HyperFrames project.

    python3 -I adopt_voice.py <project_dir>                 # voice-in/NN.<ext> -> assets/voice/NN.wav + meta
                                                            # (a discussion line has voice-in/NN.K.<ext>, one file per
                                                            # turn, joined with TURN_GAP_S of silence between turns)
                                                            # (SCRIPT.md is first written from user_script.txt; a file
                                                            # already transcribed is read from voice-cache/)
    python3 -I adopt_voice.py <project_dir> --pause 1.0     # same, with 1.0 s of silence after every line but the last
                                                            # (adopting warns when the voice's total length misses
                                                            # RUN.md's `- target:` and says how to fix it)
    python3 -I adopt_voice.py <project_dir> --check-speech  # lines whose transcript differs from SCRIPT.md (voice_heard.json)
    python3 -I adopt_voice.py <project_dir> --check         # every narrated frame has a voice, a WAV and words
    python3 -I adopt_voice.py <project_dir> --check-script  # SCRIPT.md is regenerated from user_script.txt; the script
                                                            # and storyboard open with the title intro,
                                                            # and every public/demo-* file has its Demo line and frame,
                                                            # and every other frame has a scene_job;
                                                            # and its turn headings name A or B, have text, and are
                                                            # covered by the **Voices:** line;
                                                            # warns about words the voice may misread

Standard library only. ffmpeg, ffprobe and `npx hyperframes transcribe` are reached through
three small functions that tests replace.
"""
import difflib
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qc_video import LENGTH_TOLERANCE, length_problem, parse_target, run_target  # noqa: E402

EXTS = (".wav", ".mp3", ".m4a", ".aiff")
WHISPER_MODEL = "medium.en"
# Heading and spoken-text rules of the script files (the HyperFrames audio engine reads the same shape).
SCRIPT_HEADING = re.compile(r"^#{2,3}\s+.*?\(frame\s+(\d+)\)", re.I)
SCRIPT_TEXT = re.compile(r"^(?: {4,}|\t)(.+)$")
FRAME_RE = re.compile(r"^#{2,3}\s+(?:frame|beat|scene)\b.*?(\d+)", re.I)
VOICEOVER_RE = re.compile(r"^\s*[-*]\s+(?:voiceover|vo|voice_over|narration)\s*:\s*(.+?)\s*$", re.I)
INTRO_HEADING = re.compile(r"^#{2,3}\s+line\s+1\s+\W+\s*intro\s*\(frame\s+1\)", re.I | re.M)
TITLE_RE = re.compile(r"^\s*[-*]\s+on_screen_title\s*:\s*(.+?)\s*$", re.I)
MAX_INTRO_WORDS = 20
MAX_LINE_WORDS = 30
ANNOUNCE = re.compile(r"(?i)\b(this is a|this video|quick tour|deep dive)\b")
LINE_LABEL = re.compile(r"^#{2,3}\s+line\s+(\d+)\s+\W+\s*(.*?)\s*\(frame\s+\d+\)\s*$", re.I | re.M)
DELIVERY_RE = re.compile(r"^\*\*Delivery:\*\*\s*(.*?)\s*$", re.I | re.M)
# Discussion lines: `### Turn — A|B` headings under a line; the turn files are voice-in/NN.K.<ext>.
TURN_HEADING = re.compile(r"^#{3}\s+turn\s+\W+\s*([AB])\s*$", re.I)
TURN_ANY = re.compile(r"^#{3}\s+turn\b", re.I)
VOICES_RE = re.compile(r"^\*\*Voices:\*\*\s*(.+?)\s*$", re.I | re.M)
TURN_GAP_S = 0.3  # silence between two turns of one line
WORDS_PER_MINUTE = 175  # measured on the Aiden voice: 173 to 183 over six runs
TEMPO_STEP = (0.9, 1.1)  # the pace changes that fix a small length miss; a larger one is fixed with words
UNKNOWN_SPEAKER = "?"  # the speaker of a turn heading that names neither A nor B
VOICE_STEM = re.compile(r"(\d+)(?:\.(\d+))?")  # voice-in file stem: frame, then the turn of a discussion line
DEMO_HEADING = re.compile(r"^#{2,3}\s+line\s+\d+\s+\W+\s*demo\s*\(frame\s+\d+\)", re.I | re.M)
ASSETS_RE = re.compile(r"^\s*[-*]\s+asset_candidates\s*:\s*(.+?)\s*$", re.I)
SCENE_JOBS = ("why", "change", "proof", "next")
# Per category, its jobs in arc order as (job, required, fields the card must carry). references/categories.md lists
# the same jobs, and a structure test keeps the two equal.
CATEGORY_JOBS = {
    "A": (("question", True, ()), ("mechanism", True, ()), ("change", False, ("before", "after")),
          ("edge", False, ()), ("remember", True, ())),
    "B": (("why", True, ()), ("picture", True, ()), ("mapping", True, ("picture", "real")), ("takeaway", True, ())),
    "C": (("progress", True, ("number",)), ("plans", True, ()), ("problems", False, ())),
}
CATEGORY_RE = re.compile(r"^[ \t]*[-*][ \t]+category[ \t]*:[ \t]*(.*?)[ \t]*$", re.I | re.M)
SHAPES = ("number", "myth", "before-after", "converge", "network", "chosen", "steps", "screenshot", "quote", "chapter")
# Respelled for the voice only (the written script and SCRIPT.md keep the written form). The config `pronunciations`
# setting is merged over this by the caller.
BUILTIN_RESPELLINGS = {"id": "I-D", "ids": "I-Ds", "PR": "P R", "v8": "V-eight"}
# A frame's `shot` line: the share of the frame the box around its parts, and the parts together, must cover. The
# first catches one thin row of boxes, the second a few small boxes in the corners.
SHOT_FILL_MIN = 0.60
SHOT_PARTS_MIN = 0.25
FRAME_W, FRAME_H = 1920, 1080
SAFE_BOX = (96, 54, 1824, 1026)
SHOT_PART = re.compile(r"(.+?)\s+(\d+),(\d+)\s+(\d+)x(\d+)")
CARD_RE = re.compile(r"^\s*[-*]\s+(scene_job|before|after|shape|picture|real|number|shot)\s*:\s*(.+?)\s*$", re.I)


def run_category(p):
    """Run folder -> "A", "B" or "C" from RUN.md's `- category:` line; None when there is no RUN.md, no such line, or an empty value."""
    run_md = p / "RUN.md"
    m = CATEGORY_RE.search(run_md.read_text()) if run_md.exists() else None
    if not m or not m.group(1):
        return None
    if m.group(1).upper() not in CATEGORY_JOBS:
        raise ValueError("RUN.md: category must be A, B or C")
    return m.group(1).upper()


def parse_script(md):
    """SCRIPT.md or user_script.txt -> [(frame, spoken text)], one entry per heading (text may be empty)."""
    out = []
    for line in md.splitlines():
        h = SCRIPT_HEADING.match(line)
        if h:
            out.append([int(h.group(1)), ""])
            continue
        if not out or re.match(r"^\s*\*\*", line):
            continue
        m = SCRIPT_TEXT.match(line)
        if m:
            out[-1][1] = (out[-1][1] + " " + m.group(1).strip()).strip()
    return [(f, t) for f, t in out]


def scan_turns(md):
    """-> ({frame: [(speaker, text), ...]}, problems). A heading that does not name A or B has speaker UNKNOWN_SPEAKER."""
    turns, problems, loose, frame = {}, [], set(), None
    for line in md.splitlines():
        h = SCRIPT_HEADING.match(line)
        if h:
            frame = int(h.group(1))
            continue
        if frame is None:
            continue
        t = TURN_HEADING.match(line)
        if t or TURN_ANY.match(line):
            if not t:
                problems.append(f"frame {frame}: turn heading must name speaker A or B: {line.strip()}")
            turns.setdefault(frame, []).append([t.group(1).upper() if t else UNKNOWN_SPEAKER, ""])
            continue
        m = SCRIPT_TEXT.match(line)
        if m and not re.match(r"^\s*\*\*", line):
            if frame in turns:
                turns[frame][-1][1] = (turns[frame][-1][1] + " " + m.group(1).strip()).strip()
            else:
                loose.add(frame)
    problems += [f"frame {f}: text before its first turn" for f in sorted(loose & turns.keys())]
    problems += [f"frame {f} turn {i}: no text" for f, ts in sorted(turns.items())
                 for i, (_, text) in enumerate(ts, 1) if not text]
    return {f: [tuple(t) for t in ts] for f, ts in turns.items()}, problems


def parse_turns(md):
    """SCRIPT.md or user_script.txt -> {frame: [(speaker, text), ...]}, only for frames that have turn headings."""
    return scan_turns(md)[0]


def turn_problems(md):
    """The discussion rules the code can check: speakers, text, and a **Voices:** line that names each speaker."""
    turns, problems = scan_turns(md)
    if not any(TURN_ANY.match(line) for line in md.splitlines()):
        return problems
    voices = VOICES_RE.search(md)
    if not voices:
        return problems + ["user_script.txt has turn headings but no '**Voices:** A — <voice>; B — <voice>' line"]
    named = {x.upper() for x in re.findall(r"(?:^|;)\s*([AB])\b", voices.group(1), re.I)}
    missing = sorted({s for ts in turns.values() for s, _ in ts} - named - {UNKNOWN_SPEAKER})
    return problems + ([f"turn speaker(s) {', '.join(missing)} missing from the **Voices:** line"] if missing else [])


def label_runs(md):
    """One problem per window of three lines in a row whose labels share a prefix; Demo lines are skipped."""
    kept = [(int(n), label.split(":", 1)[0].strip().lower()) for n, label in LINE_LABEL.findall(md)
            if label.strip().lower() != "demo"]
    return [f'frames {a} to {c}: three lines in a row start with "{x}"; merge them or vary the labels'
            for (a, x), (_, y), (c, z) in zip(kept, kept[1:], kept[2:]) if x == y == z]


def flat_delivery(md):
    """The shared **Delivery:** value when at least 3 lines all carry the same one, else None."""
    values = {v.strip().rstrip(".").lower() for v in DELIVERY_RE.findall(md)}
    return values.pop() if len(values) == 1 and len(DELIVERY_RE.findall(md)) >= 3 else None


def narrated_frames(storyboard_md):
    """STORYBOARD.md -> sorted frame numbers whose voiceover is non-empty."""
    frames, cur = {}, None
    for line in storyboard_md.splitlines():
        h = FRAME_RE.match(line)
        if h:
            cur = int(h.group(1))
            frames.setdefault(cur, False)
            continue
        m = VOICEOVER_RE.match(line)
        if cur is not None and m and m.group(1).strip().strip("\"'").strip():
            frames[cur] = True
    return sorted(f for f, narrated in frames.items() if narrated)


def intro_title(storyboard_md):
    """STORYBOARD.md -> frame 1's `on_screen_title`, or "" when it has none."""
    cur = None
    for line in storyboard_md.splitlines():
        h = FRAME_RE.match(line)
        if h:
            cur = int(h.group(1))
            continue
        m = TITLE_RE.match(line)
        if cur == 1 and m and m.group(1).strip("\"'").strip():
            return m.group(1).strip("\"'").strip()
    return ""


def named_assets(storyboard_md):
    """STORYBOARD.md -> basenames named in any frame's asset_candidates ("public/a.mp4 — desc; ...")."""
    names = set()
    for line in storyboard_md.splitlines():
        m = ASSETS_RE.match(line)
        if m:
            names.update(Path(re.split(r"\s+[—–-]\s+", seg)[0].strip()).name for seg in m.group(1).split(";"))
    return names


def scene_cards(storyboard_md):
    """STORYBOARD.md -> {frame: {"scene_job"|"before"|"after"|"shape"|"shot": value, "demo": True when it names a public/demo-* file}}."""
    cards, cur = {}, None
    for line in storyboard_md.splitlines():
        h = FRAME_RE.match(line)
        if h:
            cur = cards.setdefault(int(h.group(1)), {})
            continue
        c, a = CARD_RE.match(line), ASSETS_RE.match(line)
        if cur is not None and c and c.group(2).strip("\"'").strip():
            cur[c.group(1).lower()] = c.group(2).strip("\"'").strip().lower()
        if cur is not None and a and re.search(r"public/demo-", a.group(1)):
            cur["demo"] = True
    return cards


def shot_problems(text):
    """What is wrong with a frame's `shot` value, "<name> x,y WxH; ..." (None when the frame has none)."""
    pieces = [x.strip() for x in (text or "").split(";") if x.strip()]
    if not pieces:
        return ["STORYBOARD.md has no shot"]
    parts = []
    for piece in pieces:
        m = SHOT_PART.fullmatch(piece)
        x, y, w, h = map(int, m.groups()[1:]) if m else (0, 0, 0, 0)
        if not w or not h:
            return [f'shot part "{piece}" is not "<name> x,y WxH"']
        parts.append((m.group(1), x, y, x + w, y + h))
    left, top, right, bottom = SAFE_BOX
    problems = [f'shot part "{name}" leaves the action-safe box (x {left}-{right}, y {top}-{bottom})'
                for name, x0, y0, x1, y1 in parts if x0 < left or y0 < top or x1 > right or y1 > bottom]
    width = max(q[3] for q in parts) - min(q[1] for q in parts)
    height = max(q[4] for q in parts) - min(q[2] for q in parts)
    fill = width * height / (FRAME_W * FRAME_H)
    if fill < SHOT_FILL_MIN:
        problems.append(f"shot covers {fill:.0%} of the frame ({width}x{height}), at least {SHOT_FILL_MIN:.0%} wanted: "
                        "make the parts taller or lay them out in two rows")
    used = sum((x1 - x0) * (y1 - y0) for _, x0, y0, x1, y1 in parts) / (FRAME_W * FRAME_H)
    if used < SHOT_PARTS_MIN:
        problems.append(f"shot parts cover {used:.0%} of the frame, at least {SHOT_PARTS_MIN:.0%} wanted: "
                        "make them larger")
    return problems


def progress_bar(done, total, width=20, percent=False):
    """'███████░░░░░░░░░░░░░ 7/20' style bar, or '... 35%' with percent."""
    if total <= 0:
        return "░" * width + " 0/0"
    filled = min(width, max(0, round(width * done / total)))
    return "█" * filled + "░" * (width - filled) + (f" {done}%" if percent else f" {done}/{total}")


def words_of(text):
    return re.sub(r"[^\w\s]", " ", text.lower().replace("'", "")).split()


def respell(text, pairs):
    """Whole-word, case-sensitive WRITTEN -> SPOKEN replacements, for the text sent to the TTS engine only."""
    for written, spoken in dict(pairs).items():
        text = re.sub(r"(?<!\w)" + re.escape(written) + r"(?!\w)", lambda _: spoken, text)
    return text


def unrespell(text, pairs=BUILTIN_RESPELLINGS):
    """The reverse: SPOKEN -> WRITTEN (case-insensitive; a hyphen also matches a space), for the checks."""
    for written, spoken in dict(pairs).items():
        pattern = re.escape(spoken).replace(r"\-", r"[-\s]?")
        text = re.sub(r"(?<!\w)" + pattern + r"(?!\w)", lambda _: written, text, flags=re.I)
    return text


def spoken_word_count(text):
    """Written words, not spoken ones: "P R" counts as the one word "PR", a hyphenated word as one, and bare
    punctuation (a spaced dash) as none."""
    return sum(1 for tok in unrespell(text).split() if re.search(r"[^\W_]", tok))


# --- one owner per fact and per script ------------------------------------------------------

def load_facts(p):
    """facts.json (flat {key: text}) or {}."""
    f = Path(p) / "facts.json"
    return json.loads(f.read_text()) if f.exists() else {}


def fill_facts(text, facts):
    """{{key}} -> facts[key]. ValueError names a key facts.json lacks."""
    def one(m):
        if m.group(1) not in facts:
            raise ValueError(f"facts.json has no '{m.group(1)}' (named as {{{{{m.group(1)}}}}})")
        return str(facts[m.group(1)])
    return re.sub(r"\{\{(\w+)\}\}", one, text)


def sync_script(p):
    """SCRIPT.md is generated: user_script.txt with its {{facts}} filled. Nothing to do without user_script.txt."""
    src = Path(p) / "user_script.txt"
    if src.exists():
        (Path(p) / "SCRIPT.md").write_text(fill_facts(src.read_text(), load_facts(p)))


NUMBER_WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
               "sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n):
    """45 -> "fortyfive", 318 -> "threehundredeighteen" (one run of letters, so spacing never matters)."""
    if n < 20:
        return NUMBER_WORDS[n]
    if n < 100:
        return TENS[n // 10] + (NUMBER_WORDS[n % 10] if n % 10 else "")
    if n < 1000:
        return NUMBER_WORDS[n // 100] + "hundred" + (number_words(n % 100) if n % 100 else "")
    if n < 1_000_000:
        return number_words(n // 1000) + "thousand" + (number_words(n % 1000) if n % 1000 else "")
    return str(n)


def canon(text, pairs=BUILTIN_RESPELLINGS):
    """What a listener cannot tell apart: case, spaces, hyphens, digits vs number words, the respellings."""
    text = unrespell(text, pairs).lower().replace("%", " percent")
    text = re.sub(r"\ba (?=hundred|thousand|million)", "one ", text)
    return re.sub(r"[^a-z]", "", re.sub(r"\d+", lambda m: number_words(int(m.group())), text))


# Words Qwen3-TTS tends to misread: it spells a lowercase acronym out, reads an identifier as one blob, and trips
# on digits stuck to letters.
RISKY = (
    (lambda t: "_" in t or ("-" in t and re.search(r"\d", t)), "an identifier; write it as plain words"),
    (lambda t: re.search(r"[A-Za-z]\d|\d[A-Za-z]", t), "digits stuck to letters; add a respelling"),
    (lambda t: t.isalpha() and t.islower() and len(t) <= 4 and not re.search(r"[aeiouy]", t),
     "a lowercase acronym; write it in capitals or add a respelling"),
)


def risky_tokens(text, pairs=BUILTIN_RESPELLINGS):
    """[(token, why)] for words in the spoken text that the voice may misread. Respelled words are not listed."""
    out = []
    for tok in respell(text, pairs).split():
        tok = tok.strip(".,;:!?()\"'")
        out += [(tok, why) for test, why in RISKY if tok and test(tok)][:1]
    return out


# --- the three replaceable external calls -------------------------------------------------

def to_wav(srcs, dst, pad_s=0.0):
    """One 44.1 kHz mono WAV from the source files in order: TURN_GAP_S of silence between them, pad_s at the end."""
    if len(srcs) == 1:
        pad = ["-af", f"apad=pad_dur={pad_s}"] if pad_s > 0 else []
        cmd = ["-i", str(srcs[0]), "-ar", "44100", "-ac", "1", *pad]
    else:
        gap = f",apad=pad_dur={TURN_GAP_S}"
        legs = [f"[{i}:a]aformat=sample_rates=44100:channel_layouts=mono{gap if i < len(srcs) - 1 else ''}[a{i}]"
                for i in range(len(srcs))]
        tail = f",apad=pad_dur={pad_s}" if pad_s > 0 else ""
        graph = ";".join(legs) + ";" + "".join(f"[a{i}]" for i in range(len(srcs))) \
            + f"concat=n={len(srcs)}:v=0:a=1{tail}[out]"
        cmd = [x for s in srcs for x in ("-i", str(s))] + ["-filter_complex", graph, "-map", "[out]",
                                                          "-ar", "44100", "-ac", "1"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd, str(dst)], check=True, capture_output=True, text=True)


def probe_duration(wav):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)],
                       check=True, capture_output=True, text=True)
    return float(r.stdout.strip())


def transcribe(wav):
    """Word timings through the same call the HyperFrames audio engine makes. [{text, start, end}]"""
    wav = Path(wav).resolve()
    with tempfile.TemporaryDirectory(prefix="hf-trans-") as td:
        # wav sits at <project>/assets/voice/NN.wav
        subprocess.run(["npx", "hyperframes", "transcribe", str(wav), "--engine", "whisper", "--model", WHISPER_MODEL, "--dir", td],
                       check=True, capture_output=True, text=True, cwd=wav.parents[2])
        arr = json.loads((Path(td) / "transcript.json").read_text())
    return [{"text": w.get("text", w.get("word", "")), "start": w["start"], "end": w["end"]} for w in arr]


def cached_transcribe(p, wav, transcribe):
    """transcribe(wav), remembered by the WAV's SHA-256 in voice-cache/<sha>.json: an unchanged file is never
    transcribed twice. Returns (words, True when it came from the cache)."""
    f = Path(p) / "voice-cache" / f"{hashlib.sha256(Path(wav).read_bytes()).hexdigest()}.json"
    if f.exists():
        return json.loads(f.read_text()), True
    words = transcribe(wav)
    if words:
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(words))
    return words, False


# --- script words on transcript timings ---------------------------------------------------

def _norm(tok):
    return re.sub(r"[^\w]", "", tok.lower().replace("'", ""))


def _opcodes(script_text, heard):
    a = [_norm(t) for t in script_text.split()]
    b = [_norm(h["text"]) for h in heard]
    return difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()


def align_words(script_text, heard):
    """The script's own tokens on the transcript's timings: [{text, start, end}], one per script token."""
    toks = script_text.split()
    out, last_end = [], None
    for tag, i1, i2, j1, j2 in _opcodes(script_text, heard):
        n, k = i2 - i1, j2 - j1
        if tag == "insert":  # heard words the script does not have
            continue
        if tag == "delete":  # script words nobody said: zero-length, right after the previous word
            at = last_end if last_end is not None else (heard[j1]["start"] if j1 < len(heard) else 0.0)
            out += [{"text": t, "start": at, "end": at} for t in toks[i1:i2]]
            continue
        if n == k:
            spans = [(h["start"], h["end"]) for h in heard[j1:j2]]
        else:  # unequal replace: spread the heard span evenly over the script tokens
            s, e = heard[j1]["start"], heard[j2 - 1]["end"]
            spans = [(s + d * (e - s) / n, s + (d + 1) * (e - s) / n) for d in range(n)]
        out += [{"text": t, "start": s, "end": e} for t, (s, e) in zip(toks[i1:i2], spans)]
        last_end = out[-1]["end"]
    return out


def speech_diffs(script_text, heard, pairs=BUILTIN_RESPELLINGS):
    """[(want, got)] where what was heard differs from the script. Differences a listener cannot hear are not
    diffs: case, spaces and hyphens inside a word ("PR412" for "PR 412"), digits for number words, respellings."""
    toks = script_text.split()
    diffs = []
    for tag, i1, i2, j1, j2 in _opcodes(script_text, heard):
        if tag == "equal":
            continue
        want, got = " ".join(toks[i1:i2]), " ".join(h["text"].strip() for h in heard[j1:j2])
        if want and got and canon(want, pairs) == canon(got, pairs):
            continue
        diffs.append((want, got))
    return diffs


def diff_lines(frame, text, heard):
    return [f'frame {frame}: heard "{got}" for "{want}"' for want, got in speech_diffs(text, heard)]


# --- modes ---------------------------------------------------------------------------------

def fail(lines):
    print("\n".join(lines), file=sys.stderr)
    return 1


def audio_files(voice_in, frame):
    """The audio files voice-in/ holds for one frame: NN.<ext>, or NN.K.<ext> for each turn of a discussion line."""
    return [f for f in voice_in.glob(f"{frame:02d}.*") if f.suffix.lower() in EXTS] if voice_in.is_dir() else []


def voice_sources(vin, frame, k):
    """The voice-in files of one frame, in turn order: ([files], [problems]). k = the frame's turns in the script
    (0 = the frame is one file, voice-in/NN.<ext>; else one file per turn, voice-in/NN.K.<ext>)."""
    nn = f"{frame:02d}"
    plain, turns = [], {}
    for f in audio_files(vin, frame):
        m = VOICE_STEM.fullmatch(f.stem)
        if m and m.group(2) is None:
            plain.append(f)
        elif m:
            turns.setdefault(int(m.group(2)), []).append(f)

    def names(files):
        return ", ".join(sorted(f.name for f in files))

    problems = []
    if k:
        slots = [(f" turn {i}", f"{nn}.{i}", turns.get(i, [])) for i in range(1, k + 1)]
        if plain:
            problems.append(f"frame {frame}: has {names(plain)} but the script has turns")
        beyond = [f for i, fs in turns.items() if i > k for f in fs]
        if beyond:
            problems.append(f"frame {frame}: turn file(s) {names(beyond)} beyond the script's {k} turns")
    else:
        slots = [("", nn, plain)]
        if turns:
            problems.append(f"frame {frame}: has turn files but no turns in the script")
    srcs = []
    for tag, stem, files in slots:
        if len(files) == 1:
            srcs += files
        else:
            why = "several files" if files else "missing"
            problems.append(f"frame {frame}{tag}: {why} "
                            f"({names(files) or '|'.join(f'voice-in/{stem}{e}' for e in EXTS)})")
    return srcs, problems


def length_note(total_s, silence_s, target_text):
    """What to do about a voice whose length misses the target, or None when it fits or there is no target."""
    target = parse_target(target_text) if target_text is not None else None
    problem = target and length_problem(total_s, target)
    if not problem:
        return None
    low, high = target
    # aim 3% inside the crossed limit, so the new take does not land on the edge
    aim = low * (1 - LENGTH_TOLERANCE) * 1.03 if total_s < low else high * (1 + LENGTH_TOLERANCE) * 0.97
    if aim > silence_s:
        factor = (total_s - silence_s) / (aim - silence_s)  # tempo changes the speech, not the pauses
        if TEMPO_STEP[0] <= factor <= TEMPO_STEP[1]:
            return f"{problem}: re-voice every line with the current --tempo times {factor:.2f}"
    words = round(abs((low + high) / 2 - total_s) / 60 * WORDS_PER_MINUTE)
    verb, where = ("add", "to") if total_s < low else ("cut", "from")
    return f"{problem}: {verb} about {words} words {where} the script"


def adopt(p, to_wav, probe_duration, transcribe, pause_s=0.0):
    try:
        sync_script(p)
    except ValueError as e:
        return fail([str(e)])
    script = p / "SCRIPT.md"
    if not script.exists():
        return fail([f"SCRIPT.md not found in {p}"])
    md = script.read_text()
    lines = parse_script(md)
    if not lines:
        return fail(["SCRIPT.md has no '(Frame N)' headings"])
    turns = parse_turns(md)
    last_frame = max(f for f, _ in lines)
    problems, voices, heard_by_frame, cached = [], [], {}, 0
    (p / "assets/voice").mkdir(parents=True, exist_ok=True)
    for frame, text in lines:
        nn = f"{frame:02d}"
        if not text:
            problems.append(f"frame {frame}: heading has no spoken text")
            continue
        found, bad = voice_sources(p / "voice-in", frame, len(turns.get(frame, [])))
        if bad:
            problems += bad
            continue
        names = ", ".join(f.name for f in found)
        dst = p / "assets/voice" / f"{nn}.wav"
        try:
            to_wav(found, dst, pad_s=pause_s if frame != last_frame else 0.0)
            duration = probe_duration(dst)
            words, hit = cached_transcribe(p, dst, transcribe)
            cached += hit
        except Exception as e:  # ffmpeg, ffprobe or transcribe failed on this file
            problems.append(f"frame {frame}: unreadable ({names}): {e}")
            continue
        if not words:
            problems.append(f"frame {frame}: no words found in {names}")
            continue
        heard_by_frame[str(frame)] = [{"text": w["text"], "start": round(w["start"], 3), "end": round(w["end"], 3)}
                                      for w in words]
        voices.append({"frame": frame, "path": f"assets/voice/{nn}.wav", "duration_s": round(duration, 3),
                       "words": [{"id": f"w{i}", "text": w["text"], "start": round(w["start"], 3),
                                  "end": round(w["end"], 3)} for i, w in enumerate(align_words(text, words))]})
    if problems:
        return fail(problems)
    # Both files, one pass; an existing file keeps everything except `voices`.
    for name, key in (("audio_meta.json", "frame"), ("audio_engine_meta.json", "id")):
        f = p / name
        meta = json.loads(f.read_text()) if f.exists() else {"bgm": None, "bgm_pending": False, "voices": [], "sfx": []}
        # audio_meta.json keys a voice by `frame` (int); the engine sidecar by `id` ("NN")
        meta["voices"] = [{key: v["frame"] if key == "frame" else f"{v['frame']:02d}",
                           **{k: x for k, x in v.items() if k != "frame"}} for v in voices]
        f.write_text(json.dumps(meta, indent=2))
    (p / "voice_heard.json").write_text(json.dumps(heard_by_frame, indent=2))
    print(f"adopted {len(voices)} voice file(s) ({len(voices) - cached} transcribed, {cached} from voice-cache/)"
          " -> audio_meta.json, audio_engine_meta.json")
    silence = pause_s * (len(voices) - 1) + TURN_GAP_S * sum(len(t) - 1 for t in turns.values())
    if note := length_note(sum(v["duration_s"] for v in voices), silence, run_target(p)):
        print(f"warning voice_length: {note}")
    diffs = [d for frame, text in lines for d in diff_lines(frame, text, heard_by_frame[str(frame)])]
    if diffs:
        print("\n".join(diffs))
        print(f"run adopt_voice.py {p} --check-speech to list these again")
    return 0


def check(p):
    sb = p / "STORYBOARD.md"
    if not sb.exists():
        return fail([f"STORYBOARD.md not found in {p}"])
    meta_file = p / "audio_meta.json"
    meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    by_frame = {int(v["frame"]): v for v in meta.get("voices", [])}
    problems = []
    for frame in narrated_frames(sb.read_text()):
        v = by_frame.get(frame)
        if not v:
            problems.append(f"frame {frame}: no voice entry in audio_meta.json")
        elif not (p / v.get("path", "")).is_file():
            problems.append(f"frame {frame}: voice file {v.get('path')} does not exist")
        elif not v.get("words"):
            problems.append(f"frame {frame}: voice has no words")
    return fail(problems) if problems else 0


def check_script(p):
    scripts = {n: (p / n) for n in ("user_script.txt", "STORYBOARD.md")}
    # With no STORYBOARD.md yet (the frame plan comes after voicing starts) only the script's own rules are checked.
    absent = [n for n, f in scripts.items() if not f.exists() and n != "STORYBOARD.md"]
    if absent:
        return fail([f"{n} not found in {p}" for n in absent])
    try:
        approved_md = fill_facts(scripts["user_script.txt"].read_text(), load_facts(p))
        sync_script(p)  # SCRIPT.md is generated, so it can never disagree with user_script.txt
    except ValueError as e:
        return fail([str(e)])
    approved = parse_script(approved_md)
    problems = []
    if not INTRO_HEADING.search(approved_md) or not approved or approved[0][0] != 1:
        problems.append("user_script.txt must open with '## Line 1 — Intro (Frame 1)'")
    elif not 0 < spoken_word_count(approved[0][1]) <= MAX_INTRO_WORDS:
        problems.append(f"frame 1: the intro is one short sentence of at most {MAX_INTRO_WORDS} words")
    if approved and (hit := ANNOUNCE.search(approved[0][1])):
        problems.append(f'frame 1: the intro announces the video ("{hit.group(0)}"); state the outcome or the stake instead')
    for frame, text in approved:
        n = spoken_word_count(text)
        if n > MAX_LINE_WORDS:
            problems.append(f"frame {frame}: {n} spoken words; a scene has at most {MAX_LINE_WORDS}")
    problems += turn_problems(approved_md)
    problems += label_runs(approved_md)
    storyboard = scripts["STORYBOARD.md"].read_text() if scripts["STORYBOARD.md"].exists() else None
    demos = sorted(f.name for f in (p / "public").glob("demo-*"))
    demo_lines = len(DEMO_HEADING.findall(approved_md))
    if demo_lines < len(demos):
        problems.append(f"user_script.txt has {demo_lines} Demo line(s) for {len(demos)} demo file(s)")
    if storyboard is not None:
        if not intro_title(storyboard):
            problems.append("frame 1: STORYBOARD.md has no on_screen_title for the intro")
        problems += [f"{d}: no STORYBOARD.md frame names public/{d} in asset_candidates"
                     for d in demos if d not in named_assets(storyboard)]
        bad_category = False  # the job checks would only echo the RUN.md error
        try:
            category = run_category(p)
        except ValueError as e:
            problems.append(str(e))
            category, bad_category = None, True
        arc = [j[0] for j in CATEGORY_JOBS[category]] if category else []
        seen, last = set(), -1  # the jobs met so far, and the arc index of the latest
        prev = None  # (frame, shape) of the last checked frame
        for frame, card in sorted(scene_cards(storyboard).items()):
            if frame == 1 or card.get("demo"):  # the intro and the Demo frames have no scene_job or shape
                continue
            job = card.get("scene_job")
            if bad_category:
                pass
            elif not category:
                if job not in SCENE_JOBS:
                    problems.append(f"frame {frame}: STORYBOARD.md has no scene_job")
                elif job == "change" and not (card.get("before") and card.get("after")):
                    problems.append(f"frame {frame}: scene_job change needs before and after")
            elif not job:
                problems.append(f"frame {frame}: STORYBOARD.md has no scene_job")
            elif job not in arc:
                problems.append(f"frame {frame}: scene_job {job} is not a category {category} job ({', '.join(arc)})")
            else:
                i = arc.index(job)
                if i < last:
                    problems.append(f"frame {frame}: scene_job {job} comes after {arc[last]}; "
                                    f"category {category}'s arc is {', '.join(arc)}")
                problems += [f"frame {frame}: scene_job {job} needs {f}"
                             for f in CATEGORY_JOBS[category][i][2] if not card.get(f)]
                last = max(last, i)
                seen.add(job)
            shape = card.get("shape")
            if shape not in SHAPES:
                problems.append(f"frame {frame}: STORYBOARD.md has no shape")
            elif prev and prev[1] == shape:
                problems.append(f"frame {frame}: same shape as frame {prev[0]} ({shape})")
            prev = (frame, shape)
            if category in ("A", "C") and shape != "number":
                problems += [f"frame {frame}: {x}" for x in shot_problems(card.get("shot"))]
        if category:
            problems += [f"category {category}: no {job} frame"
                         for job, required, _ in CATEGORY_JOBS[category] if required and job not in seen]
    for frame, text in approved:  # warnings only: they never fail the check
        for tok, why in risky_tokens(text):
            print(f'warning: frame {frame}: "{tok}" is {why}', file=sys.stderr)
    if (v := flat_delivery(approved_md)):
        print(f'warning: every line has the same delivery ("{v}"); vary it with the line\'s job', file=sys.stderr)
    return fail(problems) if problems else 0


def check_speech(p):
    absent = [n for n in ("SCRIPT.md", "voice_heard.json") if not (p / n).exists()]
    if absent:
        return fail([f"{n} not found in {p}" for n in absent])
    heard = json.loads((p / "voice_heard.json").read_text())
    problems = []
    for frame, text in parse_script((p / "SCRIPT.md").read_text()):
        if str(frame) in heard:
            problems += diff_lines(frame, text, heard[str(frame)])
        else:
            problems.append(f"frame {frame}: not voiced")
    return fail(problems) if problems else 0


USAGE = "usage: adopt_voice.py <project_dir> [--pause SECONDS | --check | --check-script | --check-speech]"


def main(argv, to_wav=to_wav, probe_duration=probe_duration, transcribe=transcribe):
    argv, pause_s, paused = list(argv), 0.0, "--pause" in argv
    if paused:  # `--pause SECONDS`: take both tokens out before the mode/argument split
        i = argv.index("--pause")
        try:
            pause_s = float(argv[i + 1])
        except (IndexError, ValueError):
            return fail([USAGE])
        if not math.isfinite(pause_s) or pause_s < 0:
            return fail([USAGE])
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    modes = [a for a in argv if a.startswith("--")]
    if len(args) != 1 or modes not in ([], ["--check"], ["--check-script"], ["--check-speech"]) or (paused and modes):
        return fail([USAGE])
    p = Path(args[0])
    if modes == ["--check-speech"]:
        return check_speech(p)
    if modes == ["--check"]:
        return check(p)
    if modes == ["--check-script"]:
        return check_script(p)
    return adopt(p, to_wav, probe_duration, transcribe, pause_s)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
