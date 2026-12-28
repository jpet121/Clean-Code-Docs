import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from outcomes import parse


class Logs(unittest.TestCase):
    def test_named_skips(self):
        for raw in [b"test_a ... ok\ntest_b ... skipped 'offline'\nRan 2 tests in 0s\nOK (skipped=1)",
                    b"a.py::a PASSED [ 50%]\na.py::b SKIPPED (offline) [100%]\n1 skipped",
                    b"test a ... ok\ntest b ... ignored, offline\n1 passed; 1 ignored"]:
            data = parse(raw)
            self.assertEqual(data["issues"], [])
            self.assertEqual(data["skips"][0][1], "offline")
            self.assertEqual(data["total"], 2)

    def test_incomplete_or_failed(self):
        for raw in [b"Ran 0 tests in 0s", b"test a ... ok\n2 ignored",
                    b"test a ... ok\ntest b ... FAILED", b"test a ... ok\nRan 2 tests in 0s",
                    b"a.py::a PASSED\na.py::b SKIPPED [100%]"]:
            self.assertTrue(parse(raw)["issues"], raw)
