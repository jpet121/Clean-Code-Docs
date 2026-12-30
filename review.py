"""Verify individual decisions and current inputs before accepting a tested comparison."""

import argparse
import hashlib
import json
from pathlib import Path

PENDING = 3


def _source(path, row):
    for name, start, lines, depth, complexity in row.get("calls", []):
        if lines > 40 or depth > 3 or complexity > 8:
            yield [path, start, name, lines, depth, complexity]
    for note in row.get("review", []):
        yield [path, "Rust", note]


def _files(files):
    for path, row in files.items():
        yield from _source(path, row)
        if row["kind"] == "docs" and row["lines"] > 120:
            yield [path, "lines", row["lines"]]
        for unit, count in enumerate(row.get("words", []), 1):
            if count > 20:
                yield [path, "passage", unit, count]


def findings(snapshot):
    yield from _files(snapshot["files"])
    for check in snapshot.get("checks", []):
        for name, reason in check["summary"]["skips"]:
            yield ["skipped test", check["log"], name, reason, "Blocks unless approved. Record impact and approval."]
    for pair in snapshot["duplicates"]:
        yield ["similar", *pair]


def checklist(raw):
    report = json.loads(raw)
    rows = [
        {"phase": phase, "finding": item, "decision": "", "reason": ""}
        for phase in ("before", "after")
        if phase in report
        for item in findings(report[phase])
    ]
    return {"sha256": hashlib.sha256(raw).hexdigest(), "reviews": rows}


def _decision(ref, row, index):
    if row["phase"] != ref["phase"] or row["finding"] != ref["finding"]:
        raise ValueError(f"Finding {index} changed")
    allowed = ("keep", "exception", "fixed") if ref["phase"] == "before" else ("keep", "exception")
    if ref["finding"][0] == "skipped test":
        allowed = ("exception",)
    reason = row["reason"].strip().casefold().strip(" .!?")
    if row["decision"] not in allowed or reason in {"", "ok", "todo", "tbd", "n/a", "none", "approved", "unknown"}:
        raise ValueError(f"Unresolved finding {index}")


def verify(expected, saved):
    rows = saved["reviews"]
    if expected["sha256"] != saved["sha256"] or len(rows) != len(expected["reviews"]):
        raise ValueError("Report or finding count changed")
    for index, (ref, row) in enumerate(zip(expected["reviews"], rows), 1):
        _decision(ref, row, index)


def accept(folder):
    from compare import validate_evidence

    raw = (folder / "comparison.json").read_bytes()
    report = json.loads(raw)
    if report["status"] != "Review pending":
        raise ValueError("Require an unblocked comparison with tests")
    expected = checklist(raw)
    verify(expected, json.loads((folder / "review.json").read_bytes()))
    validate_evidence(report, folder)
    return expected["sha256"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evidence", type=Path)
    cli.add_argument(
        "--check", action="store_true", required=True, help="Validate the completed review"
    )
    args = cli.parse_args()
    try:
        print("Accepted comparison", accept(args.evidence))
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
