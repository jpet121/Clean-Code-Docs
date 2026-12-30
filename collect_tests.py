"""Process-local test collection for trusted projects."""

import json
import sys
import unittest
from collections import Counter
from pathlib import Path


def _reason(report, status):
    reason = getattr(report, "wasxfail", getattr(report, "longrepr", ""))
    if status == "skipped" and isinstance(reason, tuple):
        reason = str(reason[-1]).removeprefix("Skipped: ").strip()
        if reason in ("Skipped", "unconditional skip"):
            reason = ""
    return str(reason)


class Results:
    def __init__(self):
        self.rows = []
        self.excluded = []

    def pytest_deselected(self, items):
        self.excluded.extend(t.nodeid for t in items)

    def pytest_runtest_logreport(self, report):
        expected = hasattr(report, "wasxfail")
        if report.failed or (expected and report.passed):
            raise ValueError("Failure or unexpected pass")
        if report.skipped:
            status = "xfail" if expected else report.outcome
            reason = _reason(report, status)
            self.rows.append([report.nodeid, status, reason])
        elif report.when == "call":
            self.rows.append([report.nodeid, report.outcome, ""])


def _counts(rows):
    if any(state == "skipped" and not reason for _, state, reason in rows):
        raise ValueError("Missing skip reason")
    return Counter(row[1] for row in rows)


def _pytest(config):
    import pytest

    collector = Results()
    flags = ["-p", "no:cacheprovider", "--strict-config", "--strict-markers", "-v"]
    if config["config"]:
        flags += ["-c", config["config"]]
    if config["markers"]:
        flags += ["-m", config["markers"]]
    code = pytest.main(flags + [config["tests"]], plugins=[collector])
    counts = _counts(collector.rows)
    if code or not counts["passed"]:
        raise ValueError("Require passing tests")
    return {
        "cases": collector.rows,
        "outcomes": counts,
        "deselected": collector.excluded,
        "pytest_config": {"version": pytest.__version__, "selection": config},
    }


def run(config):
    if config["pytest"]:
        return _pytest(config)
    suite = unittest.defaultTestLoader.discover(config["tests"])
    cases = []

    class Record(unittest.TextTestResult):
        def addSuccess(self, test):
            cases.append(test.id())
            super().addSuccess(test)

    result = unittest.TextTestRunner(resultclass=Record, verbosity=2).run(suite)
    if not cases or not result.wasSuccessful() or result.testsRun != len(cases) or result.skipped:
        raise ValueError("Require a complete passing suite")
    return {"cases": cases}


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    options = json.loads(sys.argv[2])
    sys.argv = ["checks"]
    sys.path.insert(0, str(Path.cwd()))
    dest.write_text(json.dumps(run(options)), encoding="utf8")
