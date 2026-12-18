import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import python_focus as pf
sys.path.pop(0)


class Batch(unittest.TestCase):
    def capture(self, source, guide, old=None):
        (self.root/'a.py').write_text(source)
        (self.root/'b.py').write_text('def f(): return '+('(1)' if old else '1'))
        (self.root/'guide.md').write_text(guide)
        snap = pf.scan(self.root)
        pf.batch.capture(self.root, snap, old, ['a.py:one','a.py:two','b.py:f'],
                         ['guide.md:3-3','guide.md:7-7'], pf.locate)
        return snap

    def test_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            self.root = Path(temp)
            (self.root/'other.md').write_text('# Help\n')
            source = 'from .b import f\ndef one():\n    "doc"\n    return f()\n# gap\ndef two(): return 2\n'
            guide = '# Title\n\nTry [this](other.md#help).\n\nGap.\n\nUse `x`.\n'
            old = self.capture(source, guide)
            source = source.replace('return f()', 'return (f())').replace('return 2', 'return (2)')
            guide = guide.replace('Try', 'See').replace('Use', 'Run')
            self.capture(source, guide, old)
            for a,b in [('(2)','2'), ('gap','other'), ('doc','new'), ('f()', '1'), ('one()', 'one(x)')]:
                with self.subTest(a=a), self.assertRaises(ValueError):
                    self.capture(source.replace(a,b), guide, old)
            for a,b in [('Gap','New'), ('Run','Use'), ('`x`','`y`'), ('help','missing'),
                        ('other.md','absent.md'), ('other.md#help','guide.md#title')]:
                with self.subTest(a=a), self.assertRaises(ValueError):
                    self.capture(source, guide.replace(a,b), old)

    def test_overlap(self):
        with self.assertRaises(ValueError):
            pf.batch.freeze(b'123', [(0,2,'a'),(1,3,'b')])

    def test_same_page(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'guide.md').write_text('# Local heading\n')
            def links(text):
                return pf.batch.links(root, 'guide.md', text)['links']
            self.assertEqual(links('[here](#local-heading)'), ['#local-heading'])
            for href in ('#unknown', '#', '', '../outside.md#local-heading'):
                with self.subTest(href=href), self.assertRaises(ValueError):
                    links(f'[bad]({href})')

    def test_link_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'other.md').write_text('# Help\n```\n# Fake\n```\n')
            literal = '`[example](absent.md)`'
            self.assertEqual(pf.batch.links(root, 'guide.md', literal),
                             dict(links=[], literals=[literal]))
            for text in ('![image](other.md)', '[bad](other.md#fake)', '[abs](/missing)'):
                with self.subTest(text=text), self.assertRaises(ValueError):
                    pf.batch.links(root, 'guide.md', text)

class PassageTotals(unittest.TestCase):
    def test_unique_files(self):
        for name, label in [('a','1 file ·'), ('b','2 files ·')]:
            rows = [dict(spec=f'{path}.md:{i}-{i}', words=2) for i,path in enumerate(['a',name],1)]
            self.assertIn(label, next(pf.passages.summary(rows, rows)))
