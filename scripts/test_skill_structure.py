"""Checks that the skill's documents agree with each other and with the files on disk.

These catch the drift that hand edits cause: a renamed reference, a broken link, a script or asset a
document names that is not there, a retired skill still named, a config key missing from the README.
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import adopt_voice  # noqa: E402
DOCS = [ROOT / "SKILL.md", ROOT / "README.md", *sorted((ROOT / "references").glob("*.md"))]
# Files of the installed HyperFrames skill that these docs name on purpose (the dependency check in handoff.md).
EXTERNAL = {"references/film.md", "references/format.md", "references/runtimes.md", "references/sound.md",
            "references/spec.md"}
STYLE_KEYS = ["source", "group", "fits", "palette", "fonts", "runtime", "motion", "rules", "avoid", "prompt"]
HF_SEEK = {"painterly", "pixel", "cel"}
BANG = {"continuous-action", "cartoon-stage", "white-catalog", "cartoon-collage", "saas-ui-tour", "claim-how-result",
        "grainy-gradient"}
FILTERS = r"(?i)feGaussianBlur|feTurbulence|drop-shadow\(|filter:\s*url|onUpdate"
BANNED = ("faceless-explainer", "Skill tool", "run_in_background")
# A path into one agent's HyperFrames copy; the search loop in handoff.md names folders without a trailing slash.
AGENT_PATH = re.compile(r"\.\w+/skills/hyperframes/")
NAMED = re.compile(r"(?<![\w/.-])((?:references|scripts|assets)/[\w./-]*[\w]\.(?:md|py|html|json|woff2|txt))")


def frontmatter(md):
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    return dict(re.findall(r"^([\w-]+):\s*(.*)$", m.group(1), re.M)) if m else {}


def jobs_line(jobs):
    def one(job, required, fields):
        return f"`{job}`" + (" (required)" if required else "") + \
            (" needs " + " and ".join(f"`{f}`" for f in fields) if fields else "")
    return "- jobs: " + ", ".join(one(*j) for j in jobs)


class SkillStructureTests(unittest.TestCase):
    def test_frontmatter(self):
        fm = frontmatter((ROOT / "SKILL.md").read_text())
        self.assertEqual(fm.get("name"), "spec-reel")
        self.assertTrue(0 < len(fm.get("description", "").strip('"')) <= 1024)

    def test_version_matches_the_latest_changelog_entry(self):
        version = frontmatter((ROOT / "SKILL.md").read_text()).get("version")
        latest = re.search(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(), re.M)
        self.assertEqual(version, latest and latest.group(1))

    def test_named_skill_files_exist(self):
        for doc in DOCS:
            for rel in set(NAMED.findall(doc.read_text())) - EXTERNAL:
                if rel.startswith("references/types/"):  # the installed HyperFrames explainer route
                    continue
                self.assertTrue((ROOT / rel).is_file(), f"{doc.name} names {rel}, which does not exist")

    def test_every_script_and_asset_is_documented_and_present(self):
        skill = (ROOT / "SKILL.md").read_text() + (ROOT / "references/handoff.md").read_text()
        for rel in ("scripts/finish.py", "scripts/build_index.py", "scripts/look_samples.py", "assets/scene.template.html"):
            self.assertTrue((ROOT / rel).is_file(), rel)
            self.assertIn(rel, skill, f"SKILL.md and handoff.md never mention {rel}")
        self.assertTrue((ROOT / "assets/index.template.html").is_file())
        self.assertTrue((ROOT / "assets/fonts/OFL.txt").is_file())
        self.assertEqual(len(list((ROOT / "assets/fonts").glob("*.woff2"))), 3)

    def test_relative_links_resolve(self):
        for doc in DOCS:
            for target in re.findall(r"\]\(([^)\s]+)\)", doc.read_text()):
                if re.match(r"^(?:[a-z]+:|#)", target) or "..." in target:  # URLs, anchors, placeholder patterns
                    continue
                path = (doc.parent / target.split("#")[0]).resolve()
                self.assertTrue(path.exists(), f"{doc.name} links to {target}, which does not exist")

    def test_dependency_check_names_the_files_the_docs_rely_on(self):
        """The loop in handoff.md must list every HyperFrames file the skill's docs send the reader to."""
        handoff = (ROOT / "references/handoff.md").read_text()
        loop = re.search(r"^for f in (.+?); do$", handoff, re.M).group(1).split()
        self.assertIn("references/types/explainer.md", loop)
        for rel in EXTERNAL:
            self.assertIn(rel, loop)

    def test_no_banned_terms(self):
        """No retired skill, no one agent's tool names, and HyperFrames paths only through <hyperframes dir>."""
        for doc in DOCS:
            text = doc.read_text()
            for term in BANNED:
                self.assertNotIn(term, text, doc.name)
            self.assertIsNone(AGENT_PATH.search(text), doc.name)

    def test_config_keys_match_readme_table(self):
        keys = set(json.loads((ROOT / "config.example.json").read_text()))
        configure = re.search(r"^## Configure\n(.*?)(?=^## )", (ROOT / "README.md").read_text(), re.S | re.M).group(1)
        self.assertEqual(set(re.findall(r"^\| `(\w+)` \|", configure, re.M)), keys)

    def test_look_gate_is_documented(self):
        skill = (ROOT / "SKILL.md").read_text()
        self.assertIn("sources | digest | script | look | scenes | done", skill)
        self.assertIn("gate 3 (look)", skill)
        self.assertIn("scripts/look_samples.py", skill + (ROOT / "references/handoff.md").read_text())
        self.assertIn("gate 3", (ROOT / "references/yolo.md").read_text().lower())

    def test_no_fixed_style_preset(self):
        self.assertNotIn("style_preset", json.loads((ROOT / "config.example.json").read_text()))
        for doc in DOCS:
            self.assertNotIn("style_preset", doc.read_text(), doc.name)

    def test_scene_template_is_a_bare_skeleton(self):
        t = (ROOT / "assets/scene.template.html").read_text()
        for gone in ("eyebrow", "f.blur(", "f.exit("):
            self.assertNotIn(gone, t)
        for kept in ("<template>", 'data-composition-id="SCENE_ID"', "window.__timelines[S] = tl"):
            self.assertIn(kept, t)

    def test_gate_3_decisions_2026_11_09(self):
        skill = (ROOT / "SKILL.md").read_text()
        self.assertIn("last three runs", skill)
        self.assertNotIn("last five runs", skill)
        self.assertIn("scripts/fetch_font.py", skill)
        yolo = (ROOT / "references/yolo.md").read_text()
        self.assertIn("--look", yolo)
        self.assertNotIn("skip look_samples.py", yolo)

    def test_motion_styles_catalog(self):
        text = (ROOT / "references/motion-styles.md").read_text()
        sections = dict(re.findall(r"^## ([a-z0-9-]+) — .+?\n(.*?)(?=^## |\Z)", text, re.S | re.M))
        self.assertEqual(set(sections), {"swiss", "flat-vector", "morph", "line-draw", "dataviz", "isometric",
                                         "dark-keynote", "screencast", "hud", "print", "papercut", "system-diagram", *HF_SEEK,
                                         *BANG})
        for sid, body in sections.items():
            self.assertEqual(re.findall(r"^- (\w+):", body, re.M), STYLE_KEYS, sid)
            self.assertRegex(re.search(r"^- source: (.+)$", body, re.M).group(1),
                             r"awesomeclaude\.ai|github\.com/bangtutorial/bang-motion|^spec-reel \(own")
            fonts = re.search(r"^- fonts: (.+)$", body, re.M).group(1)
            display = re.match(r"display ([A-Za-z ]+?) \d", fonts).group(1)
            self.assertNotIn(display, {"Inter", "Space Grotesk", "JetBrains Mono"}, sid)
            self.assertRegex(re.search(r"^- palette: (.+)$", body, re.M).group(1), r"#[0-9a-f]{6}")
            runtime = re.search(r"^- runtime: (.+)$", body, re.M).group(1)
            self.assertIn(runtime, {"gsap", "hf-seek", "gsap + hf-seek"}, sid)
            if sid in HF_SEEK:
                self.assertEqual(runtime, "hf-seek", sid)
            self.assertNotRegex(body, r"(?i)three\.js|webgl", sid)
            # A blend sends the whole render to screenshot capture; finish.py's lint reads runs, not this catalog.
            self.assertNotRegex(body, r"mix-blend-mode|mixBlendMode", sid)
            if sid in BANG:
                self.assertIn("bangtutorial/bang-motion", re.search(r"^- source: (.+)$", body, re.M).group(1), sid)
                for key in ("rules", "prompt"):  # the motion bullet may name a filter it replaces
                    self.assertNotRegex(re.search(rf"^- {key}: (.+)$", body, re.M).group(1), FILTERS, f"{sid} {key}")
        self.assertIn("## Not used, and why", text)
        self.assertIn("## Default avoid list", text)
        self.assertIn("awesomeclaude.ai", text)

    def test_composition_rules_and_icons(self):
        handoff = (ROOT / "references/handoff.md").read_text()
        for needle in ("**One hero element**", "**One diagram across the mechanism.**", "**The example moves.**",
                       "**Icons on nodes.**", "scripts/fetch_icon.py", "**The intro shows the outcome.**",
                       "**Arrivals show.**", "**Copies leave one by one.**",
                       "**A close-up grows out of the wide shot.**", "review/motion/", "near_empty", "review/draft.mp4",
                       "- shot:", "**Plan the shots before the scenes.**"):
            self.assertIn(needle, handoff)
        for text in (handoff, (ROOT / "references/motion-styles.md").read_text()):
            self.assertNotIn("80% of the frame's width", text)
        a_looks = re.search(r"^- looks: (.+)$", (ROOT / "references/categories.md").read_text(), re.M).group(1)
        self.assertTrue(a_looks.startswith("`system-diagram`"), a_looks)
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        for needle in ("lucide-static", "ISC License", "simple-icons", "CC0"):
            self.assertIn(needle, notices)

    def test_third_party_notices(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        for needle in ("Copyright (c) 2026 Bang Tutorial", "Permission is hereby granted, free of charge",
                       "bangtutorial/bang-motion", "awesomeclaude.ai", "charlie947/motion-graphics-skills",
                       "Copyright (c) 2026 Charlie Hills"):
            self.assertIn(needle, notices)
        self.assertIn("THIRD_PARTY_NOTICES.md", (ROOT / "README.md").read_text())

    def test_gate_3_uses_the_catalog(self):
        skill = (ROOT / "SKILL.md").read_text()
        self.assertIn("references/motion-styles.md", skill)
        self.assertIn("STYLE:", skill)
        self.assertIn("three different", (ROOT / "references/motion-styles.md").read_text())
        self.assertIn("references/motion-styles.md", (ROOT / "references/yolo.md").read_text())
        loop = re.search(r"^for f in (.+?); do$", (ROOT / "references/handoff.md").read_text(), re.M).group(1).split()
        self.assertIn("references/runtimes.md", loop)
        self.assertIn("references/types/3d.md", loop)

    def test_categories_doc_matches_code(self):
        from adopt_voice import CATEGORY_JOBS
        text = (ROOT / "references/categories.md").read_text()
        heads = {"A": "## A · Concept Map", "B": "## B · Analogous Storyboard", "C": "## C · Analytical Report"}
        styles = set(re.findall(r"^## ([a-z0-9-]+) — ", (ROOT / "references/motion-styles.md").read_text(), re.M))
        for cat, jobs in CATEGORY_JOBS.items():
            body = text.split(heads[cat], 1)[1].split("\n## ", 1)[0]
            self.assertIn(jobs_line(jobs), body, cat)
            self.assertRegex(body, re.compile(r'^- instruct: ".+"$', re.M), cat)
            looks = re.findall(r"`([a-z0-9-]+)`", re.search(r"^- looks: (.+)$", body, re.M).group(1))
            self.assertTrue(looks and set(looks) <= styles, cat)
            self.assertRegex(re.search(r"^- source: (.+)$", body, re.M).group(1), r"github\.com/")
        self.assertIn("## Suggesting a category", text)

    def test_category_credits(self):
        notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
        for s in ("Copyright (c) 2025 Nico Bailon", "Copyright (c) 2026 Matt Pocock", "Copyright 2026 Anthropic, PBC",
                  "Apache License", "Version 2.0, January 2004", "nicobailon/visual-explainer", "mattpocock/skills",
                  "anthropics/skills"):
            self.assertIn(s, notices)

    def test_categories_are_wired_in(self):
        skill = (ROOT / "SKILL.md").read_text()
        for s in ("references/categories.md", "--category", "category <A|B|C>"):
            self.assertIn(s, skill)
        for f in ("references/handoff.md", "references/style.md", "references/yolo.md", "references/demo.md",
                  "references/motion-styles.md"):
            self.assertIn("references/categories.md", (ROOT / f).read_text(), f)
        self.assertIn("instruct", (ROOT / "references/handoff.md").read_text())

    def test_voice_env_check_is_documented(self):
        handoff = (ROOT / "references/handoff.md").read_text()
        self.assertIn("\"<qwen venv>/bin/python\" -c \"import importlib.metadata as m, mlx_audio, mlx_audio.tts.utils, soundfile; assert m.version('mlx-audio') == '0.6.1'\"", handoff)
        self.assertIn("export UV_HTTP_TIMEOUT=1800 UV_HTTP_RETRIES=5", handoff)
        self.assertIn("uv pip install -v --python", handoff)
        self.assertIn("qwen-venv", handoff)
        voicing = [line.strip() for line in handoff.splitlines() if "scripts/qwen_voice.py" in line and not line.strip().endswith(".")]
        self.assertTrue(voicing)
        for cmd in voicing:
            self.assertTrue(cmd.startswith('"<qwen venv>/bin/python" '), cmd)
        for banned in ("--offline", "--index-url", "--default-index", "UV_INDEX_URL"):
            self.assertNotIn(banned, handoff)


    def test_run_md_reference(self):
        text = (ROOT / "references/run-md.md").read_text()
        self.assertIn("## Template", text)
        self.assertIn("## Resume", text)
        self.assertIn("stage: sources            # sources | digest | script | look | scenes | done", text)
        self.assertIn("- gate 1 (digest): <time>  category <A|B|C>  sha256 <hash of capture/extracted/visible-text.txt>", text)
        self.assertIn("- gate 3 (look): <time>  <look name>  sha256 <hash of looks/<pick>/LOOK.md>", text)
        self.assertIn("Reuse the recorded `hyperframes` path after checking that it still exists", text)
        self.assertIn("a changed `user_script.txt` re-opens gate 2 and keeps the picked look", text)

    def test_looks_reference(self):
        text = (ROOT / "references/looks.md").read_text()
        for head in ("## Look files", "## Fonts", "## Samples", "## Showing the samples", "## On the pick"):
            self.assertIn(head, text)
        for kept in ("`LOOK.md`: the look's name, `STYLE: <id>`", "Inter, Space Grotesk and JetBrains Mono are never the display face",
                     "python3 -I <this skill's directory>/scripts/fetch_font.py . \"<Family>\" <weights>",
                     "python3 -I <this skill's directory>/scripts/look_samples.py .", "`--look <folder name>` redoes one look",
                     "Show \"slower render\" next to a look that has it",
                     "`SPEC.md` is a working file and is not hashed"):
            self.assertIn(kept, text)
        self.assertIn("`references/looks.md` § Fonts", (ROOT / "references/motion-styles.md").read_text())


    def test_words_per_minute_matches_the_code(self):
        for name in ("SKILL.md", "references/yolo.md", "references/demo.md"):
            text = (ROOT / name).read_text()
            self.assertIn(f"{adopt_voice.WORDS_PER_MINUTE} words per minute", text, name)
            self.assertNotIn("150 words per minute", text, name)

    def test_skill_md_token_budget(self):
        words = len((ROOT / "SKILL.md").read_text().split())
        self.assertLess(words * 1.3, 4000, f"SKILL.md is {words} words")

    def test_hold_attention_rules(self):
        style = (ROOT / "references/style.md").read_text()
        self.assertIn("## Hold attention", style)
        for kept in ("`Stake:", "`Example:", "this is a", "quick tour", "deep dive", "at most one line",
                     "No three lines in a row", "more than 120 seconds"):
            self.assertIn(kept, style)
        skill = (ROOT / "SKILL.md").read_text()
        self.assertIn("§ Hold attention", skill)
        self.assertNotIn("This is a quick tour", skill)
        self.assertIn('instruct: "Clear, confident analyst briefing leadership: measured, with stress on each number."',
                      (ROOT / "references/categories.md").read_text())

    def test_skill_md_keeps_the_rules(self):
        skill = (ROOT / "SKILL.md").read_text()
        for kept in ("references/run-md.md", "references/looks.md", "README.md` § Configure",
                     "`clone` is opt-in: never choose it unless the user picks it", "three fixes",
                     "## Stop conditions", "references/yolo.md", "Nothing is voiced or built before this approval",
                     "references/handoff.md` § After the render", "references/handoff.md` § Change requests"):
            self.assertIn(kept, skill)

    def test_long_references_have_a_toc(self):
        for name in ("handoff.md", "motion-styles.md"):
            text = (ROOT / "references" / name).read_text()
            toc = re.search(r"^Contents: (.+)$", text, re.M)
            self.assertIsNotNone(toc, name)
            heads = re.findall(r"^## (.+?)(?: — .+)?$", text, re.M)
            entries = [e.strip() for e in toc.group(1).split(" · ")]
            self.assertEqual(entries, heads, name)


if __name__ == "__main__":
    unittest.main()
