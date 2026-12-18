"""Integration tests for independent pytest collection, selection and method checks."""
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import python_focus as focus
import measure
sys.path.pop(0)


class Boundaries(unittest.TestCase):
    def test_nested_scope(self):
        source = b"class Outer:\n    class Group:\n        @staticmethod\n        def f(x): return x\n"
        old = focus.scope(source, "Outer.Group.f")[0]
        helper = b"        def _inner(self): pass\n"
        for new in [source+helper, source.replace(b"        @", helper+b"        @")]:
            focus.scope(new, "Outer.Group.f", old)
        for new in [source.replace(b"staticmethod", b"classmethod"), source+b"def _escape(): pass\n",
                    source.replace(b"Group", b"Other"), source.replace(b"f(x)", b"f(x=1)")]:
            with self.assertRaises(ValueError):
                focus.scope(new, "Outer.Group.f", old)

    def test_counts_and_order(self):
        old = dict(cases=[["one","passed",""],["one","passed",""],["two","skipped","late"]],
                   outcomes=dict(passed=2, skipped=1), pytest_config=dict(version="8"), deselected=["slow"])
        new = deepcopy(old)
        new["cases"].reverse()
        self.assertIn("Order changed", focus.comparison(old, new))
        for key, replacement in [("cases", new["cases"][:-1]), ("pytest_config", dict(version="9")),
                                 ("deselected", ["different"]), ("outcomes", {"passed":3})]:
            with self.assertRaises(ValueError):
                focus.comparison(old, dict(old, **{key: replacement}))
        new["cases"][0][2] = "new reason"
        with self.assertRaises(ValueError):
            focus.comparison(old, new)
        with self.assertRaises(ValueError):
            focus.comparison(dict(cases=["a","b"]),dict(cases=["b","a"]))

    def test_companion(self):
        old = dict(cases=list(range(251)), deselected=[], pytest_config={})
        shown = measure.report_inventory(old)
        self.assertEqual(shown["cases"]["count"], len(old["cases"]))
        old["cases"].reverse()
        self.assertNotEqual(shown["cases"], measure.report_inventory(old)["cases"])


@unittest.skipUnless(find_spec("pytest"), "optional pytest")
class Profiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.project = self.work/"project"
        self.project.mkdir()
        self.config = self.project/"suite.ini"
        self.config.write_text("[pytest]\nmarkers = slow: additional cases\naddopts = -ra\n")
        self.source = self.project/"calc.py"
        self.source.write_text("class Box:\n    def inc(self, x): return x + 1\n")
        self.tests = self.project/"test_calc.py"
        self.tests.write_text("""import pytest
from calc import Box

@pytest.mark.parametrize('x', [1, 2, 3])
def test_add(x): assert Box().inc(x) == x + 1

@pytest.mark.skip(reason='requires special fixture')
def test_skip(): pass

@pytest.mark.xfail(reason='known issue')
def test_expected(): assert False

@pytest.mark.slow
def test_optional(): pass
""")
        self.before = ["--pytest", "--focus", "calc.py:Box.inc", "--config", "suite.ini",
                       "--markers", "not slow"]
        self.after = ["--after", "reviewed"]

    def invoke(self, args, ok=True):
        cmd = [sys.executable, "-B", str(ROOT/"python_focus.py"), "project", "--trusted", *args]
        result = subprocess.run(cmd, cwd=self.work, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if not ok:
            self.assertFalse((self.work/"report.html").exists())

    def edit(self):
        self.source.write_text(self.source.read_text().replace("x + 1", "1 + x"))

    def test_configured(self):
        self.invoke(self.before)
        self.edit()
        self.invoke(self.after)
        snap = json.loads((self.work/"after.json").read_text())
        self.assertEqual(snap["outcomes"], {"passed":3,"skipped":1,"xfail":1})
        self.assertEqual(snap["deselected"], ["test_calc.py::test_optional"])

    def test_changed_config(self):
        self.invoke(self.before)
        self.edit()
        self.config.write_text(self.config.read_text()+"\n")
        self.invoke(self.after, False)

    def test_xpass(self):
        self.tests.write_text(self.tests.read_text().replace("assert False","assert True"))
        self.invoke(self.before, False)

    def test_empty_selection(self):
        self.invoke(self.before[:-1]+["slow and not slow"], False)

    def test_changed_ids(self):
        self.tests.write_text(self.tests.read_text().replace("[1, 2, 3]", "[1, 2, Box().inc(-1)]"))
        self.invoke(self.before)
        self.source.write_text(self.source.read_text().replace("x + 1", "1 if x == -1 else x + 1"))
        self.invoke(self.after, False)
        self.assertIn("passed", (self.work/"after.log").read_text())
