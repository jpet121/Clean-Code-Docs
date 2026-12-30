import itertools
import random
import unittest
from difflib import SequenceMatcher
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_expand import expand, measure


class ProfileTests(unittest.TestCase):
    def plan(self, profiles):
        args = SimpleNamespace(profile=profiles, package=None, features=None,
                               no_default_features=False, stable_crate=None)
        def fake(root, cfg):
            cfg.meta = dict(packages=[dict(name="member", features={"std": [], "fast": []})])
            return [("member", root)]
        with patch.object(expand, "members", fake):
            return expand.selections(Path("."), args)

    def test_independent_flags(self):
        plans = self.plan(["member=fast,std", "member=default,std", "member="])
        self.assertEqual([expand.options(SimpleNamespace(**vars(c), bin=None, test=None))
                          for _, _, c, _ in plans], [
            ["--lib", "--features", "fast,std", "--no-default-features"],
            ["--lib", "--features", "std"], ["--lib", "--no-default-features"]])
        self.assertEqual(len({d for _, _, _, d in plans}), 3)

    def test_invalid_flags(self):
        for bad in (["member=missing"], ["member=std,fast", "member=fast,std"],
                    ["member=std,,fast"], ["member"]):
            with self.assertRaises(ValueError):
                self.plan(bad)


def reference_length(a, b):
    row = [0] * (1 + len(b))
    for x in a:
        old = row
        row = [0]
        for j, y in enumerate(b):
            row.append(old[j] + 1 if x == y else max(row[-1], old[j + 1]))
    return row[-1]


class BinaryTests(unittest.TestCase):
    def test_common_bytes(self):
        samples = [bytes(seq) for n in range(6) for seq in itertools.product((0, 255), repeat=n)]
        for a, b in itertools.product(samples, repeat=2):
            self.assertEqual(measure.common_bytes(a, b), reference_length(a, b))

    def test_index_replacement(self):
        a = bytes(range(256))
        b = a[::-1]
        c = b[17:] + b[:17]
        with patch.object(measure, "byte_masks", wraps=measure.byte_masks) as build:
            pairs = list(measure.duplicates({"a": a, "b": b, "c": c}))
            self.assertEqual(pairs, [["b", "c", 239 / 256, False]])
            self.assertEqual(build.call_count, 2)

    def test_near_copy_skips_bound(self):
        a = bytes(range(256))
        with patch.object(measure, "common_bytes", side_effect=AssertionError):
            for i in (0, 128, 255):
                b = a[:i] + bytes([a[i] ^ 1]) + a[i + 1:]
                self.assertEqual(list(measure.duplicates({"a": a, "b": b})),
                                 [["a", "b", 255 / 256, False]])

    def test_binary_run_offsets_and_ties(self):
        for n in (255, 256, 257):
            for body in (b"a" * n, b"ab" * (n // 2) + b"a" * (n % 2)):
                a = b"!" + body + b"!"
                b = b"!!" + body[:100] + b"x" * (n - 200) + body[:100] + b"!"
                bounds = (1, n + 1, 2, n + 2)
                oracle = SequenceMatcher(None, a, b, autojunk=False)
                self.assertEqual(measure.binary_run(a, b, *bounds),
                                 oracle.find_longest_match(*bounds))

    def test_binary_threshold(self):
        a = bytes(range(200)) + b"\xff" * 50
        for n in (199, 200, 201):
            b = a[:n] + b"\xfe" * (250 - n)
            pairs = list(measure.duplicates({"a": a, "b": b}))
            self.assertEqual(pairs, [["a", "b", n / 250, False]] if n > 200 else [])
        with patch.object(measure, "BinaryMatcher", side_effect=AssertionError):
            self.assertEqual(list(measure.duplicates({"a": a, "b": a[::-1]})), [])

    def test_exact_matching_blocks(self):
        rng = random.Random(38)
        tiny = [bytes(seq) for n in range(5) for seq in itertools.product(range(2), repeat=n)]
        pairs = list(itertools.product(tiny, repeat=2))
        pairs.extend((bytes(rng.choices(range(4), k=rng.randrange(80))),
                      bytes(rng.choices(range(4), k=rng.randrange(80)))) for _ in range(500))
        for a, b in pairs:
            expected = SequenceMatcher(None, a, b, autojunk=False)
            actual = measure.BinaryMatcher(None, a, b, autojunk=False)
            self.assertEqual(expected.get_matching_blocks(), actual.get_matching_blocks(), (a, b))


class CombinedTests(unittest.TestCase):
    def test_tests_select_features_separately(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder) / "src"
            log = root.parent / "tests.log"
            plans = ProfileTests().plan(["member=fast,std", "member=default"])
            for _, _, config, _ in plans:
                config.bin = config.test = None
            with patch.object(expand.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    expand.test_profiles(root, plans, "tests", log)
                run.assert_not_called()
                expand.test_profiles(root, plans, "lib,tests", log)
                self.assertEqual(run.call_count, 2)
                self.assertEqual(run.call_args_list[0].args[0][-4:],
                                 ["--lib", "--features", "fast,std", "--no-default-features"])
                self.assertEqual(run.call_args_list[1].args[0][-1], "--tests")
                with self.assertRaises(FileExistsError):
                    expand.test_profiles(root, plans, "lib,tests", log)

    def test_scan_fails_closed(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder) / "src"
            root.mkdir()
            (root / "lib.rs").write_text("fn main() {}")
            path = root.parent / "before.json"
            args = SimpleNamespace(project=root, snapshot=path, save=None, scan=True)
            with patch.object(expand, "batch", side_effect=RuntimeError()):
                with self.assertRaises(RuntimeError):
                    expand.capture(args)
            self.assertFalse(path.exists())
            path.write_text("keep")
            with self.assertRaises(ValueError):
                expand.capture(args)
            self.assertEqual(path.read_text(), "keep")

    def test_cache_boundary(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "target"
            target.mkdir()
            args = SimpleNamespace(project=root, snapshot=root.parent / "fresh-native-test.json",
                                   save=None, scan=True, reuse_target=True)
            with patch.dict(expand.os.environ, CARGO_TARGET_DIR=str(target)):
                with self.assertRaisesRegex(ValueError, "separate"):
                    expand.capture(args)

    def test_role_review(self):
        snapshot = {"files": {"cli/compile_test.rs": {"kind": "tests"},
                              "pkg/tests/helper.rs": {"kind": "tests"}}}
        self.assertEqual(measure.review_roles(snapshot, snapshot), ["cli/compile_test.rs"])
        snapshot["files"]["cli/compile_test.rs"]["kind"] = "code"
        self.assertFalse(measure.review_roles(snapshot, snapshot))
