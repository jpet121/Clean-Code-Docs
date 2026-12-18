import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from extract_branch import draft
sys.path.pop(0)


class Extraction(unittest.TestCase):
    example = b"""class Box:
    def f(self, n: int) -> int:
        # retain conditions
        if n > 0:
            # positive
            return n * 3
        else:
            return n - 1
"""

    def test_branch(self):
        for source in [self.example, self.example.rstrip(), self.example.replace(b"\n", b"\r\n")]:
            result = draft(source, "Box.f", "_positive")
            for comment in (b"# positive", b"# retain conditions"):
                self.assertEqual(result.count(comment), 1)
            env = {}
            exec(result, env)
            self.assertEqual([env["Box"]().f(i) for i in range(-2,3)], [-3,-2,-1,3,6])

    def test_rejections(self):
        for src in (self.example.replace(b"return n *", b"yield n *"),
                    self.example.replace(b"n: int", b"n: int = 1"),
                    self.example.replace(b"n > 0", b"(x := n) > 0"),
                    self.example + b"    def _positive(self): pass\n"):
            with self.assertRaises(ValueError):
                draft(src, "Box.f", "_positive")
