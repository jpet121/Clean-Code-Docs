import tempfile
import unittest
from pathlib import Path

from test_expand import expand


class SelectionTests(unittest.TestCase):
    def test_dep_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            entry = root / "lib.rs"
            entry.touch()
            (root / "a b.rs").touch()
            data = "out: lib.rs a\\ b.rs\n\nlib.rs:\na\\ b.rs:\n# env-dep:PRIVATE=abc.rs:\n"
            self.assertEqual(expand.workspace_inputs(data, root, entry), ["a b.rs", "lib.rs"])
            for bad in ("", "lib.rs:\n../missing.rs:\n", "a b.rs:\n"):
                with self.assertRaises(ValueError):
                    expand.workspace_inputs(bad, root, entry)

    def test_expected_order(self):
        builds = [{"inputs": ["a.rs", "b.rs"]}, {"inputs": ["a.rs"]}]
        rules = expand.input_rules(["a.rs=on,on", "b.rs=on,off"], {"a.rs", "b.rs"}, 2)
        expand.check_inputs(builds, rules)
        with self.assertRaises(ValueError):
            expand.check_inputs(builds[::-1], rules)

    def test_invalid_rules(self):
        for bad in (["a.rs=on"], ["a.rs=yes,no"], ["wrong.rs=on,on"], ["a.rs=on,on"] * 2):
            with self.assertRaises(ValueError):
                expand.input_rules(bad, {"a.rs"}, 2)

    def test_selection_drift(self):
        build = dict(label="a", compiler="rustc", features=[], package="a", crate="a",
                     inputs=["a.rs"], artifacts={})
        for other in ([], ["a.rs", "b.rs"], None):
            with self.assertRaises(ValueError):
                expand.compare_builds([build], [dict(build, inputs=other)])

    def test_mixed_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            root = folder / "project"
            root.mkdir()
            entry = root / "lib.rs"
            entry.touch()
            external = folder / "shared.rs"
            external.write_bytes(b"fn one() {}")
            generated = folder / "out.rs"
            generated.touch()
            deps = "lib.rs:\n../shared.rs:\n../out.rs:\n"
            allowed = {external: "@external/shared.rs", generated: "@generated/out.rs"}
            self.assertEqual(expand.workspace_inputs(deps, root, entry, allowed),
                             ["@external/shared.rs", "@generated/out.rs", "lib.rs"])
            with self.assertRaises(ValueError):
                expand.workspace_inputs(deps, root, entry, {external: "approved"})
            original = expand.external_files([external], root)
            external.write_bytes(b"fn two() {}")
            self.assertNotEqual(original, expand.external_files([external], root))
            for invalid in ([entry], [external, external], [root]):
                with self.assertRaises(ValueError):
                    expand.external_files(invalid, root)

    def test_generated_presence(self):
        key = "@generated/host.rs"
        rules = expand.input_rules([key + "=on,off"], {}, 2)
        builds = [{"inputs": [key], "artifacts": {"generated/host.rs": {}}},
                  {"inputs": [], "artifacts": {"generated/host.rs": {}}}]
        expand.check_inputs(builds, rules)
        with self.assertRaises(ValueError):
            expand.check_inputs(builds[::-1], rules)
        with self.assertRaises(ValueError):
            expand.check_inputs(builds, {"@generated/missing.rs": ["off", "off"]})

    def test_external_change(self):
        old = dict(label="a", compiler="rustc", features=[], package="a", crate="a",
                   inputs=["@external/a.rs"], artifacts={}, external_hashes={"@external/a.rs": "old"})
        with self.assertRaisesRegex(ValueError, "External Rust content"):
            expand.compare_builds([old], [dict(old, external_hashes={"@external/a.rs": "new"})])
