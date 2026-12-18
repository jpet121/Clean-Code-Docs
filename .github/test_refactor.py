"""Regression checks for feature-specific evidence during Rust refactoring."""
from copy import deepcopy
from importlib.util import find_spec
import unittest

from test_expand import expand


def view():
    return dict(label="demo", crate="lib", compiler="v1", package="demo", features=["std"],
                artifacts={"expanded.rs": dict(sha256="one", derived_impls=[["A for B", "hash"]]),
                           "generated/table.rs": dict(sha256="two")})


class RefactorTests(unittest.TestCase):
    def test_generator_mutations(self):
        for edit in ("delete", "add", "change", "derive", "features", "toolchain"):
            original = view()
            changed = deepcopy(original)
            files = changed["artifacts"]
            if edit == "delete":
                del files["generated/table.rs"]
            if edit == "add":
                files["generated/other.rs"] = dict(sha256="other")
            if edit == "change":
                files["generated/table.rs"]["sha256"] = "other"
            if edit == "derive":
                files["expanded.rs"]["derived_impls"] = []
            if edit == "features":
                changed["features"] = []
            if edit == "toolchain":
                changed["compiler"] = "v2"
            with self.assertRaises(ValueError, msg=edit):
                expand.compare_builds([original], [changed])

    def test_source_change_and_duplicate(self):
        changed = view()
        changed["artifacts"]["expanded.rs"]["sha256"] = "updated"
        checks = expand.compare_builds([view()], [changed])
        self.assertIn("changed", checks[0][2])
        with self.assertRaises(ValueError):
            expand.compare_builds([view(), view()], [view()])

    def test_native_status(self):
        log = ("cargo test --lib\ntest a ... ok\ntest b ... ignored, reason\n"
               "test result: ok. 1 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out\n")
        self.assertNotEqual(expand.suites(log), expand.suites(log.replace("test a", "test c")))
        with self.assertRaises(ValueError):
            expand.suites(log.replace("test b ... ignored, reason", ""))

    @unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional parser")
    def test_implementation_body(self):
        raw = b"#[automatically_derived] impl X for T { fn f() { g(1) } } impl Y for U {}"
        before = expand.artifact(raw, "expanded.rs")
        after = expand.artifact(raw.replace(b"g(1)", b"g(2)"), "expanded.rs")
        self.assertEqual(len(before["derived_impls"]), 1)
        self.assertNotEqual(before["derived_impls"], after["derived_impls"])

    def test_reference_binding(self):
        ref = dict(files={"lib.rs": {"sha256": "old"}}, rust_builds=[view()], native_tests=["case"])
        signature = expand.evidence_digest(ref)
        for key in ["files", "rust_builds", "native_tests", "focus"]:
            changed = deepcopy(ref)
            changed[key] = {} if key == "files" else []
            self.assertNotEqual(expand.evidence_digest(changed), signature)
