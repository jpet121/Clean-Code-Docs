"""Golden source-level counts for measure.py. Run with and without parser packages."""
import io
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_measure import m


@unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional Rust parser")
class RustTests(unittest.TestCase):
    def test_module_scan_parses_each_file_once(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lib.rs").write_text("#[cfg(test)]\nmod helpers;")
            (root / "helpers.rs").write_text("fn helper() {}")
            with patch.object(m, "rust_tree", wraps=m.rust_tree) as parse:
                files = m.scan(root)["files"]
            self.assertEqual(2, parse.call_count)
            self.assertEqual("tests", files["helpers.rs"]["kind"])

    def test_ambiguous_module_targets(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lib.rs").write_text("#[cfg(test)]\nmod helpers;")
            (root / "helpers").mkdir()
            targets = ("helpers.rs", "helpers/mod.rs")
            for name in targets:
                (root / name).write_text("fn helper() {}")
            files = m.scan(root)["files"]
            for name in targets:
                self.assertNotIn("test_module", files[name])
                self.assertNotEqual("tests", files[name]["kind"])

    def check_rows(self, source, expected):
        result = m.rust_metrics(source.encode())
        self.assertEqual(expected, result.get("calls"), result)

    def test_outer_docs_attributes_gaps_and_crlf(self):
        self.check_rows(
            "/// Docs\r\n#[test]\r\n\r\n// comment\r\nfn check() {\r\n}\r\n",
            [["check", 1, 6, 0, 1]],
        )

    def test_impl_trait_and_signature(self):
        self.check_rows(
            "trait A { fn sig(); fn fallback() {} }\n"
            "impl A for X { fn sig() { loop { break } } }",
            [["fallback", 1, 1, 0, 1], ["sig", 2, 1, 1, 1]],
        )

    def test_independent_nested_calls(self):
        self.check_rows(
            "fn outer() {\n fn inner(x:bool) -> bool { x || false }\n"
            " let f = |v| if v && true { 1 } else { 0 };\n}",
            [["outer", 1, 4, 0, 1], ["inner", 2, 1, 0, 2], ["closure", 3, 1, 1, 3]],
        )

    def test_nested_loops_and_let_else(self):
        self.check_rows(
            "fn walk() { for x in xs { while let Some(y) = f(x) {"
            " let Some(z) = y else { break }; } } }",
            [["walk", 1, 1, 3, 4]],
        )

    def test_guards_and_arms(self):
        self.check_rows(
            "fn f(){ match x {0 | 1 => (), n if n > 3 && ok => (), _ => ()} }",
            [["f", 1, 1, 1, 5]],
        )

    def test_branch_levels(self):
        self.check_rows("fn f(){if a {} else if b {} else { if c {} }}", [["f", 1, 1, 2, 4]])
        self.check_rows("fn f(){if let Some(v)=x && v>0 && yes {}}", [["f", 1, 1, 1, 4]])

    def test_borrow_raw_and_implicit_return(self):
        self.check_rows("fn f(raw:String){ use_it(&raw)?; }", [["f", 1, 1, 0, 1]])

    def test_strings_comments_and_macros(self):
        metrics = m.rust_metrics(
            b'fn f(){ let x=r#"fn fake() { if a {} }"#; /* loop { /* && */ } */ log!(x); }'
        )
        self.assertEqual(metrics["calls"], [["f", 1, 1, 0, 1]])
        self.assertEqual(metrics["rust_review"], ["macro_invocation at line 1"])

    def test_invalid_files_require_review(self):
        for data in (b"fn missing( {", b"fn ok() {} fn bad( {", b"\xff"):
            with self.subTest(source=data):
                row = m.rust_metrics(data)
                self.assertNotIn("calls", row)
                self.assertTrue(row["rust_review"])

    def test_snapshot_to_chart(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "lib.rs").write_text("pub fn f() { if true {} }")
            snapshot = m.scan(Path(folder))
            self.assertEqual(snapshot["files"]["lib.rs"]["calls"], [["f", 1, 1, 1, 2]])
            output = io.StringIO()
            with redirect_stdout(output):
                m.charts("After", snapshot)
            self.assertIn("lib.rs:1 f", output.getvalue())
