import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from test_expand import expand, measure


@unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional parser")
class FocusTests(unittest.TestCase):
    def check(self, replacement, outside=False):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "lib.rs"
            src.write_text("fn a() {}\nfn b() {}\n")
            spec = "lib.rs:a"
            prior = measure.scan(root)
            prior["focus"] = expand.focus_region(root, prior, spec)
            src.write_text(replacement + "\nfn b() {}\n")
            if outside:
                (root / "other.rs").write_text("fn c() {}")
            return expand.focus_region(root, measure.scan(root), spec, prior)

    def test_new_private_helper(self):
        row = self.check("fn a() { inner() }\n#[inline]\nfn inner() {}")
        self.assertEqual([r[0] for r in row["rows"]], ["a", "inner"])

    def test_scope_escapes(self):
        for bad in ["fn a(x: u8) {}", "fn a() {} pub fn c() {}", "fn a() {} const C:u8=0;",
                    "fn a() {} #[cfg(test)] fn c() {}"]:
            with self.assertRaises(ValueError):
                self.check(bad)
        with self.assertRaises(ValueError):
            self.check("fn a() {}", outside=True)
