"""Byte boundaries for multiple edits to one document or module."""

import ast
from collections import Counter, defaultdict

from measure import digest
from passages import links, passage

__all__ = ["capture", "freeze", "links", "offsets"]


def freeze(data, spans):
    cursor = 0
    gaps = []
    for start, end, key in sorted(spans):
        if not cursor <= start < end <= len(data):
            raise ValueError("Overlapping or invalid spans")
        gaps.append([key, digest(data[cursor:start])])
        cursor = end
    return gaps + [digest(data[cursor:])]


def offsets(data, node):
    lines = data.splitlines(True)

    def at(n, col):
        return sum(map(len, lines[: n - 1])) + col

    return at(node.lineno, node.col_offset), at(node.end_lineno, node.end_col_offset)


def _imported_names(tree):
    imports = (n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom))
    return {a.asname or a.name for n in imports for a in n.names}


def _import_calls(tree, fn):
    names = _imported_names(tree)
    calls = Counter(
        c.func.id
        for c in ast.walk(fn)
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in names
    )
    return dict(calls)


def _function(src, part, locate):
    tree = ast.parse(src)
    fn = locate(tree, part)
    body = fn.body[int(ast.get_docstring(fn) is not None) :]
    if not body:
        raise ValueError("No editable body")
    start = offsets(src, body[0])[0]
    end = offsets(src, fn)[1]
    return start, end, _import_calls(tree, fn)


def _selection(root, files, spec, is_code, locate):
    name, part = spec.rsplit(":", 1)
    if name not in files:
        raise ValueError(spec)
    src = (root / name).read_bytes()
    if is_code:
        if files[name]["kind"] != "code":
            raise ValueError(spec)
        start, end, calls = _function(src, part, locate)
        entry = {"spec": spec, "imports": calls}
    else:
        entry = passage(root, files, spec)
        frozen = entry.pop("frozen")
        entry["tokens"] = {k: frozen[k] for k in ("links", "literals")}
        lines = src.splitlines(True)
        a, b = map(int, part.split("-"))
        start, end = len(b"".join(lines[: a - 1])), len(b"".join(lines[:b]))
    entry["hash"] = digest(src[start:end])
    return name, start, end, entry


def _validate(prior, entry):
    if prior["hash"] == entry["hash"] or any(
        entry.get(k) != prior.get(k) for k in ("imports", "tokens")
    ):
        raise ValueError("Unchanged selection or changed references: " + entry["spec"])


def _gaps(root, regions):
    return {name: freeze((root / name).read_bytes(), spans) for name, spans in regions.items()}


def capture(root, snap, old, targets, docs, locate):
    regions = defaultdict(list)
    snap.update(targets=[], passages=[])
    if old:
        previous = {r["spec"]: r for r in old["targets"] + old["passages"]}
    for key, specs in (("targets", targets), ("passages", docs)):
        for spec in specs:
            name, start, end, entry = _selection(root, snap["files"], spec, key == "targets", locate)
            snap[key].append(entry)
            regions[name].append((start, end, spec))
            if old:
                _validate(previous[spec], entry)
    snap["gaps"] = _gaps(root, regions)
    if old and old["gaps"] != snap["gaps"]:
        raise ValueError("Unselected content changed")
