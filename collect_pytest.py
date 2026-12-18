"""Child runner for trusted, local, serial pytest. Imported only by explicit opt-in."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sys

import pytest


class Evidence:
    def __init__(self):
        self.selected = []
        self.deselected = []
        self.finished = []
        self.config = {}

    def pytest_collection_finish(self, session):
        config = session.config
        self.selected = [item.nodeid for item in session.items]
        source = config.inipath
        self.config = {
            "version": pytest.__version__, "root": str(config.rootpath),
            "ini": str(source) if source else None,
            "ini_sha256": hashlib.sha256(source.read_bytes()).hexdigest() if source else None,
            "options": list(config.args),
            "plugins": sorted((dist.project_name, dist.version)
                              for _, dist in config.pluginmanager.list_plugin_distinfo()),
            "env_sha256": hashlib.sha256(json.dumps(
                [os.getenv(k) for k in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS",
                                        "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "PYTHONPATH")]
            ).encode()).hexdigest(),
        }

    def pytest_deselected(self, items):
        self.deselected.extend(item.nodeid for item in items)

    def pytest_runtest_logreport(self, report):
        if report.passed and report.when != "call":
            return
        expected = hasattr(report, "wasxfail")
        if report.failed or (expected and report.passed):
            status = "unexpected"
        elif expected:
            status = "xfail"
        else:
            status = report.outcome
        self.finished.append([report.nodeid, status, self.reason(report, expected)])

    @staticmethod
    def reason(report, expected):
        reason = ""
        if report.skipped:
            reason = getattr(report, "wasxfail", str(report.longrepr))
            if isinstance(report.longrepr, tuple) and not expected:
                reason = str(report.longrepr[-1])
        return reason

    def results(self):
        counts = Counter(status for _, status, _ in self.finished)
        if not counts["passed"] or counts["unexpected"]:
            raise ValueError("Need actual passes with no failures or unexpected passes")
        if self.selected != [node for node, _, _ in self.finished]:
            raise ValueError("Incomplete or reordered results. Use a serial suite without retries.")
        return dict(cases=self.finished, pytest_config=self.config,
                    deselected=self.deselected, outcomes=dict(counts))


def main():
    destination, *options = sys.argv[1:]
    evidence = Evidence()
    code = pytest.main(options, plugins=[evidence])
    if code != 0:
        raise SystemExit(code)
    with open(destination, "x") as stream:
        json.dump(evidence.results(), stream)


if __name__ == "__main__":
    main()
