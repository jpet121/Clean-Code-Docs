"""Run with python3 -B -m unittest discover -s .github."""

import json
import unittest

from verify import ROOT, check_evidence, check_link, check_table


class VerificationTests(unittest.TestCase):
    def test_link_boundaries(self):
        doc = ROOT / "README.md"
        for target in ("SKILL%2Emd", "#start", "https://example.org:443"):
            with self.subTest(target=target):
                check_link(doc, target)
        for target in ("  ", "//", "https://example.org:bad", "https://example.org:65536"):
            with self.subTest(target=target), self.assertRaises(SystemExit):
                check_link(doc, target)

    def test_conflicting_measurements(self):
        check_evidence()
        report = (ROOT / "VALIDATION.md").read_text(encoding="utf-8")
        trials = json.loads((ROOT / "assets/results.json").read_bytes())["trials"]
        for heading in ("Maintained source totals", "Source breakdown"):
            with self.subTest(heading=heading):
                start = report.index("| Mixed |", report.index("## " + heading))
                end = report.index("\n", start)
                cells = report[start:end].split("|")
                cells[3] = " 999 "
                conflict = report[:start] + "|".join(cells) + "\n" + report[start:]
                with self.assertRaises(SystemExit):
                    check_table("Mixed", trials["mixed"], conflict)
