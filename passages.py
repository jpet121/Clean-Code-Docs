"""Measure selected Markdown and reStructuredText paragraphs without changing files."""
import hashlib
import re

from measure import prose


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def boundaries(spec, lines, previous):
    span = spec.rpartition(":")[2]
    if not re.fullmatch(r"[1-9][0-9]*-[1-9][0-9]*", span):
        raise ValueError("Use path:first-last with one-based inclusive lines")
    first, last = map(int, span.split("-"))
    if previous:
        last = len(lines) - previous["tail"]
    if not 1 <= first <= last <= len(lines):
        raise ValueError("Invalid or empty document span")
    if first > 1 and lines[first-2].strip():
        raise ValueError("Start at a paragraph boundary")
    if last < len(lines) and lines[last].strip():
        raise ValueError("End at a paragraph boundary")
    return first-1, last


INLINE = r"``[^`\n]+``|`[^`\n]+`"


def literals(text):
    tokens = re.findall(INLINE, text)
    plain = re.sub(INLINE, "", text)
    if re.search(r"(?m)^(?:[ \t]|[#>*+|=-]|\.\. |\d+[.)] )|[`<>\[\]]|://|::", plain):
        raise ValueError("Use plain paragraphs with optional inline literals. Review markup manually.")
    return tokens


def passage(root, files, spec, previous=None):
    name = spec.rsplit(":", 1)[0]
    if files.get(name, {}).get("kind") != "docs":
        raise ValueError("Choose a measured documentation file")
    data = (root/name).read_bytes()
    if fingerprint(data) != files[name]["sha256"]:
        raise ValueError("Document changed during scan")
    lines = data.splitlines(keepends=True)
    start, stop = boundaries(spec, lines, previous)
    prefix = b"".join(lines[:start])
    if len(re.findall(rb"(?m)^ {0,3}(?:```|~~~)", prefix)) % 2:
        raise ValueError("Review fenced code manually")
    text = b"".join(lines[start:stop]).decode()
    units = prose(text)
    if not units:
        raise ValueError("Expected a nonempty passage")
    frozen = dict(prefix=fingerprint(prefix),
                  suffix=fingerprint(b"".join(lines[stop:])),
                  tail=len(lines)-stop, literals=literals(text))
    if previous and frozen != previous:
        raise ValueError("Surrounding documentation or inline literals changed")
    return dict(spec=spec, frozen=frozen, lines=stop-start, words=sum(units),
                longest=max(units), over=sum(n>20 for n in units), text=text)


def summary(before, after):
    if before:
        total = lambda items: sum(row["words"] for row in items)
        file_count = len({r["spec"].rsplit(":", 1)[0] for r in before})
        suffix = "" if file_count == 1 else "s"
        yield f"Selected passages · {file_count} file{suffix} · total words {total(before)} → {total(after)}"
    for old, new in zip(before, after, strict=True):
        changes = [f"{key} {old[key]} → {new[key]}" for key in ("lines","words","longest","over")]
        yield f"Passage {new['spec']} · " + ", ".join(changes) + " (over 20 words)"
        yield "Before\n" + old["text"].rstrip()
        yield "After\n" + new["text"].rstrip()
