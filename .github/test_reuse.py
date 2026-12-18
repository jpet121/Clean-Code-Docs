import unittest
from importlib.util import find_spec
from test_expand import expand, measure
from replace import splice


class ReuseTests(unittest.TestCase):
    def test_verbatim(self):
        self.assertEqual(splice(b"a\r\n b\r\nc", b"{\n@copy 2-3\n}"), b"{\n b\r\nc\n}")

    def test_bounds(self):
        for bad in (b"@copy 0-1", b"@copy 2-1", b"@copy 2-3", b" @copy 1-1", b"@copy x"):
            with self.assertRaises(ValueError):
                splice(b"a\nb", bad)

    def test_warning_counts(self):
        review = expand.warning_review("warning: A\nwarning: A", "warning: A\nwarning[E]: B")
        self.assertIn("2 → 1 warning: A", review)
        self.assertIn("0 → 1 warning[E]: B", review)

    @unittest.skipUnless(find_spec("tree_sitter_rust") and find_spec("tree_sitter"), "optional parser")
    def test_legacy(self):
        data = b"fn f(){let n = try!(g());\ntry!(h(n));}"
        result = measure.rust_metrics(data)
        self.assertEqual(result["calls"], [["f", 1, 2, 0, 1]])
        self.assertTrue(any("macro_invocation" in s for s in result["rust_review"]))
        self.assertNotIn("calls", measure.rust_metrics(data+b"fn invalid("))

    def test_receipt(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"report"
            log = Path(tmp)/"test"
            log.write_text("a<b")
            text = "<pre>note</pre><pre> comparison </pre><summary> test </summary><pre> a&lt;b </pre>"
            path.write_text(text)
            self.assertEqual(len(expand.verify_report(path, text, "comparison", "note", [log])), 64)
            log.write_text("new")
            with self.assertRaises(ValueError):
                expand.verify_report(path, text, "comparison", "note", [log])
