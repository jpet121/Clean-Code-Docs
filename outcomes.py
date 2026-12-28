"""Read verbose test logs. Leave opaque commands to exact output comparison."""
import re
from collections import Counter

LINE = re.compile(
    r"^(?P<id>.+?) (?:\.\.\. (?P<unit>ok|FAIL|FAILED|ERROR|skipped|ignored|expected failure|unexpected success)"
    r"|(?P<pytest>PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS))(?P<detail>.*)$"
)
STATES = {"ok": "passed", "ignored": "skipped", "expected failure": "xfail",
          "unexpected success": "xpass", "fail": "failed"}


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


def parse(raw):
    cases, other = [], []
    for line in raw.decode(errors="replace").splitlines():
        row = case(line)
        if row:
            cases.append(row)
        else:
            other.append(line)
    cases.sort()
    counts = Counter(row[1] for row in cases)
    skipped = [[name, reason] for name, state, reason in cases if state == "skipped"]
    missing = sum(not reason for _, reason in skipped)
    return {"explained": len(skipped) - missing, "cases": cases, "counts": dict(counts),
            "skips": skipped, "total": len(cases), "unexplained": missing,
            "issues": problems("\n".join(other), counts, missing)}


def declared_sizes(text):
    # Count selected pytest items when a marker excluded some of the collection.
    sizes = re.findall(r"^Ran (\d+) tests? in |^running (\d+) tests?\b", text, re.M)
    selected = re.findall(r"^collected (\d+) items?(.*)$", text, re.M)
    sizes = [int(a or b) for a, b in sizes]
    for number, tail in selected:
        selection = re.search(r"(\d+) selected\b", tail)
        sizes.append(int(selection[1] if selection else number))
    return sizes


def totals(text, counts):
    sizes = declared_sizes(text)
    if sizes and sum(sizes) != sum(counts.values()):
        yield "Test total disagrees with verbose results"
    skips = re.findall(r"\bskipped=(\d+)|\b(\d+) (?:skipped|ignored)\b", text)
    if skips and sum(int(a or b) for a, b in skips) != counts["skipped"]:
        yield "Skipped count disagrees with named skips"
    passed = re.findall(r"^(?:=+ |test result: \w+\. )?(\d+) passed(?:,|;| in )", text, re.M)
    if passed and sum(map(int, passed)) != counts["passed"]:
        yield "Pass count disagrees with verbose results"


def problems(text, counts, missing):
    issues = list(totals(text, counts))
    if missing:
        issues.append("Missing skip reason")
    if counts.keys() & {"failed", "error", "xpass"}:
        issues.append("Failed test or unexpected pass")
    if not counts["passed"] and (counts or re.search(
            r"\bno tests ran\b|^(?:running|Ran|collected) \d+ |\bskipped=|\d+ (?:skipped|ignored)\b", text, re.M)):
        issues.append("No passing tests")
    return issues
