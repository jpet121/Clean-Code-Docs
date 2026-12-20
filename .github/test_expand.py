"""Offline guardrails and compiler-output fixtures. No toolchain execution."""
import sys
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import expand
import measure
sys.path.pop(0)


class CaptureTests(unittest.TestCase):
    def test_changed_input(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "Cargo.toml").write_text("original")
            saved = measure.scan(path)
            expand.verify(path, saved)
            (path / "Cargo.toml").write_text("modified")
            with self.assertRaises(ValueError):
                expand.verify(path, saved)

    def test_artifact_boundary(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            out = root / "out"
            out.mkdir()
            (out / "data.rs").write_bytes(b"")
            (out / "skip.bin").write_bytes(b"")
            self.assertEqual(expand.generated(root, out), {"generated/data.rs": b""})
            if sys.platform == "win32":
                target = root / "target-dir"
                target.mkdir()
                subprocess.run(["cmd", "/d", "/c", "mklink", "/J",
                                str(out / "alias"), str(target)], check=True)
            else:
                (out / "alias.rs").symlink_to(out / "data.rs")
            with self.assertRaises(ValueError):
                expand.generated(root, out)
            with self.assertRaises(ValueError):
                expand.generated(out, root)

    def test_wrong_opt_in(self):
        with patch.object(expand, "selected_target", return_value="demo"), patch("subprocess.run") as run:
            with self.assertRaises(ValueError):
                expand.compile_view(Path("."), Path("."), SimpleNamespace(stable_crate="other"))
            run.assert_not_called()

    def test_incompatible_compiler(self):
        def snapshot(version):
            return dict(rust_builds=[dict(label="lib", crate="demo", compiler=version, features=[])])
        with self.assertRaises(ValueError):
            measure.render(snapshot("a"), snapshot("b"), "", [])


@unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional parser")
class ArtifactTests(unittest.TestCase):
    def test_adjacent_and_hidden_items(self):
        data = b"pub type A = i8; pub type B = i8; macro_rules! f { () => { fn g() {} } }"
        row = expand.artifact(data, "generated.rs")
        self.assertEqual(row["items"], {"type_item": 2, "macro_definition": 1})
        self.assertEqual(row["calls"], [])
        self.assertTrue(row["rust_review"])

    def test_unit_predicate(self):
        data = b"fn f() where (): Copy { if true {} }"
        self.assertEqual(expand.artifact(data, "x")["calls"], [["f", 1, 1, 1, 2]])
        with self.assertRaises(ValueError):
            expand.artifact(data + b"fn broken(", "x")

    def test_declaration_subsets(self):
        data = (b"pub type A = i8; pub type B = i8; pub(crate) type C = i8; type D = i8;"
                b"#[test] #[allow(dead_code)] fn t() {} #[cfg_attr(a, test)] fn f() {}"
                b"const X: u8 = 0; macro_rules! m { () => { pub type E = i8; } }")
        row = expand.artifact(data, "generated.rs")
        self.assertEqual(row["declarations"], dict(public_type_aliases=2, test_functions=1,
                                                 constants=1, macro_definitions=1))


class SnapshotTests(unittest.TestCase):
    def test_failed_build_preserves_snapshot(self):
        import json
        with TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            root.mkdir()
            (root / "Cargo.toml").write_text("fixture")
            path = root.parent / "snapshot.json"
            original = json.dumps(measure.scan(root))
            path.write_text(original)
            args = SimpleNamespace(project=root, snapshot=path, save=None)
            with patch.object(expand, "compile_view", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    expand.capture(args)
            self.assertEqual(path.read_text(), original)


class WorkspaceTests(unittest.TestCase):
    def test_member_preflight(self):
        root = Path("/workspace").resolve()
        meta = dict(workspace_members=["a", "b", "c"], packages=[
            dict(name=n, id=n, manifest_path=p + "/Cargo.toml",
                 targets=[dict(kind=["lib"], name=n)]) for n, p in
            [("a", "/workspace/a"), ("b", "/workspace/b"), ("c", "/elsewhere")]])
        args = SimpleNamespace(package=["b", "a"], stable_members=True, stable_crate=None,
                               bin=None, test=None)
        with patch.object(expand, "metadata", return_value=meta):
            self.assertEqual(expand.members(root, args), [("b", root / "b"), ("a", root / "a")])
            self.assertEqual(args.bootstrap, "b,a")
            for invalid in (["a", "a"], ["c"], ["a", "missing"], []):
                args.package = invalid
                with self.assertRaises(ValueError):
                    expand.members(root, args)

    def test_second_failure_does_not_publish(self):
        import json
        with TemporaryDirectory() as folder:
            root = Path(folder) / "root"
            root.mkdir()
            (root / "Cargo.toml").write_text("fixture")
            path = root.parent / "snapshot.json"
            original = json.dumps(measure.scan(root))
            path.write_text(original)
            args = SimpleNamespace(project=root, snapshot=path, save=root.parent / "raw",
                                   bin=None, test=None, features=None, no_default_features=False)
            first = (dict(target=dict(name="a"), features=[]), {})
            with patch.object(expand, "members", return_value=[("a", root), ("b", root)]), \
                    patch.object(expand, "compile_view", side_effect=[first, RuntimeError()]), \
                    patch("subprocess.check_output", return_value="rustc 1"):
                with self.assertRaises(RuntimeError):
                    expand.capture(args)
            self.assertEqual(path.read_text(), original)
            self.assertFalse(args.save.exists())

    @unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional parser")
    def test_exports_and_impls(self):
        data = b"""
        #[proc_macro_derive(Example, attributes(option))]
        pub fn demo() {}
        #[proc_macro_attribute] pub fn check() {}
        #[proc_macro] pub fn make() {}
        macro_rules! hidden { () => { #[proc_macro] pub fn ignored() {} } }
        impl T for User {} impl T for Helper {} impl User {}
        """
        row = expand.artifact(data, "expanded.rs")
        self.assertEqual([e["name"] for e in row["macro_exports"]], ["Example", "check", "make"])
        self.assertEqual(row["trait_impls"], ["T for Helper", "T for User"])

    @unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional parser")
    def test_expanded_harness(self):
        row = expand.artifact(b"""
        #[rustc_test_marker = "suite::a"]
        #[doc(hidden)] pub const a: test::TestDescAndFn = todo!();
        #[rustc_test_marker = "wrong"] const b: usize = 0;
        #[test] fn other() {}
        """, "expanded.rs")
        self.assertEqual(row["harness_tests"], ["suite::a"])
        self.assertEqual(row["declarations"]["test_functions"], 1)
