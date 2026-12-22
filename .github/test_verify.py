"""Run with python3 -B -m unittest discover -s .github."""

import unittest

from verify import ROOT, check_link


class VerificationTests(unittest.TestCase):
    def test_link_boundaries(self):
        doc = ROOT / "README.md"
        for target in ("SKILL%2Emd", "#start", "https://example.org:443"):
            with self.subTest(target=target):
                check_link(doc, target)
        for target in ("  ", "//", "https://example.org:bad", "https://example.org:65536"):
            with self.subTest(target=target), self.assertRaises(SystemExit):
                check_link(doc, target)
