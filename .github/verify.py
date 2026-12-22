"""Offline checks for the standalone skill."""
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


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
    require(target.strip(), f"{path.name}: empty link")
    try:
        url = urlsplit(target)
        # Accessing port validates its syntax and range.
        _ = url.port
    except ValueError:
        raise SystemExit(f"Invalid URL: {target}") from None
    if target.lstrip().startswith("//"):
        require(url.hostname, f"Invalid URL: {target}")
    if url.scheme:
        require(url.scheme in ("http", "https") and url.hostname, f"Invalid URL: {target}")
    elif url.path:
        dest = (path.parent / unquote(url.path)).resolve()
        require(ROOT in dest.parents and dest.is_file(), f"{path.name}: broken link {target}")


WORDS = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")


def check_document(path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    require(len(lines) <= 120, f"{path.name} exceeds 120 lines")
    # Keep link labels in prose. Check inline image and link destinations separately.
    for target in re.findall(r"\]\(([^)]*)\)", text):
        check_link(path, target)
    prose = re.sub(r"\]\([^)]*\)", "]", text)
    prose = re.sub(r"^---\n.*?\n---\n", "", prose, count=1, flags=re.S)
    # Join wrapped paragraphs, but count table cells, headings and list items separately.
    for unit in re.split(r"\n\s*\n|\||\n(?=[#*-] )|(?<=[.!?])\s+", prose):
        words = WORDS.findall(unit)
        if len(words) > 20:
            raise SystemExit(f"{path.name}: {len(words)} words in {unit.strip()!r}")


if __name__ == "__main__":
    check_skill()
    require((ROOT / "README.md").is_file(), "Missing README.md")
    for doc in sorted(ROOT.rglob("*.md")):
        check_document(doc)
    print("Skill metadata, Markdown links, and document limits passed.")
