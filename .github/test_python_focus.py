import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import python_focus as focus
sys.path.pop(0)


class PythonFocus(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.root = self.dir/"project"
        self.root.mkdir()
        self.source = self.root/"calc.py"
        self.source.write_text("def count(n):\n    'doc'\n    return n + 1\n")
        self.tests = self.root/"tests.py"
        self.tests.write_text(
            "import sys, unittest, calc\nclass Case(unittest.TestCase):\n"
            "    def test_count(self):\n        sys.argv = []\n"
            "        self.assertEqual(calc.count(2), 3)\n")
        self.before = ["--trusted", "--focus", "calc.py:count"]
        self.after = ["--trusted", "--after", "check <x> & y"]

    def invoke(self, *args, success=False):
        result = subprocess.run([sys.executable, "-B", str(ROOT/"python_focus.py"), "project", *args],
                                cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        if not success:
            self.assertFalse((self.dir/"report.html").exists())

    def edit(self):
        self.source.write_text(self.source.read_text().replace("n + 1", "1 + n"))

    def test_receipt(self):
        self.invoke(*self.before, success=True)
        self.edit()
        self.invoke(*self.after, success=True)
        report = (self.dir/"report.html").read_text()
        self.assertIn("check &lt;x&gt; &amp; y", report)
        data = json.loads((self.dir/"after.json").read_text())
        self.assertEqual(data["files"]["tests.py"]["kind"], "tests")
        self.assertEqual(data["cases"], ["tests.Case.test_count"])

    def test_no_trust(self):
        self.invoke(*self.before[1:])
        self.assertFalse((self.dir/"before.log").exists())

    def test_empty(self):
        self.tests.write_text("")
        self.invoke(*self.before)

    def test_skips(self):
        self.tests.write_text(self.tests.read_text()+"    def test_skip(self): self.skipTest('skip')\n")
        self.invoke(*self.before)

    def test_wrong_answer(self):
        self.invoke(*self.before, success=True)
        self.source.write_text(self.source.read_text().replace("n + 1", "n - 1"))
        self.invoke(*self.after)

    def test_test_drift(self):
        self.invoke(*self.before, success=True)
        self.edit()
        self.tests.write_text(self.tests.read_text().replace("test_count", "test_other"))
        self.invoke(*self.after)

    def test_log_drift(self):
        self.invoke(*self.before, success=True)
        self.edit()
        (self.dir/"before.log").write_text("OK")
        self.invoke(*self.after)

    def test_scope(self):
        data = self.source.read_bytes()
        frozen = focus.scope(data, "count")[0]
        for altered in [data.replace(b"(n)", b"(x)"), data.replace(b"doc", b"new"),
                        data + b"value = 2\n", data + b"def other(): pass\n",
                        data + b"def _f(): pass\ndef _f(): pass\n"]:
            with self.assertRaises(ValueError):
                focus.scope(altered, "count", frozen)
