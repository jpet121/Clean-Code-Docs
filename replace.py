"""Apply a Rust body and optional private helpers to an explicitly named, reviewed file."""
import argparse
from pathlib import Path
import os
import stat
import re
import sys
import tempfile

from measure import rust_rows
from expand import COMMENTS, DOC_PREFIXES, fingerprint, reviewed_rows, rust_tree


def replacement(original, focus, body):
    start, end = focus["start"], len(original) - focus["tail"]
    tree, _ = rust_tree(original[start:end])
    if tree.has_error or len(tree.named_children) != 1 or tree.named_children[0].type != "function_item":
        raise ValueError("Expected a single function in the baseline")
    item = tree.named_children[0]
    offset = start + item.child_by_field_name("body").start_byte
    if not body.startswith(b"{"):
        raise ValueError("Start with the opening brace, then the body and optional helpers")
    if b"\r\n" in original and b"\n" not in original.replace(b"\r\n", b""):
        body = body.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    changed = original[:offset] + body.rstrip() + original[end:]
    parsed, _ = rust_tree(changed)
    if parsed.has_error:
        raise ValueError("Invalid Rust syntax. Source unchanged.")
    region, _ = rust_tree(changed[start:len(changed)-focus["tail"]])
    for node in region.named_children[1:]:
        if node.type in COMMENTS and not node.text.startswith(DOC_PREFIXES):
            continue
        if node.type == "attribute_item" and node.text == b"#[inline]":
            continue
        if node.type != "function_item" or any(c.type == "visibility_modifier" for c in node.named_children):
            raise ValueError("Use private functions with optional #[inline] and ordinary comments")
    if region.has_error or region.named_children[-1].type == "attribute_item":
        raise ValueError("Incomplete replacement")
    first = original.count(b"\n", 0, start) + 1
    last = changed.count(b"\n", 0, len(changed) - focus["tail"]) + 1
    rows, _ = rust_rows(parsed)
    for name, line, length, depth, complexity in rows:
        if line <= last and line + length > first and (length > 40 or depth > 3 or complexity > 8):
            raise ValueError(f"{name} exceeds 40/3/8 at {length}/{depth}/{complexity}. "
                             "Source unchanged. For reviewed exceptions edit manually.")
    return changed


def splice(source, draft):
    """Copy whole lines verbatim from the hash-checked function, without recursive expansion."""
    lines = source.split(b"\n")
    result = []
    for line in draft.split(b"\n"):
        if not line.lstrip().startswith(b"@copy"):
            result.append(line)
            continue
        match = re.fullmatch(rb"@copy ([0-9]+)-([0-9]+)\r?", line)
        if not match:
            raise ValueError("Use @copy FIRST-LAST at column one")
        first, last = map(int, match.groups())
        if not 1 <= first <= last <= len(lines):
            raise ValueError("Copy range outside focused function")
        result.extend(lines[first - 1:last])
    return b"\n".join(result)


def apply(path, before, body, copy_lines=False):
    focus = before["focus"]
    name = focus["spec"].rsplit(":", 1)[0]
    mode = path.lstat()
    if not stat.S_ISREG(mode.st_mode) or mode.st_nlink != 1 or path.parts[-len(Path(name).parts):] != Path(name).parts:
        raise ValueError("Choose the original regular file explicitly")
    original = path.read_bytes()
    if fingerprint(original) != before["files"][name]["sha256"]:
        raise ValueError("Source changed since baseline")
    if copy_lines:
        body = splice(original[focus["start"]:len(original)-focus["tail"]], body)
    data = replacement(original, focus, body)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        out = Path(tmp) / "source"
        out.write_bytes(data)
        os.chmod(out, stat.S_IMODE(mode.st_mode))
        if path.lstat().st_ino != mode.st_ino or path.read_bytes() != original:
            raise ValueError("Concurrent edit")
        out.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--copy-lines", action="store_true", help="Expand @copy FIRST-LAST lines from the focused function")
    args = parser.parse_args()
    apply(args.source, reviewed_rows(args.baseline), sys.stdin.buffer.read(), args.copy_lines)
