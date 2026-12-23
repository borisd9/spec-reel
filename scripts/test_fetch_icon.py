"""Tests for fetch_icon.py: pinned icon sources, name validation before any request, clean failures."""
import contextlib
import io
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_icon as fi  # noqa: E402

LUCIDE = b'<!-- @license lucide-static v1.84.0 - ISC -->\n<svg class="lucide"><path/></svg>'
SIMPLE = b'<svg role="img" viewBox="0 0 24 24"><path d="M0"/></svg>'


class FetchIconTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.p = Path(self._td.name)
        self.calls = []
        self.body = LUCIDE
        self.error = None

    def fetch(self, url, headers):
        self.calls.append(url)
        if self.error:
            raise self.error
        return self.body

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fi.main([str(self.p), *args], fetch=self.fetch)
        return code, out.getvalue(), err.getvalue()

    def test_lucide_icon_is_saved_and_printed(self):
        code, out, _ = self.run_main("lucide", "database")
        self.assertEqual(code, 0)
        self.assertEqual(self.calls, ["https://cdn.jsdelivr.net/npm/lucide-static@1.84.0/icons/database.svg"])
        self.assertTrue((self.p / "assets/icons/lucide-database.svg").exists())
        self.assertTrue(out.startswith("<svg"))

    def test_simple_icon_gets_current_color(self):
        self.body = SIMPLE
        code, out, _ = self.run_main("simple", "postgresql")
        self.assertEqual(code, 0)
        self.assertEqual(self.calls, ["https://cdn.jsdelivr.net/npm/simple-icons@16.39.0/icons/postgresql.svg"])
        self.assertIn('<svg fill="currentColor" role="img"', out)
        self.assertIn('<svg fill="currentColor" role="img"', (self.p / "assets/icons/simple-postgresql.svg").read_text())

    def test_bad_names_are_rejected_without_a_request(self):
        for name in ("../x", "a/b", "Foo", "x y", ""):
            with self.subTest(name=name):
                code, _, _ = self.run_main("lucide", name)
                self.assertEqual(code, 1)
        self.assertEqual(self.calls, [])

    def test_unknown_set_is_rejected(self):
        code, _, _ = self.run_main("material", "database")
        self.assertEqual(code, 1)
        self.assertEqual(self.calls, [])

    def test_missing_icon_exits_1(self):
        self.error = urllib.error.HTTPError("u", 404, "Not Found", None, None)
        code, _, err = self.run_main("lucide", "nope")
        self.assertEqual(code, 1)
        self.assertIn('no lucide icon "nope"', err)
        self.assertIn("plain shape", err)

    def test_network_down_exits_1(self):
        self.error = urllib.error.URLError("down")
        code, _, err = self.run_main("lucide", "database")
        self.assertEqual(code, 1)
        self.assertIn("plain shape", err)

    def test_saved_icon_is_not_fetched_again(self):
        target = self.p / "assets/icons/lucide-database.svg"
        target.parent.mkdir(parents=True)
        target.write_text("<svg>saved</svg>")
        code, out, _ = self.run_main("lucide", "database")
        self.assertEqual(code, 0)
        self.assertEqual(self.calls, [])
        self.assertIn("<svg>saved</svg>", out)


if __name__ == "__main__":
    unittest.main()
