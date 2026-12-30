"""Regression checks for the optional offline report helper."""
import importlib.util
import io
import tempfile
import unittest
from link_fixture import linked_entry
from unittest.mock import patch
from contextlib import redirect_stdout
from pathlib import Path

spec = importlib.util.spec_from_file_location("measure", Path(__file__).resolve().parents[1] / "measure.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class MeasurementTests(unittest.TestCase):
    def test_pruned_traversal_matches_recursive_controls(self):
        data = b"""def group(xs):
    match xs:
        case [first, *rest] if first and rest:
            return {x: [y for y in rest if y] for x in xs if x}
        case _:
            return lambda: any(x for x in xs if x)
"""
        match = m.ast.parse(data).body[0].body[0]
        outer, inner = m.python_rows(data)
        for row, node in ((outer, match), (inner, match.cases[1].body[0].value.body)):
            depth, decisions = m.controls(node)
            self.assertEqual(row[3:], [depth, decisions + 1])

    def test_strict_threshold_and_empty(self):
        files = dict(a=b"a\nb\nc\nd\ne", b=b"a\nb\nc\nd\nf", c=b"a\nb\nc\nd\ne\nf",
                     d=b"", e=b"", f=b"\xff", g=b"\xff")
        pairs = {(x, y): (v, exact) for x, y, v, exact in m.duplicates(files)}
        self.assertNotIn(("a", "b"), pairs)
        reordered = {"x": b"a\nb\nc\nd\ne", "y": b"b\nc\nd\ne\na"}
        self.assertEqual(list(m.duplicates(reordered)), [])
        self.assertEqual(pairs["d", "e"], (1, True))
        self.assertEqual(pairs["f", "g"], (1, True))
        self.assertGreater(pairs["a", "c"][0], .8)

    def test_scan_preserves_duplicate_order_across_group_limit(self):
        for count in (8, 91, 92):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                files = {}
                for index in range(count + 2):
                    name = f"module{index:03}.py"
                    data = f"a=1\nb=2\nc=3\nd=4\ne=5\nf={index % count}\n".encode()
                    files[name] = data
                    (root / name).write_bytes(data)
                self.assertEqual(m.scan(root)["duplicates"], list(m.duplicates(files)))

    def test_nested_functions_and_decorator(self):
        data = b"@wrap\ndef f(xs):\n    def g(x):\n        return x or 1\n    return [g(x) for x in xs if x]\n"
        function = m.ast.parse(data).body[0]
        self.assertEqual(m.controls(function), (0, 0))
        self.assertEqual(m.controls(function.body[0]), (0, 0))
        self.assertEqual(m.controls(function.body[1]), (1, 2))
        self.assertEqual(list(m.python_rows(data)), [["f", 1, 5, 1, 3], ["g", 3, 2, 0, 2]])

    def test_report_preserves_bytes_and_escapes_notes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "test_a.py").write_bytes(b"def a():\r\n    return 1\r\n")
            (root / "README.md").write_text("Read [a](test_a.py).")
            before = m.scan(root)
            self.assertEqual(before["files"]["test_a.py"]["lines"], 2)
            self.assertEqual(before["files"]["test_a.py"]["kind"], "tests")
            self.assertEqual(before["files"]["README.md"]["words"], [2])
            output = io.StringIO()
            with redirect_stdout(output):
                m.render(before, before, "<script>", [root / "README.md"])
            self.assertNotIn("<script>", output.getvalue())
            self.assertIn("&lt;script&gt;", output.getvalue())
            self.assertIn("test_a.py:1 a", output.getvalue())

    @patch.object(m, "rust_parser", side_effect=ImportError("parser missing"))
    def test_missing_rust_review_and_symlink(self, _missing):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "main.rs"
            path.write_text("fn main() {}")
            with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                m.charts("Before", m.scan(root))
            with linked_entry(path, "alias") as alias:
                with self.assertRaisesRegex(ValueError, "linked path") as caught:
                    m.scan(root)
                self.assertIn(str(alias), str(caught.exception))
            self.assertEqual(list(m.scan(root)["files"]), ["main.rs"])


class GroupingBoundaryTests(unittest.TestCase):
    def test_report_matches_pairwise_order_at_group_limits(self):
        for distinct, copies in ((91, 2), (92, 2), (128, 4), (129, 4)):
            with self.subTest(distinct=distinct):
                bodies = [b"", b"\xff"] + [
                    f"a\nb\nc\n{i}\n".encode() for i in range(distinct - 2)
                ]
                files = dict(enumerate(bodies * copies))
                self.assertEqual(list(m.report_duplicates(files)), list(m.duplicates(files)))
