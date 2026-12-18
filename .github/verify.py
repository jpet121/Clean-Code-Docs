"""Offline checks for the standalone skill and its published examples."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
# Pin historical inputs separately from the evolving skill.
ARCHIVE = "09f453b9638f44782d09907976edf545bc5eda52b8738c4c48e75ec94d131787"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def check_skill():
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    header = re.match(r"---\nname: clean-code-docs\ndescription: ([^\n]+)\n---\n", text)
    require(header, "SKILL.md needs its name and single-line description in front matter")
    description = header[1].strip()
    require(0 < len(description) <= 1024 and description[0].isalpha()
            and not re.search(r": | #|[<>]", description), "Invalid skill description")
    require(text[header.end():].strip(), "Empty skill body")


def check_link(path, target):
    url = urlsplit(target)
    if url.scheme:
        require(url.scheme in ("http", "https") and url.hostname, f"Invalid URL: {target}")
    elif url.path:
        dest = (path.parent / unquote(url.path)).resolve()
        require(ROOT in dest.parents and dest.is_file(), f"{path.name}: broken link {target}")


def check_document(path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    require(len(lines) <= 120, f"{path.name} exceeds 120 lines")
    # Keep link labels in prose. Check inline image and link destinations separately.
    for target in re.findall(r"\]\(([^)]*)\)", text):
        require(target, f"{path.name}: empty link")
        check_link(path, target)
    prose = re.sub(r"\]\([^)]*\)", "]", text)
    prose = re.sub(r"^---\n.*?\n---\n", "", prose, count=1, flags=re.S)
    # Join wrapped paragraphs, but count table cells, headings and list items separately.
    for unit in re.split(r"\n\s*\n|\||\n(?=[#*-] )|(?<=[.!?])\s+", prose):
        words = re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", unit)
        require(len(words) <= 20, f"{path.name}: {len(words)} words in {unit.strip()!r}")


def check_table(name, trial, report):
    before, after = (trial[phase]["categories"] for phase in ("before", "after"))
    a, b = (sum(row["bytes"] for row in side.values()) for side in (before, after))
    total = f"| {name} | {a:,} | {b:,} | {(1-b/a)*100:.1f}% |"
    require(total in report, f"Expected trial total: {total}")
    for category, old in before.items():
        new = after[category]
        values = [name, category, old["bytes"], new["bytes"], old["lines"], new["lines"]]
        values.extend(f"{old[k]}/{new[k]}" for k in ("files", "functions"))
        row = "| " + " | ".join(map(str, values)) + " |"
        require(row in report, f"Expected source breakdown: {row}")


def check_evidence():
    charts = {
        "code-cleanup.svg": "097bf7993fd88972b913b7102c288b3afa5202346a377879c4cddd1e167b46ab",
        "docs-cleanup.svg": "ca47925a64c6c97975fdf8d2dd463f3dcbdbb684553c95d03d65287093cf252f",
        "source-size.svg": "a5ac8e28e90ae0c41e46493bb3500937f8266948624f53ef1690e5c1eee14884",
    }
    for name, digest in charts.items():
        data = (ROOT / "assets" / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, f"Historical chart changed: {name}")
    archive = ROOT / "validation/trials.zip"
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == ARCHIVE, "Trial archive changed")
    with ZipFile(archive) as bundle:
        raw = bundle.read("evidence/results.json")
    require(raw == (ROOT / "assets/results.json").read_bytes(), "Archived results differ")
    report = (ROOT / "VALIDATION.md").read_text(encoding="utf-8")
    for name, trial in json.loads(raw)["trials"].items():
        check_table(name.title(), trial, report)


if __name__ == "__main__":
    check_skill()
    require((ROOT / "README.md").is_file(), "Missing README.md")
    for doc in sorted(ROOT.rglob("*.md")):
        check_document(doc)
    check_evidence()
    print("Skill metadata, Markdown links, document limits and historical evidence passed.")
