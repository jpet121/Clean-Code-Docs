"""Verify disjoint Python bodies and fixed-line Markdown paragraphs together."""
import functools
import ast
import re
from pathlib import Path

import passages
from passages import fingerprint


def freeze(data, spans):
    gaps, edits = [], {}
    cursor = 0
    for start, end, spec in sorted(spans):
        if start < cursor or end <= start:
            raise ValueError("Overlapping or empty edit")
        gaps.append(fingerprint(data[cursor:start]))
        edits[spec] = fingerprint(data[start:end])
        cursor = end
    gaps.append(fingerprint(data[cursor:]))
    return gaps, edits


def headings(target):
    fence = None
    for line in target.read_text(encoding="utf-8").splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + fence + r"[ \t]*", line):
                fence = None
            continue
        if marker := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = marker[1][0] + "{" + str(len(marker[1])) + ",}"
        elif title := re.fullmatch(r"#{1,6} ([\w -]+)", line):
            yield title[1].strip().lower().replace(" ", "-")


def links(root, name, text):
    destinations = []
    def check(match):
        if match[1] is None:
            return match[0]
        href = match[2]
        path, _, anchor = href.partition("#")
        target = (root/name).parent/path if path else root/name
        if Path(path).is_absolute() or not target.resolve().is_relative_to(root) or not target.is_file():
            raise ValueError(f"Missing or unsafe link {href}")
        if anchor and anchor not in headings(target):
            raise ValueError(f"Unknown heading {href}")
        destinations.append(href)
        return match[1]
    plain = re.sub(passages.INLINE + r"|(?<!!)\[([^\[\]\n`]+)\]\(([\w./-]+(?:#[\w-]+)?|#[\w-]+)\)", check, text)
    return dict(links=destinations, literals=passages.literals(plain))


def paragraph(root, files, name, data, spec):
    if not name.endswith(".md"):
        raise ValueError("Batch passages require Markdown")
    lines = data.splitlines(keepends=True)
    first, last = passages.boundaries(spec, lines, None)
    start = sum(map(len, lines[:first]))
    end = sum(map(len, lines[:last]))
    if re.search(rb"(?m)^ {0,3}(?:```|~~~)", data[:start]):
        raise ValueError("Review fenced documents manually")
    text = data[start:end].decode()
    units = passages.prose(text)
    if not units:
        raise ValueError("Empty passage")
    row = dict(spec=spec, frozen=links(root, name, text), text=text, lines=last-first,
               words=sum(units), longest=max(units), over=sum(n > 20 for n in units))
    return (start, end, spec), row


def calls(name, tree, node, specs):
    imports = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.level == 1 and stmt.module:
            module = Path(name).parent / (stmt.module.replace(".", "/") + ".py")
            for alias in stmt.names:
                target = f"{module}:{alias.name}"
                if target in specs:
                    imports[alias.asname or alias.name] = target
    return sorted(imports[n.func.id] for n in ast.walk(node)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in imports)


def measurements(calls, first, last):
    rows = [r for r in calls if first <= r[1]+r[2]-1 <= last]
    return rows, list(map(max, list(zip(*rows))[2:]))


def offsets(data):
    lines = data.split(b"\n")

    def offset(line, column):
        preceding = lines[:line-1]
        return sum(map(len, preceding)) + len(preceding) + column

    return offset


def body(name, data, spec, specs, files, locate, parse):
    if not name.endswith(".py") or files[name]["kind"] != "code":
        raise ValueError("Choose a measured module")
    nodes, index = locate(data, spec.rsplit(":", 1)[1], parse)
    node = nodes[index]
    first = node.body[int(ast.get_docstring(node, clean=False) is not None):]
    if not first:
        raise ValueError("Expected executable body")
    offset = offsets(data)
    span = offset(first[0].lineno, first[0].col_offset), offset(node.end_lineno, node.end_col_offset), spec
    rows, peak = measurements(files[name]["calls"], node.lineno, node.end_lineno)
    frozen = dict(calls=calls(name, parse(data), node, specs), doc=ast.get_docstring(node, clean=False))
    return span, dict(spec=spec, frozen=frozen, rows=rows, peak=peak)


def capture(root, snap, old, specs, docs, locate):
    parse = functools.lru_cache(maxsize=None)(ast.parse)
    previous = None
    files = snap["files"]
    spans, sources, frozen, edits = {}, {}, {}, {}
    snap.update(targets=[], passages=[])
    for spec in specs + docs:
        name = spec.rsplit(":", 1)[0]
        if name not in files:
            raise ValueError("Choose a measured file")
        if name not in sources:
            sources[name] = (root/name).read_bytes()
            if fingerprint(sources[name]) != files[name]["sha256"]:
                raise ValueError("File changed during scan")
        data = sources[name]
        if spec in specs:
            if name != previous:
                parse.cache_clear()
                previous = name
            span, row = body(name, data, spec, specs, files, locate, parse)
            snap["targets"].append(row)
        else:
            if files[name]["kind"] != "docs":
                raise ValueError("Choose measured documentation")
            span, row = paragraph(root, files, name, data, spec)
            snap["passages"].append(row)
        frozen[spec] = row["frozen"]
        spans.setdefault(name, []).append(span)
    gaps = {}
    for name, ranges in spans.items():
        gaps[name], hashes = freeze(sources[name], ranges)
        edits.update(hashes)
    snap["batch"] = dict(gaps=gaps, frozen=frozen, edits=edits)
    if old:
        before = old["batch"]
        if before["gaps"] != gaps or before["frozen"] != frozen:
            raise ValueError("Batch boundaries, direct calls, links or literals changed")
        for spec, value in edits.items():
            if value == before["edits"][spec]:
                raise ValueError(f"Missing edit {spec}")
