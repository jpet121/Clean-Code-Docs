import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from outcomes import parse


class Logs(unittest.TestCase):
    def test_named_skips(self):
        for raw in [b"test_a ... ok\ntest_b ... skipped 'offline'\nRan 2 tests in 0s\nOK (skipped=1)",
                    b"collecting ... collected 2 items\na.py::a PASSED [ 50%]\na.py::b SKIPPED (offline) [100%]\n=== 1 passed, 1 skipped in 0.1s ===",
                    b"running 2 tests\ntest a ... ok\ntest b ... ignored, offline\ntest result: ok. 1 passed; 0 failed; 1 ignored"]:
            data = parse(raw)
            self.assertEqual(data["issues"], [])
            self.assertEqual(data["skips"][0][1], "offline")
            self.assertEqual(data["total"], 2)

    def test_incomplete_or_failed(self):
        for raw in [b"Ran 0 tests in 0s", b"test a ... ok\n2 ignored",
                    b"test a ... ok\ntest b ... FAILED", b"test a ... ok\nRan 2 tests in 0s",
                    b"a.py::a PASSED\na.py::b SKIPPED [100%]"]:
            self.assertTrue(parse(raw)["issues"], raw)

    def test_incomplete_evidence(self):
        for raw in (b"", b"test_a ... ok", b"test_a ... okay\nRan 1 test in 0s\nOK",
                    b"test_a ... ok\nRan 1 test in 0s", b"test_a ... ok\nRan 2 tests in 0s\nOK",
                    b"running 1 test\ntest a ... ok", b"collected 1 item\na.py::a PASSED"):
            self.assertTrue(parse(raw)["issues"], raw)

    def test_contradictory_summary(self):
        raw = b"collected 1 item\na.py::a PASSED\n=== 1 failed, 1 passed in 0.1s ==="
        self.assertTrue(parse(raw)["issues"])

    def test_each_run_needs_a_summary(self):
        first = b"test_a ... ok\nRan 1 test in 0s\nOK\n"
        second = b"test_b ... ok\nRan 1 test in 0s\n"
        self.assertTrue(parse(first + second)["issues"])
        self.assertFalse(parse(first + second + b"OK\n")["issues"])

    def test_unreported_expected_failure(self):
        raw = b"collected 2 items\na.py::a PASSED\na.py::b XFAIL\n"
        self.assertTrue(parse(raw + b"=== 1 passed in 0.1s ===")["issues"])
        self.assertFalse(parse(raw + b"=== 1 passed, 1 xfailed in 0.1s ===")["issues"])
