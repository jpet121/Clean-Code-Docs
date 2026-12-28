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
            (folder / "guide.md").write_text("word " * 21)
        self.folder = self.work / "evidence"
        self.records = self.folder / "review.json"
        self.report = self.folder / "comparison.json"
        self.commands = self.work / "checks.json"
        self.commands.write_text(json.dumps([["{python}", "-c", "print('test_example ... ok')"]]))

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
        self.commands.write_text(json.dumps([["{output}", "{python}", "-c", "print('same')"]]))
        self.compare()
        self.complete()
        self.check(0)

    def test_output_regression(self):
        for name, expr in (("before", 's.replace("X", value)'), ("after", 're.sub("X", value, s)')):
            (self.work / name / "app.py").write_text(
                'import re\ns="Save to X"\nfor value in ["Desktop", r"C:\\new", "", chr(233)]:\n'
                f'    print(ascii({expr}))\n')
        self.commands.write_text(json.dumps([["{python}", "-c", "print('test_same ... ok')"],
                                             ["{output}", "{python}", "-B", "app.py"]]))
        self.compare(1)
        self.assertTrue(json.loads(self.report.read_bytes())["test_change"])
        self.check()

    def test_skip_requires_exception(self):
        self.commands.write_text(json.dumps([["{python}", "-c",
            """print("test_a ... ok"); print("test_b ... skipped 'no camera'")"""]]))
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
        self.commands.write_text(json.dumps([["{python}", "-c",
            """print("test_a ... ok"); print("test_b ... skipped ''")"""]]))
        self.compare(1)
        self.check()
