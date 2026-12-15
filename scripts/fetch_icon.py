#!/usr/bin/env python3
"""Download one icon into the run and print its SVG markup, to paste inline into a scene.

    python3 -I fetch_icon.py <project_dir> lucide|simple <name>

Lucide (ISC) covers generic concepts, Simple Icons (CC0) brand and tech logos. Saves the file to
<project_dir>/assets/icons/<set>-<name>.svg; a file that already exists is not fetched again. Only the icon name is
sent to the CDN. Exits 1 when the icon does not exist or the network is down; use a plain shape then.

Standard library only. Every network call goes through `fetch`, which tests replace.
"""
import re
import sys
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fetch_font import http_get  # noqa: E402

NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
URLS = {"lucide": "https://cdn.jsdelivr.net/npm/lucide-static@1.84.0/icons/{name}.svg",
        "simple": "https://cdn.jsdelivr.net/npm/simple-icons@16.39.0/icons/{name}.svg"}
USAGE = "usage: fetch_icon.py <project_dir> lucide|simple <name>"
LEADING_COMMENT = re.compile(r"^\s*<!--.*?-->\s*", re.S)


def clean(svg, icon_set):
    svg = LEADING_COMMENT.sub("", svg).strip()
    return svg.replace("<svg ", '<svg fill="currentColor" ', 1) if icon_set == "simple" else svg


def main(argv, fetch=http_get):
    if len(argv) != 3 or argv[1] not in URLS or not NAME.match(argv[2]):
        print(USAGE, file=sys.stderr)
        return 1
    p, icon_set, name = Path(argv[0]), argv[1], argv[2]
    target = p / "assets/icons" / f"{icon_set}-{name}.svg"
    if target.exists():
        print(target.read_text())
        return 0
    try:
        svg = clean(fetch(URLS[icon_set].format(name=name), {}).decode(), icon_set)
    except OSError as e:
        if isinstance(e, urllib.error.HTTPError) and e.code == 404:
            print(f'no {icon_set} icon "{name}"; use a plain shape instead', file=sys.stderr)
        else:
            print(f"could not reach the icon CDN ({getattr(e, 'reason', e)}); use a plain shape instead", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg)
    print(svg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
