from importlib.util import find_spec
import os
import unittest
from types import SimpleNamespace

from test_expand import expand


class BuildTests(unittest.TestCase):
    def test_symbols_are_opt_in_and_process_local(self):
        previous = dict(os.environ)
        self.assertEqual(expand.build_environment(SimpleNamespace()), previous)
        env = expand.build_environment(SimpleNamespace(no_debuginfo=True))
        for profile in ("TEST", "DEV"):
            self.assertEqual(env["CARGO_PROFILE_" + profile + "_DEBUG"], "0")
        self.assertEqual(dict(os.environ), previous)


@unittest.skipUnless(find_spec("tree_sitter") and find_spec("tree_sitter_rust"), "optional parser")
class ViewTests(unittest.TestCase):
    original = b'fn selected() {} fn keep() { let s = "a b"; }'

    def test_helper_and_relocated_comment(self):
        changed = b'// moved\nfn selected(){ helper(); } #[inline] fn helper() {} fn keep(){let s="a b";}'
        self.assertEqual(expand.scope_hash(self.original, ["selected"]),
                         expand.scope_hash(changed, ["selected", "helper"]))

    def test_unrelated_tokens(self):
        for old, new in [(b"a b", b"ab"), (b"keep", b"other"), (b"fn keep", b"#[cold] fn keep"),
                         (b"fn keep", b"/// docs\nfn keep")]:
            changed = self.original.replace(old, new)
            self.assertNotEqual(expand.scope_hash(self.original, ["selected"]),
                                expand.scope_hash(changed, ["selected"]))

    def test_missing_or_duplicate_scope(self):
        for data in (b"fn other() {}", self.original + self.original, b"fn selected("):
            with self.assertRaises(ValueError):
                expand.scope_hash(data, ["selected"])

    def test_module_roles_and_ambiguity(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "lib.rs").write_text("#[cfg(test)] mod helper; #[path=\"a.rs\"] mod regular;")
            (root / "helper.rs").write_text("fn f() {}")
            (root / "regular.rs").write_text("fn f() {}")
            rows = expand.scan(root)["files"]
            self.assertEqual(rows["helper.rs"]["kind"], "tests")
            self.assertEqual(rows["regular.rs"]["kind"], "code")
            (root / "main.rs").write_text("mod helper;")
            self.assertEqual(expand.scan(root)["files"]["helper.rs"]["kind"], "code")

    def test_module_scope_is_exact(self):
        src = b'mod a { mod b { fn f() {} } } mod c { fn f() {} }'
        edited = src.replace(b'fn f() {}', b'fn f(){ h() } fn h() {}', 1)
        original = expand.scope_hash(src, ['f'], 'a::b')
        self.assertEqual(original, expand.scope_hash(edited, ['f', 'h'], 'a::b'))
        for change in (b'fn f(){ other() }', b'fn f() {} fn h() {}'):
            self.assertNotEqual(original, expand.scope_hash(
                edited.replace(b'fn f() {}', change), ['f', 'h'], 'a::b'))

    def test_module_scope_fails_closed(self):
        src = b'mod a { mod b { fn f() {} } }'
        for data, path in ((src, None), (src, 'b'), (src, 'a'), (src + src, 'a::b'),
                           (b'mod a;', 'a'), (src, 'a::missing')):
            with self.assertRaises(ValueError):
                expand.scope_hash(data, ['f'], path)

    def test_attached_lines(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lib.rs").write_text("/// one\n/// two\n#[inline]\nfn f() {}\n")
            row = expand.focus_region(root, expand.scan(root), "lib.rs:f")
            self.assertEqual(row["prefix"], 3)

    def test_profile_mapping(self):
        self.assertEqual(expand.module_paths(None, 2), [None, None])
        self.assertEqual(expand.module_paths("a::b", 2), ["a::b", "a::b"])
        self.assertEqual(expand.module_paths("a::b,c::d", 2), ["a::b", "c::d"])
        for path in ("a,b,c", "a,", ",b", "a::", "a, b", "a,::b"):
            with self.assertRaises(ValueError):
                expand.module_paths(path, 2)

    def test_exact_source_at_end(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "lib.rs").write_bytes(b"/// docs\nfn f() {}")
            focus = expand.focus_region(root, expand.scan(root), "lib.rs:f")
            self.assertEqual(expand.focus_source(root, focus), b"fn f() {}")

    def test_checked_profile_order(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            snap = {"focus": {"functions": ["f"]}, "rust_builds": []}
            raw = {}
            for i, module in enumerate(["first", "second"], 1):
                key = f"{i:02d}-test/expanded.rs"
                path = root / key
                path.parent.mkdir()
                old = b"mod " + module.encode() + b" { fn f() {} }"
                path.write_bytes(old)
                raw[key] = old.replace(b"{}", b"{ work(); }")
                item = {"sha256": hashlib.sha256(old).hexdigest()}
                snap["rust_builds"].append({"package": "test", "label": module,
                                           "artifacts": {"expanded.rs": item}})
            self.assertEqual(expand.check_views(snap, snap, raw, root, "first,second"), 2)
            for invalid in ("first", "second,first", "first,first"):
                with self.assertRaises(ValueError):
                    expand.check_views(snap, snap, raw, root, invalid)

    def test_body_replacement(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        try:
            import replace
        finally:
            sys.path.pop(0)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "lib.rs"
            old = b"/// docs\nfn f(mut a: i32) { a += 1; }\nfn g() {}\n"
            path.write_bytes(old)
            snap = expand.scan(root)
            snap["focus"] = expand.focus_region(root, snap, "lib.rs:f")
            for bad in [b"{" + b"\n"*40 + b"}", b"", b"fn f() {}", b"{", b"{} pub fn h() {}", b"{} #[inline(always)] fn h() {}"]:
                with self.assertRaises(ValueError):
                    replace.apply(path, snap, bad)
                self.assertEqual(path.read_bytes(), old)
            replace.apply(path, snap, b"{ h(&mut a); }\nfn h(x: &mut i32) { *x += 1; }")
            self.assertTrue(path.read_bytes().startswith(b"/// docs\nfn f(mut a: i32) { h"))
            self.assertTrue(path.read_bytes().endswith(b"\nfn g() {}\n"))
            with self.assertRaises(ValueError):
                replace.apply(path, snap, b"{}")
