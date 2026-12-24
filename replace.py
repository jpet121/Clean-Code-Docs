"""Apply one bounded Rust body replacement from standard input."""

import argparse
import json
import re
import sys
from pathlib import Path

from measure import digest
from rust_scope import region


def splice(source, draft):
    lines = source.splitlines(True)
    result = []
    for row in draft.splitlines(True):
        if not row.lstrip().startswith(b"@copy"):
            result.append(row)
            continue
        match = re.fullmatch(rb"@copy (\d+)-(\d+)", row.rstrip(b"\r\n"))
        if not match:
            raise ValueError("Invalid copy directive")
        a, b = map(int, match.groups())
        if not 1 <= a <= b <= len(lines):
            raise ValueError("Copy outside focus")
        part = b"".join(lines[a - 1 : b])
        result.append(part if part.endswith(b"\n") else part + row[len(row.rstrip(b"\r\n")) :])
    return b"".join(result)


def apply(path, snap, draft):
    focus = snap["focus"]
    src = path.read_bytes()
    if (
        tuple(path.parts[-len(Path(focus["path"]).parts) :]) != Path(focus["path"]).parts
        or path.is_symlink()
        or digest(src) != snap["files"][focus["path"]]["sha256"]
        or not draft.startswith(b"{")
    ):
        raise ValueError("Source or body mismatch")
    new = src[: focus["body"]] + draft.rstrip() + src[focus["end"] :]
    result = region(new, focus["spec"], focus)
    if any(v > cap for v, cap in zip(result["peak"], (40, 3, 8))):
        raise ValueError("Replacement exceeds limits")
    path.write_bytes(new)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("snapshot", type=Path)
    cli.add_argument("source", type=Path)
    cli.add_argument("--copy-lines", action="store_true")
    args = cli.parse_args()
    snap = json.loads(args.snapshot.read_bytes())
    data = sys.stdin.buffer.read()
    if args.copy_lines:
        focus = snap["focus"]
        data = splice(args.source.read_bytes()[focus["start"] : focus["end"]], data)
    apply(args.source, snap, data)
