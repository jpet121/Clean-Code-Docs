"""Read verbose test logs. Keep explicit output probes separate from test evidence."""
import re
from collections import Counter

LINE = re.compile(
    r"^(?P<id>.+?) (?:\.\.\. (?P<unit>ok|FAILED|FAIL|ERROR|skipped|ignored|expected failure|unexpected success)"
    r"|(?P<pytest>PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS))(?=[\s,(]|$)(?P<detail>.*)$"
)
STATES = {"ok": "passed", "ignored": "skipped", "expected failure": "xfail",
          "unexpected success": "xpass", "fail": "failed"}


# Verbose unittest puts a method's description on the line after its identifier.
UNIT_ID = re.compile(r"\S+ \([^()]+\)")
END = re.compile(r"OK(?: \(.*\))?|test result: ok\. .*|=+ .*\bin [\d.]+s.*=+")


def skip_reason(detail):
    text = re.sub(r"\s*\[\s*\d+%\]\s*$", "", detail).strip(" ,\t()'\"")
    if text.endswith("...") or text.lower() in {"unknown", "none", "no reason", "unconditional skip", "n/a", "tbd"}:
        return ""
    return text


def case(line):
    if " ... " not in line and "::" not in line:
        return
    match = LINE.match(line.strip())
    if not match or (match["pytest"] and "::" not in match["id"]):
        return
    label = (match["unit"] or match["pytest"]).lower()
    state = STATES.get(label, label)
    return [match["id"], state, skip_reason(match["detail"]) if state == "skipped" else ""]


def _read_cases(raw):
    cases, other, issues = [], [], []
    group = Counter()
    previous = ""
    for line in raw.decode(errors="replace").splitlines():
        row = case(line)
        if row:
            if UNIT_ID.fullmatch(previous):
                row[0] = previous
            cases.append(row)
            group[row[1]] += 1
        else:
            other.append(line)
        if END.fullmatch(line):
            issues.extend(totals("\n".join(other), group))
            group.clear()
            other.clear()
        previous = line
    tail = "\n".join(other)
    if group or declared_sizes(tail) or failed_summary(tail):
        issues.extend(totals(tail, group))
    return sorted(cases), issues


def parse(raw, *, probe=False):
    cases, issues = ([], []) if probe else _read_cases(raw)
    counts = Counter(row[1] for row in cases)
    skipped = [[name, reason] for name, state, reason in cases if state == "skipped"]
    missing = sum(not reason for _, reason in skipped)
    if probe:
        issues = [] if raw.strip() else ["Empty output probe"]
    else:
        issues.extend(problems(counts, missing))
    return {"explained": len(skipped) - missing, "cases": cases, "counts": dict(counts),
            "skips": skipped, "total": len(cases), "unexplained": missing,
            "issues": issues}


def declared_sizes(text):
    # Count selected pytest items when a marker excluded some of the collection.
    sizes = re.findall(r"^Ran (\d+) tests? in |^running (\d+) tests?\b", text, re.M)
    selected = re.findall(r"^(?:collecting \.\.\. )?collected (\d+) items?(.*)$", text, re.M)
    sizes = [int(a or b) for a, b in sizes]
    for number, tail in selected:
        selection = re.search(r"(\d+) selected\b", tail)
        sizes.append(int(selection[1] if selection else number))
    return sizes


def totals(text, counts):
    sizes = declared_sizes(text)
    if not sizes:
        yield "Missing test count. Use verbose unittest, pytest -vv or Cargo."
    elif sum(sizes) != sum(counts.values()) or len(sizes) != 1:
        yield "Test total disagrees with verbose results"
    summary = text.splitlines()[-1] if text else ""
    if not completed(text, summary):
        yield "Missing or unsuccessful test summary"
    if failed_summary(text):
        yield "Failure in test summary"
    yield from summary_counts(summary, counts)


def failed_summary(text):
    return re.search(r"^FAILED\b|^test result: FAILED|^=+ .*?\b[1-9]\d* (?:failed|errors?|xpassed)\b", text, re.M)


def completed(text, last):
    if re.search(r"^Ran \d+ tests? in ", text, re.M):
        return re.fullmatch(r"OK(?: \(.*\))?", last)
    if re.search(r"^(?:collecting \.\.\. )?collected \d+ items?", text, re.M):
        return re.fullmatch(r"=+ .*?\b\d+ passed\b.* in [\d.]+s.*=+", last)
    return re.match(r"test result: ok\. \d+ passed; 0 failed;", last)


def _reported(pattern, summary):
    return sum(int(a or b) for a, b in re.findall(pattern, summary))


def summary_counts(summary, counts):
    skips = _reported(r"\bskipped=(\d+)|\b(\d+) (?:skipped|ignored)\b", summary)
    if skips != counts["skipped"]:
        yield "Skipped count disagrees with named skips"
    expected = _reported(r"expected failures=(\d+)|\b(\d+) xfailed\b", summary)
    if expected != counts["xfail"]:
        yield "Expected failure count disagrees with verbose results"
    passed = re.search(r"\b(\d+) passed\b", summary)
    if passed and int(passed[1]) != counts["passed"]:
        yield "Pass count disagrees with verbose results"


def problems(counts, missing):
    issues = []
    if missing:
        issues.append("Missing skip reason")
    if counts.keys() & {"failed", "error", "xpass"}:
        issues.append("Failed test or unexpected pass")
    if not counts["passed"]:
        issues.append("No passing tests")
    return issues
