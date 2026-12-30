"""Rust token, source boundary and generated artifact checks."""

import json
import re
from collections import defaultdict

from measure import attributes, digest, rust_tree
from metrics import rust_source


def name(n):
    field = n.child_by_field_name("name")
    return field.text.decode() if field else ""


def _items(root):
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type.endswith("_item") or node.type == "macro_definition":
            yield node
        if node.type not in ("macro_definition", "macro_invocation", "token_tree"):
            stack.extend(reversed(node.named_children))


def _exports(functions):
    for item, tags in functions:
        for tag in tags:
            if not tag.startswith("#[proc_macro"):
                continue
            match = re.search(r"proc_macro_derive\(\s*(\w+)", tag)
            yield {"name": match[1] if match else name(item), "attribute": tag}


def _implementations(items):
    traits, derived = [], []
    for item, tags in items:
        if item.child_by_field_name("trait"):
            label = " for ".join(item.child_by_field_name(k).text.decode() for k in ("trait", "type"))
            traits.append(label)
            if "#[automatically_derived]" in tags:
                derived.append([label, digest(item.text)])
    return traits, derived


def artifact(data, filename):
    root = rust_tree(data)
    row = rust_source(data, root)
    row["rust_review"] = row.pop("review")
    row.pop("_modules", None)
    groups = defaultdict(list)
    for item in _items(root):
        groups[item.type].append((item, [a.text.decode() for a in attributes(item)]))
    counts = {kind: len(nodes) for kind, nodes in groups.items()}
    functions = groups["function_item"]
    traits, derived = _implementations(groups["impl_item"])
    return dict(
        row,
        items=counts,
        sha256=digest(data),
        macro_exports=list(_exports(functions)),
        trait_impls=sorted(traits),
        derived_impls=sorted(derived),
        harness_tests=sorted(_markers(groups["const_item"])),
        declarations={
            "public_type_aliases": sum(_public(n) for n, _ in groups["type_item"]),
            "test_functions": sum("#[test]" in tags for _, tags in functions),
            "constants": len(groups["const_item"]),
            "macro_definitions": len(groups["macro_definition"]),
        },
    )


def _public(node):
    return any(c.type == "visibility_modifier" and c.text == b"pub" for c in node.children)


def _markers(constants):
    for item, tags in constants:
        if b"TestDescAndFn" not in item.child_by_field_name("type").text:
            continue
        for tag in tags:
            match = re.search(r'rustc_test_marker\s*=\s*"([^"]+)"', tag)
            if match:
                yield match[1]


def unique(parent, kind, ident):
    nodes = [n for n in parent.named_children if n.type == kind and name(n) == ident]
    if len(nodes) != 1:
        raise ValueError("Missing or ambiguous item " + ident)
    return nodes[0]


def scope_hash(data, functions, module=None):
    root = parent = rust_tree(data)
    for ident in module.split("::") if module else ():
        parent = unique(parent, "mod_item", ident).child_by_field_name("body")
        if not parent:
            raise ValueError("Expected inline module")
    removed = set()
    for ident in functions:
        fn = unique(parent, "function_item", ident)
        removed.add(fn.id)
        removed.update(a.id for a in attributes(fn) if a.text == b"#[inline]")
    return digest(json.dumps(_tokens(root, removed)).encode())


def _tokens(root, removed):
    stack, tokens = [root], []
    while stack:
        node = stack.pop()
        if node.id in removed:
            continue
        if node.type.endswith("comment"):
            if node.text.startswith((b"///", b"//!", b"/**", b"/*!")):
                tokens.append(node.text.decode())
        elif node.child_count and not node.type.endswith("literal"):
            stack.extend(reversed(node.children))
        else:
            tokens.append(node.text.decode())
    return tokens


def _helper_end(tree, fn, data, tail, names):
    end = fn.end_byte
    node = fn.next_named_sibling
    while digest(data[end:]) != tail:
        if node and node.text == b"#[inline]":
            node = node.next_named_sibling
        if (
            not node
            or node.type != "function_item"
            or any(c.type == "visibility_modifier" for c in node.children)
        ):
            raise ValueError("Only adjacent private helpers allowed")
        names.append(name(node))
        unique(tree, "function_item", name(node))
        end = node.end_byte
        node = node.next_named_sibling
    return end


def region(data, spec, prior=None):
    path, ident = spec.rsplit(":", 1)
    tree = rust_tree(data)
    fn = unique(tree, "function_item", ident)
    body = fn.child_by_field_name("body")
    names = [ident]
    guard = digest(data[: body.start_byte])
    end = fn.end_byte
    if prior:
        if prior["head"] != guard:
            raise ValueError("Changed declaration")
        end = _helper_end(tree, fn, data, prior["tail"], names)
    first = min([fn.start_point.row] + [a.start_point.row for a in attributes(fn)])
    rows = [r for r in rust_source(data, tree)["calls"] if first < r[1] <= data[:end].count(b"\n") + 1]
    return {
        "spec": spec,
        "path": path,
        "functions": names,
        "prefix": fn.start_point.row - first,
        "head": guard,
        "tail": digest(data[end:]),
        "start": fn.start_byte,
        "body": body.start_byte,
        "end": end,
        "rows": rows,
        "peak": [max(r[i] for r in rows) for i in (2, 3, 4)],
    }


def focus_region(root, snap, spec, old=None):
    filename = spec.rsplit(":", 1)[0]
    if filename not in snap["files"] or not filename.endswith(".rs"):
        raise ValueError(spec)
    if old:

        def stable(s):
            return {k: v["sha256"] for k, v in s["files"].items() if k != filename}

        if stable(old) != stable(snap) or old["focus"]["spec"] != spec:
            raise ValueError("Unexpected changes")
    return region((root / filename).read_bytes(), spec, old and old["focus"])


def focus_source(root, focus):
    return (root / focus["path"]).read_bytes()[focus["start"] : focus["end"]]


def module_paths(value, count):
    if value is None:
        return [None] * count
    paths = value.split(",")
    if len(paths) not in (1, count) or any(not re.fullmatch(r"\w+(?:::\w+)*", p) for p in paths):
        raise ValueError("Invalid module paths")
    return paths * count if len(paths) == 1 else paths


def check_views(old, new, files, folder, modules):
    paths = module_paths(modules, len(old["rust_builds"]))
    checked = 0
    for i, (build, module) in enumerate(zip(old["rust_builds"], paths), 1):
        key = f"{i:02d}-{build['package']}/expanded.rs" if build.get("package") else "expanded.rs"
        before = (folder / key).read_bytes()
        if digest(before) != build["artifacts"]["expanded.rs"]["sha256"]:
            raise ValueError("Changed reference artifact")
        after = files[key]
        if before != after:
            if scope_hash(before, old["focus"]["functions"], module) != scope_hash(
                after, new["focus"]["functions"], module
            ):
                raise ValueError("Unrelated compiler tokens changed")
            checked += 1
    return checked
