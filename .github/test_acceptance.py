"""Exercise the public comparison and review commands in independent directories."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Acceptance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        for name in ("before", "after"):
            folder = self.work / name
            folder.mkdir()
            (folder / "test_real.py").write_text(
                "import unittest\nclass Check(unittest.TestCase):\n"
                "    def test_value(self): self.assertEqual(1 + 1, 2)\n"
            )
            (folder / "guide.md").write_text("word " * 21)
        self.folder = self.work / "evidence"
        self.records = self.folder / "review.json"
        self.report = self.folder / "comparison.json"
        self.commands = self.work / "checks.json"
        self.suite = ["{python}", "-B", "-m", "unittest", "discover", "-v"]
        self.commands.write_text(json.dumps([self.suite]))

    def invoke(self, code, tool, *args):
        cmd = [sys.executable, "-B", ROOT / tool, *args]
        run = subprocess.run(cmd, cwd=self.work, capture_output=True, text=True)
        self.assertEqual(run.returncode, code, run.stderr)
        return run.stdout

    def compare(self, code=3):
        self.invoke(code, "compare.py", "before", "after", "evidence", "--trusted", self.commands)
        self.assertTrue(json.loads(self.report.read_bytes())["blocked"])

    def complete(self):
        data = json.loads(self.records.read_bytes())
        self.assertEqual([r["phase"] for r in data["reviews"]], ["before", "after"])
        for row in data["reviews"]:
            row.update(decision="exception", reason="Required fixture wording tests the word limit")
        self.records.write_text(json.dumps(data))

    def check(self, code=2):
        return self.invoke(code, "review.py", "evidence", "--check")

    def test_review_required(self):
        self.compare()
        self.invoke(2, "review.py", "evidence")
        self.check()
        self.complete()
        self.assertIn("Accepted comparison", self.check(0))
        self.records.unlink()
        self.check()

    def test_changed_inputs(self):
        self.compare()
        self.complete()
        for path in (
            self.report,
            self.folder / "after-1.log",
            self.work / "after/guide.md",
            self.work / "before/guide.md",
        ):
            with self.subTest(path=path):
                data = path.read_bytes()
                path.write_bytes(data + b" ")
                self.check()
                path.write_bytes(data)
        self.check(0)

    def test_missing_original_decision(self):
        self.compare()
        self.complete()
        data = json.loads(self.records.read_bytes())
        data["reviews"].pop(0)
        self.records.write_text(json.dumps(data))
        self.check()

    def test_protected_change(self):
        (self.work / "after/test_added.py").write_text("pass")
        self.compare(1)
        self.complete()
        self.check()

    def test_failed_command(self):
        self.commands.write_text(json.dumps([["{python}", "-c", "raise SystemExit(1)"]]))
        self.compare(1)
        self.complete()
        self.check()

    def test_untrusted_scan(self):
        self.invoke(3, "compare.py", "before", "after", "evidence")
        self.complete()
        self.check()

    def test_no_findings(self):
        for name in ("before", "after"):
            (self.work / name / "guide.md").write_text("Short.")
        self.compare()
        self.assertEqual(json.loads(self.records.read_bytes())["reviews"], [])
        self.check(0)

    def test_matching_output(self):
        self.commands.write_text(json.dumps([self.suite, ["{output}", "{python}", "-c", "print('same')"]]))
        self.compare()
        self.complete()
        self.check(0)

    def test_output_regression(self):
        for name, expr in (("before", 's.replace("X", value)'), ("after", 're.sub("X", value, s)')):
            (self.work / name / "app.py").write_text(
                'import re\ns="Save to X"\nfor value in ["Desktop", r"C:\\new", "", chr(233)]:\n'
                f'    print(ascii({expr}))\n')
        self.commands.write_text(json.dumps([self.suite,
                                             ["{output}", "{python}", "-B", "app.py"]]))
        self.compare(1)
        self.assertTrue(json.loads(self.report.read_bytes())["test_change"])
        self.check()

    def test_skip_requires_exception(self):
        self.add_skip('no camera')
        self.compare()
        data = json.loads(self.records.read_bytes())
        skips = [r for r in data["reviews"] if r["finding"][0] == "skipped test"]
        self.assertEqual(len(skips), 2)
        for row in data["reviews"]:
            row.update(decision="keep", reason="Camera is optional for this build")
        self.records.write_text(json.dumps(data))
        self.check()
        for row in skips:
            row["decision"] = "exception"
        self.records.write_text(json.dumps(data))
        self.check(0)

    def test_unexplained_skip(self):
        self.add_skip('')
        self.compare(1)
        self.check()

    def add_skip(self, reason):
        for name in ("before", "after"):
            with (self.work / name / "test_real.py").open("a") as stream:
                stream.write(f"    @unittest.skip({reason!r})\n    def test_camera(self): pass\n")

    def test_no_tests(self):
        self.commands.write_text(json.dumps([["{python}", "-c", "pass"]]))
        self.compare(1)
        self.check()

    def test_probe_alone(self):
        self.commands.write_text(json.dumps([["{output}", "{python}", "-c", "print(1)"]]))
        self.compare(1)
        self.check()

    def test_empty_probe(self):
        self.commands.write_text(json.dumps([self.suite, ["{output}", "{python}", "-c", "pass"]]))
        self.compare(1)

    def test_removed_assertion(self):
        path = self.work / "after/test_real.py"
        path.write_text(path.read_text().replace("self.assertEqual(1 + 1, 2)", "pass"))
        self.compare(1)
        self.assertEqual(json.loads(self.report.read_bytes())["protected"], ["test_real.py"])

    def test_placeholder(self):
        self.compare()
        self.complete()
        data = json.loads(self.records.read_bytes())
        data["reviews"][0]["reason"] = " TBD. "
        self.records.write_text(json.dumps(data))
        self.check()

    def test_changed_by_suite(self):
        command = ["{python}", "-c", "open('extra.py', 'w').close()"]
        self.commands.write_text(json.dumps([self.suite, command]))
        self.invoke(2, "compare.py", "before", "after", "evidence", "--trusted", self.commands)
        self.assertFalse(self.report.exists())

    def test_fresh_build_directory(self):
        command = ["{output}", "{python}", "-c", "import os; os.mkdir('target'); print('built')"]
        self.commands.write_text(json.dumps([self.suite, command]))
        self.compare()
        self.complete()
        self.check(0)
        (self.work / "after/target").rmdir()
        self.check()

    def test_same_docstring_different_skips(self):
        for name in ("before", "after"):
            folder = self.work / name
            (folder / "config.py").write_text(f"first = {name == 'before'}\n")
            (folder / "test_real.py").write_text(
                "import unittest, config\n"
                "class Check(unittest.TestCase):\n"
                "    @unittest.skipIf(config.first, 'offline')\n"
                "    def test_one(self):\n"
                "        'Same description.'\n"
                "    @unittest.skipUnless(config.first, 'offline')\n"
                "    def test_two(self):\n"
                "        'Same description.'\n"
            )
        self.compare(1)
        report = json.loads(self.report.read_bytes())
        self.assertTrue(report["test_change"])
        self.assertIn("test_one", report["before"]["checks"][0]["summary"]["skips"][0][0])
