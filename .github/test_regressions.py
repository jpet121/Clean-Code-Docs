"""Guard method extraction and pytest outcome reporting."""

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from importlib.util import find_spec
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import measure
import review
from collect_tests import Results
from extract_branch import draft

sys.path.pop(0)


class ExtractionSafety(unittest.TestCase):
    def test_existing_attribute(self):
        for binding in ("_get = 42", "_get: int", "import math as _get", "x, _get = 1, 2"):
            with self.subTest(binding=binding), self.assertRaises(ValueError):
                source = f"class Box:\n    {binding}\n    def get(self, x):\n        if x:\n            return x\n"
                draft(source.encode(), "Box.get", "_get")

    def test_docstring_only(self):
        with self.assertRaisesRegex(ValueError, "returning branch"):
            draft(b'class Box:\n    def get(self):\n        """Reserved."""\n', "Box.get", "_get")


class Outcomes(unittest.TestCase):
    @unittest.skipUnless(find_spec("pytest"), "optional pytest")
    def test_xfail_without_reason(self):
        import pytest

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test_isolated_pytest_marks.py"
            path.write_text(
                "import pytest\n"
                "@pytest.mark.xfail\n"
                "def test_expected(): assert False\n"
                "@pytest.mark.skip\n"
                "def test_skipped(): pass\n"
            )
            collector = Results()
            with redirect_stdout(StringIO()):
                code = pytest.main(
                    ["-q", "-p", "no:cacheprovider", "--import-mode=importlib", str(path)],
                    plugins=[collector],
                )
            self.assertEqual(code, 0)
            self.assertEqual([row[1] for row in collector.rows], ["xfail", "skipped"])


class Similarity(unittest.TestCase):
    def test_strict_binary_threshold(self):
        data = b"\xffabcd"
        for other, count in [(b"\xffabcx", 0), (b"\xffabcde", 1)]:
            self.assertEqual(len(list(measure.duplicates({"a": data, "b": other}))), count)


class ReviewRecords(unittest.TestCase):
    def test_individual_decisions(self):
        files = {
            "a.py": {"kind": "code", "calls": [["f", 1, 40, 3, 8], ["g", 42, 41, 2, 4]]},
            "b.rs": {"kind": "tests", "calls": [["t", 1, 10, 4, 2]], "review": ["macro"]},
            "c.md": {"kind": "docs", "lines": 121, "words": [20, 21]},
        }
        report = {"after": {"files": files, "duplicates": [["a", "b", 0.95, False]]}}
        expected = review.checklist(json.dumps(report).encode())
        self.assertEqual(len(expected["reviews"]), 6)
        complete = deepcopy(expected)
        for row in complete["reviews"]:
            row.update(decision="keep", reason="Reviewed against the fixture")
        review.verify(expected, complete)
        for key, value in [("decision", "fix"), ("reason", " "), ("finding", [])]:
            saved = deepcopy(complete)
            saved["reviews"][-1][key] = value
            with self.assertRaises(ValueError):
                review.verify(expected, saved)
        with self.assertRaises(ValueError):
            review.verify(expected, dict(complete, sha256="stale"))
        with self.assertRaises(ValueError):
            review.verify(expected, dict(complete, reviews=complete["reviews"][:-1]))
