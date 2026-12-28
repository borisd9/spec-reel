#!/usr/bin/env python3
"""Pixel checks on stills of the scenes (frame use, empty title, specks), plus the layout and craft findings of
`npx hyperframes check --json`. near_empty() finds the nearly empty moments of a video.

    python3 -I layout_check.py <stills_dir> [--check-json PATH] [--skip NAME[,NAME...]]

Exit 1 when any error is found; warnings never fail. Standard library only: pixels come from ffmpeg, which the skill
already requires. Every external command goes through `runner`, which tests replace.
"""
import argparse
import json
import subprocess
import sys
from collections import Counter, namedtuple
from pathlib import Path

W, H = 960, 540
INK_DELTA = 12  # grey levels from the ground that count as ink
BOTTOM_IGNORE = 0.04  # the progress bar along the bottom edge of every scene is not content
TOP_BAND = 0.25
FRAME_USE_MIN = 0.55
SPECK_MAX_PX = 10  # area at 960x540, i.e. 40 px² at 1080p
SPECK_ISOLATION_PX = 12
TEXTURE_SPECKS = 50  # more candidates than this means a grain or gradient ground, not stray specks
SCALE = 1920 // W  # findings are reported in 1080p coordinates
CRAFT_CODES = ("text_below_floor", "line_unread", "dead_stretch")
OVERLAP = "content_overlap"
VIDEO_W, VIDEO_H = 320, 180
VIDEO_FPS = 10
NEAR_EMPTY_MAX = 0.30
NEAR_EMPTY_MIN_S = 0.2

Finding = namedtuple("Finding", "still check severity detail")


def run_command(cmd, capture=True):
    r = subprocess.run(cmd, capture_output=True)
    return r.returncode, r.stdout


def gray_pixels(still, runner):
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(still), "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-"]
    code, out = runner(cmd, capture=True)
    if code != 0 or len(out) != W * H:
        raise ValueError(f"{still}: ffmpeg failed")
    return out


def ground(px, w=W, h=H):
    """The most common value in the outer 2% border."""
    bx, by = max(1, round(w * 0.02)), max(1, round(h * 0.02))
    counts = Counter(px[:by * w])
    counts.update(px[(h - by) * w:])
    for y in range(by, h - by):
        counts.update(px[y * w:y * w + bx])
        counts.update(px[(y + 1) * w - bx:(y + 1) * w])
    return counts.most_common(1)[0][0]


def ink_mask(px, ground_value):
    return px.translate(bytes(1 if abs(v - ground_value) >= INK_DELTA else 0 for v in range(256)))


def content_box(px, ground_value, w, h):
    """(x0, y0, x1, y1) of the ink in the rows above the bottom strip, or None without ink."""
    mask = ink_mask(px, ground_value)
    x0, x1, rows = w, -1, []
    for y in range(int(h * (1 - BOTTOM_IGNORE))):
        row = mask[y * w:(y + 1) * w]
        left = row.find(1)
        if left >= 0:
            rows.append(y)
            x0, x1 = min(x0, left), max(x1, row.rfind(1))
    return (x0, rows[0], x1, rows[-1]) if rows else None


def frame_use(px, ground, w=W, h=H):
    box = content_box(px, ground, w, h)
    if not box:
        return 0.0
    return (box[2] - box[0] + 1) * (box[3] - box[1] + 1) / (w * int(h * (1 - BOTTOM_IGNORE)))


def ink_only_top(px, ground, w=W, h=H):
    box = content_box(px, ground, w, h)
    return bool(box) and box[3] < h * TOP_BAND


def specks(px, ground, w=W, h=H):
    stride = w + 2  # one blank pixel all round, so the fill needs no bounds checks
    m = bytearray(stride * (h + 2))
    mask = ink_mask(px, ground)
    for y in range(h):
        m[(y + 1) * stride + 1:(y + 1) * stride + 1 + w] = mask[y * w:(y + 1) * w]
    around = (-stride - 1, -stride, -stride + 1, -1, 1, stride - 1, stride, stride + 1)
    found = []
    pos = m.find(1)
    while pos >= 0:
        m[pos] = 2  # 2 is ink already filled; both count as ink in the isolation test
        stack, size = [pos], 0
        x0 = x1 = pos % stride
        y0 = y1 = pos // stride
        while stack:
            i = stack.pop()
            size += 1
            y, x = divmod(i, stride)
            x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
            for d in around:
                if m[i + d] == 1:
                    m[i + d] = 2
                    stack.append(i + d)
        pos = m.find(1, pos)
        if size > SPECK_MAX_PX:
            continue
        gx0, gx1 = max(x0 - SPECK_ISOLATION_PX, 1), min(x1 + SPECK_ISOLATION_PX, w)
        near = sum((gx1 - gx0 + 1) - m[gy * stride + gx0:gy * stride + gx1 + 1].count(0)
                   for gy in range(max(y0 - SPECK_ISOLATION_PX, 1), min(y1 + SPECK_ISOLATION_PX, h) + 1))
        if near == size:
            found.append(((x0 + x1) // 2 - 1, (y0 + y1) // 2 - 1))
    return found


def check_still(still, px):
    name, g = Path(still).name, ground(px)
    out = []
    use = frame_use(px, g)
    if use < FRAME_USE_MIN:
        out.append(Finding(name, "frame_use", "warning", f"content covers {use:.0%} of the frame, at least {FRAME_USE_MIN:.0%} wanted"))
    if ink_only_top(px, g):
        out.append(Finding(name, "empty_title", "warning", f"content only in the top {TOP_BAND:.0%} of the frame"))
    dots = specks(px, g)
    if len(dots) > TEXTURE_SPECKS:
        out.append(Finding(name, "texture", "warning", "ground is textured; specks not checked"))
    elif dots:
        where = ", ".join(f"({x * SCALE}, {y * SCALE})" for x, y in dots)
        out.append(Finding(name, "specks", "error", f"{len(dots)} stray speck(s) at {where}"))
    return out


def exempt(frame, card):
    """Frame 1, a Demo frame and a `number` frame are not held to the pixel checks."""
    return frame == 1 or bool(card.get("demo")) or card.get("shape") == "number"


def scene_findings(stills, category, runner=run_command):
    """Pixel findings for [(still, is_exempt)]; category B has no frame_use check."""
    out = []
    for still, is_exempt in stills:
        if is_exempt:
            continue
        try:
            out += check_still(still, gray_pixels(still, runner))
        except (ValueError, OSError) as e:
            out.append(Finding(Path(still).name, "read", "error", str(e)))
    return [f for f in out if not (category == "B" and f.check == "frame_use")]


def video_use(video, runner):
    """frame_use of the video's frames, taken VIDEO_FPS times a second."""
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", f"fps={VIDEO_FPS},scale={VIDEO_W}:{VIDEO_H}",
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    code, out = runner(cmd, capture=True)
    size = VIDEO_W * VIDEO_H
    if code != 0 or len(out) < size:
        raise ValueError(f"{video}: ffmpeg failed")
    frames = (out[i:i + size] for i in range(0, len(out) - size + 1, size))
    return [frame_use(px, ground(px, VIDEO_W, VIDEO_H), VIDEO_W, VIDEO_H) for px in frames]


def near_empty(video, scenes, category, runner=run_command):
    """A warning per stretch of nearly empty frames inside the non-exempt [(start_s, duration_s, is_exempt)] scenes."""
    if category == "B" or all(is_exempt for _, _, is_exempt in scenes):
        return []
    out, low = [], []  # low: (frame index, use) of the current stretch
    for i, use in enumerate(video_use(video, runner) + [1.0]):  # the full frame at the end closes the last stretch
        t = i / VIDEO_FPS
        if use < NEAR_EMPTY_MAX and any(start <= t < start + d and not is_exempt for start, d, is_exempt in scenes):
            low.append((i, use))
            continue
        if len(low) >= round(NEAR_EMPTY_MIN_S * VIDEO_FPS):
            span = f"t={low[0][0] / VIDEO_FPS:.1f}-{(low[-1][0] + 1) / VIDEO_FPS:.1f}"
            detail = (f"content covers as little as {min(u for _, u in low):.0%} of the frame "
                      f"for {len(low) / VIDEO_FPS:.1f} s")
            out.append(Finding(span, "near_empty", "warning", detail))
        low = []
    return out


def hf_findings(check):
    out = []
    for item in check.get("layout", {}).get("findings", []):
        if item.get("severity") == "error":
            out.append(Finding(_at(item), "layout", "error", f"{item.get('code')}: {item.get('message')}"))
        elif item.get("severity") == "warning" and item.get("code") == OVERLAP:
            detail = f"{item.get('selector')} over {item.get('containerSelector')}: {item.get('message')}"
            out.append(Finding(_at(item), OVERLAP, "warning", detail))
    for item in check.get("craft", {}).get("findings", []):
        if item.get("code") in CRAFT_CODES:
            out.append(Finding(_at(item), item["code"], "warning", str(item.get("message"))))
    return out


def _at(item):
    return f"t={item['time']}" if item.get("time") is not None else "-"


def main(argv, runner=run_command):
    ap = argparse.ArgumentParser(prog="layout_check.py")
    ap.add_argument("stills_dir")
    ap.add_argument("--check-json")
    ap.add_argument("--skip", default="")
    args = ap.parse_args(argv)
    skip = {n for n in args.skip.split(",") if n}
    stills = [f for f in sorted(Path(args.stills_dir).glob("*.png")) if f.name not in skip]
    if not stills:
        print(f"layout check: no stills in {args.stills_dir}", file=sys.stderr)
        return 1
    findings = []
    for still in stills:
        try:
            findings += check_still(still, gray_pixels(still, runner))
        except (ValueError, OSError) as e:
            findings.append(Finding(still.name, "read", "error", str(e)))
    if args.check_json:
        try:
            findings += hf_findings(json.loads(Path(args.check_json).read_text()))
        except (OSError, ValueError) as e:
            findings.append(Finding("-", "check_json", "error", f"{args.check_json}: {e}"))
    for f in findings:
        print(f"{f.severity} {f.check} {f.still}: {f.detail}")
    errors = sum(f.severity == "error" for f in findings)
    print(f"layout check: {errors} error(s), {len(findings) - errors} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
