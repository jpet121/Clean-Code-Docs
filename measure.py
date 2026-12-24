"""Snapshot and HTML commands for workflows with separate capture steps."""

import ast
import hashlib
import json
import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher as BinaryMatcher
from html import escape
from pathlib import Path

import compare
import dashboard
import metrics

python_rows = metrics.python_calls
rust_parser = metrics.grammar


def digest(data):
    return hashlib.sha256(data).hexdigest()


def controls(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        return 0, 0
    wrapper = ast.parse("def body(): pass")
    wrapper.body[0].body = [node]
    row = next(python_rows(wrapper))
    return row[3], row[4] - 1


def rust_tree(data):
    data.decode()
    parser = rust_parser()
    root = parser.parse(data).root_node
    if root.has_error:
        fixed = re.sub(rb"\btry(?=\s*!)", b"old", data)
        fixed = re.sub(rb"(?<=where )\(\)(?=\s*:)", b"TT", fixed)
        root = parser.parse(fixed).root_node
    if root.has_error:
        raise ValueError("Invalid or unsupported Rust syntax")
    return root


attributes = metrics.attributes


def rust_metrics(data):
    try:
        root = rust_tree(data)
        row = metrics.rust_source(data, root)
    except (ImportError, ValueError, OSError) as error:
        return {"rust_review": [str(error)]}
    row["rust_review"] = row.pop("review")
    row["rust_profile"] = "source-v1"
    return row


def scan(root, *, hashes_only=False):
    if hashes_only:
        compare.checked(root)
        return {k: digest(v) for k, v in compare.inventory(root)[0].items()}
    return compare.scan(root, rust=rust_metrics)


def scan_pair(original, edited):
    memo = {}
    return tuple(compare.scan(p, memo, rust=rust_metrics) for p in (original, edited))


def byte_masks(data):
    positions = defaultdict(int)
    for i, value in enumerate(data):
        positions[value] |= 1 << i
    return positions


def common_bytes(a, b, masks=None):
    table = byte_masks(b) if masks is None else masks
    bits = 0
    for symbol in a:
        union = bits | table.get(symbol, 0)
        bits = union & ~(union - (bits * 2 + 1))
    return bits.bit_count()


def binary_run(a, b, *bounds):
    return BinaryMatcher(None, a, b, autojunk=False).find_longest_match(*bounds)


def _binary_hits(binary):
    keys = sorted(binary)
    for pos, i in enumerate(keys):
        a, masks = binary[i], None
        for j in keys[pos + 1 :]:
            b = binary[j]
            total = len(a) + len(b)
            matches = min(len(a), len(b))
            if metrics.can_exceed(matches, total) and _needs_bound(a, b):
                masks = masks or byte_masks(a)
                matches = common_bytes(b, a, masks)
            if not metrics.can_exceed(matches, total):
                continue
            score = metrics.similarity(a, b)
            if score > metrics.DUPLICATE_THRESHOLD:
                yield [i, j, score, a == b]


def _needs_bound(a, b):
    return 256 <= len(a) + len(b) <= 32768 and a[:16] != b[:16] and a[-16:] != b[-16:]


def duplicates(files):
    numbers = list(files)
    binary, text = {}, {}
    for i, data in enumerate(files.values()):
        try:
            data.decode()
            text[i] = data
        except UnicodeError:
            binary[i] = data
    hits = [*metrics.pairs(text), *_binary_hits(binary)]
    for i, j, score, exact in sorted(hits):
        yield [numbers[i], numbers[j], score, exact]


report_duplicates = duplicates


def review_roles(*snapshots):
    return sorted(
        {
            name
            for snap in snapshots
            for name, row in snap["files"].items()
            if row["kind"] == "tests" and "tests" not in Path(name).parts and "test_module" not in row
        }
    )


def report_inventory(snap):
    result = snap.copy()
    for name in ("cases", "deselected"):
        if len(snap.get(name, [])) > 250:
            result[name] = {
                "count": len(snap[name]),
                "ordered_sha256": digest(json.dumps(snap[name]).encode()),
            }
    return result


def charts(title, snap):
    for name, row in snap["files"].items():
        if name.endswith(".rs") and "calls" not in row:
            raise ValueError("Review Rust syntax in " + name)
    print(*dashboard.detail(title, dict(snap, checks=[]), Path.cwd()))


def _focus_html(*snaps):
    for snap in snaps:
        for build in snap.get("rust_builds", []):
            yield f"<h3>{escape(build['label'])}</h3><pre>{escape(str(build['features']))}</pre>"
            for path, row in build["artifacts"].items():
                yield f"<p>{escape(path)} {len(row.get('calls', []))} callables</p>"
                yield "<pre>" + escape(json.dumps(row.get("declarations", {}), indent=2)) + "</pre>"
        for entry in snap.get("passages", []):
            yield f"<p>{escape(entry['spec'])} {entry['words']} total words</p><pre>{escape(entry['text'])}</pre>"
        for entry in snap.get("targets", []):
            yield "<p>" + escape(entry["spec"]) + "</p>"


def focus_tables(*snaps):
    print(*_focus_html(*snaps), sep="\n")


def evidence(note, summary, logs):
    yield "<pre>" + escape(note) + "</pre>"
    yield "<pre> " + escape(summary) + " </pre>"
    for log in logs:
        yield (
            "<summary> "
            + escape(log.name)
            + " </summary><pre> "
            + escape(log.read_text(encoding="utf8", errors="replace"))
            + " </pre>"
        )


def verify_report(path, text, comparison, note, logs):
    raw = path.read_bytes()
    if raw != text.encode() or any(part not in text for part in evidence(note, comparison, logs)):
        raise ValueError("Evidence mismatch")
    return digest(raw)


def _check_snapshots(before, after):
    def config(s):
        return [
            [r[k] for k in ("label", "compiler", "crate", "features")] for r in s.get("rust_builds", [])
        ]

    if config(before) != config(after):
        raise ValueError("Different Rust builds")
    for f in before["files"].keys() & after["files"].keys():
        if before["files"][f]["kind"] != after["files"][f]["kind"]:
            raise ValueError("Changed category: " + f)
    for snap in (before, after):
        if any(k.endswith(".rs") and "calls" not in v for k, v in snap["files"].items()):
            raise ValueError("Supply missing Rust metrics before reporting")


def _report(before, after, notes, logs):
    _check_snapshots(before, after)
    data = {
        "note": "",
        "protected": [],
        "blocked": True,
        "test_change": False,
        "status": "Measurements only · no acceptance",
    }
    if "cases" in after or "native_tests" in after:
        data["status"] = "Focused checks only · no acceptance"
    for label, snap in zip(("before", "after"), (before, after)):
        data[label] = dict(report_inventory(snap), checks=[])
    extra = "\n".join((*_focus_html(before, after), *evidence(notes, after.get("summary", ""), logs)))
    return dashboard.page(data, Path.cwd()).replace("</html>", extra + "</html>")


def render(before, after, notes, logs):
    print(_report(before, after, notes, logs))


def save_report(path, old, new, note, logs):
    text = _report(old, new, note, logs) + "\n"
    with path.open("xb") as f:
        f.write(text.encode())
    return verify_report(path, text, new["summary"], note, logs)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    args = list(map(Path, sys.argv[1:]))
    if len(args) == 1:
        print(json.dumps(scan(args[0]), indent=2))
    elif len(args) == 3 and sys.argv[1] == "--pair":
        if any(Path.cwd().is_relative_to(p.resolve()) for p in args[1:]) or any(
            Path(n).exists() for n in ("before.json", "after.json")
        ):
            sys.exit("Use a fresh external folder")
        for name, snap in zip(("before.json", "after.json"), scan_pair(*args[1:])):
            with open(name, "x") as f:
                json.dump(snap, f, indent=2)
    elif len(args) >= 5:
        render(
            *(json.loads(p.read_bytes()) for p in args[:2]),
            args[2].read_text(encoding="utf8"),
            args[3:],
        )
    else:
        sys.exit("Use PROJECT, --pair OLD NEW or OLD.json NEW.json NOTES LOG LOG")
