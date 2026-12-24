"""Freeze prose around selected paragraphs and validate local Markdown links."""

import re
from urllib.parse import unquote, urlsplit

from measure import digest


def _anchors(path):
    body = re.sub(r"(?ms)^(\x60{3}|~~~).*?^\1.*?$", "", path.read_text(encoding="utf8"))
    heads = re.findall(r"^#+\s+(.+)$", body, re.MULTILINE)
    return {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in heads}


def _local_file(root, source, url):
    parsed = urlsplit(url)
    if not url or url.endswith("#") or any((parsed.scheme, parsed.netloc, parsed.query)):
        raise ValueError(url)
    path = source.parent / unquote(parsed.path) if parsed.path else source
    if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(url)
    return path, parsed.fragment


def links(root, name, text):
    literals = re.findall(r"`[^`\n]+`", text)
    plain = re.sub(r"`[^`\n]+`", "", text)
    if re.search(r"[<>`]|!\[", plain):
        raise ValueError("Select plain paragraphs")
    urls = re.findall(r"\]\(([^)]*)\)", plain)
    for url in urls:
        path, fragment = _local_file(root, root / name, url)
        if fragment and fragment not in _anchors(path):
            raise ValueError(url)
    return {"links": urls, "literals": literals}


def _paragraph(data, span, spec, old):
    lines = data.splitlines(True)
    a, b = map(int, span.split("-"))
    if old:
        b = len(lines) - old["tail"]
    if not 1 <= a <= b <= len(lines) or b"\x60\x60\x60" in data or b"~~~" in data:
        raise ValueError(spec)
    before, paragraph, after = lines[: a - 1], lines[a - 1 : b], lines[b:]
    neighbors = before[-1:] + after[:1]
    if any(map(bytes.strip, neighbors)) or not all(map(bytes.strip, paragraph)):
        raise ValueError("Select a whole paragraph")
    return before, paragraph, after


def passage(root, files, spec, old=None):
    name, span = spec.rsplit(":", 1)
    if name not in files or files[name]["kind"] != "docs":
        raise ValueError(spec)
    data = (root / name).read_bytes()
    before, paragraph, after = _paragraph(data, span, spec, old)
    text = b"".join(paragraph).decode()
    bounds = dict(
        head=digest(b"".join(before)),
        tail=len(after),
        suffix=digest(b"".join(after)),
        **links(root, name, text),
    )
    if old and bounds != old:
        raise ValueError("Unselected documentation changed")
    return {
        "spec": spec,
        "text": text,
        "lines": len(paragraph),
        "words": len(text.split()),
        "frozen": bounds,
    }


def summary(old, new):
    count = len({r["spec"].split(":")[0] for r in new})
    yield f"{count} file{'s' if count != 1 else ''} · {sum(r['words'] for r in new)} total words"
