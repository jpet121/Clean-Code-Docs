import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import python_focus as pf
from measure import focus_tables, scan
from passages import passage
sys.path.pop(0)


class MultiFile(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work/"code"
        self.root.mkdir()
        self.a = self.root/"a.py"
        self.b = self.root/"b.py"
        self.a.write_text("def one(): return 1\n")
        self.b.write_text("class B:\n    def two(self): return 2\n")
        self.doc = self.root/"README.md"
        self.doc.write_text("# Title\n\nUse `x` with care.\n\n[Next](docs.rst)\n")
        (self.root/"docs.rst").write_text("Run both steps in order.\n")
        (self.root/"test_case.py").write_text(
            "import unittest, a, b\nclass Checks(unittest.TestCase):\n"
            "    def test_pair(self): self.assertEqual(a.one()+b.B().two(), 3)\n")
        self.spec = "README.md:3-3"

    def part(self, old=None):
        return passage(self.root, scan(self.root)["files"], self.spec, old)

    def test_resize_and_freeze(self):
        old = self.part()
        self.doc.write_text("# Title\n\nTry `x`.\nCheck output.\n\n[Next](docs.rst)\n")
        self.assertEqual(self.part(old["frozen"])["lines"], 2)
        good = self.doc.read_text()
        for a,b in [("Title","Other"), ("docs.rst","gone"), ("`x`","`y`"), ("Check","<tag>")]:
            self.doc.write_text(good.replace(a,b))
            with self.assertRaises(ValueError):
                self.part(old["frozen"])

    def test_invalid_spans(self):
        for span in ["0-2","2-1","3-99","three","3-4"]:
            self.spec = "README.md:"+span
            with self.assertRaises(ValueError):
                self.part()

    def test_code_fence(self):
        self.doc.write_text("```python\n\nprint(1)\n\n```\n")
        with self.assertRaises(ValueError):
            self.part()

    def test_scope_drift(self):
        with self.assertRaises(ValueError):
            pf.plan(None, ["a.py:f","a.py:g"], [])
        before = scan(self.root)
        self.a.write_text("def one(): return +1\n")
        with self.assertRaises(ValueError):
            pf.validate_changes(scan(self.root), before, {"a.py","b.py"})
        self.doc.write_text("New unrelated text.")
        with self.assertRaises(ValueError):
            pf.validate_changes(scan(self.root), before, {"a.py"})

    def test_escape(self):
        self.doc.write_text("# Intro\n\nUse `<script>` here.\n")
        snap = dict(passages=[self.part()])
        buf = io.StringIO()
        with redirect_stdout(buf):
            focus_tables(snap, snap)
        self.assertIn("&lt;script&gt;",buf.getvalue())
        self.assertNotIn("<script>",buf.getvalue())

    def invoke(self,*args):
        cmd = [sys.executable, "-B", str(ROOT/"python_focus.py"), "code", "--trusted", *args]
        return subprocess.run(cmd,cwd=self.work,capture_output=True,text=True)

    def test_multi(self):
        pre = self.invoke("--focus","a.py:one","--also","b.py:B.two","--doc",self.spec,
                          "--doc","docs.rst:1-1","--show-focus")
        self.assertEqual(pre.returncode,0,pre.stderr)
        self.a.write_text("def one(): return +1\n")
        self.b.write_text("class B:\n    def two(self): return +2\n")
        self.doc.write_text(self.doc.read_text().replace("Use","Try"))
        (self.root/"docs.rst").write_text("Run both steps.\n")
        self.assertNotEqual(self.invoke("--after","notes","--doc",self.spec).returncode,0)
        post = self.invoke("--after","verified")
        self.assertEqual(post.returncode,0,post.stderr)
        report = (self.work/"report.html").read_text()
        for token in ["B.two","README.md:3-3","docs.rst:1-1","total words","Run both steps."]:
            self.assertIn(token,report)
        data = json.loads((self.work/"after.json").read_text())
        self.assertEqual(data["cases"],["test_case.Checks.test_pair"])
