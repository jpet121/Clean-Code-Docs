"""Produce a portable, offline comparison."""

import json
from html import escape


def bar(value, cap):
    label = "over" if value > cap else ""
    return f'<span class="{label}"><meter max="{cap}" value="{min(value, cap)}"></meter> {value}</span>'


def totals(data, group):
    rows = [r for r in data.values() if group == "All" or r["kind"] == group]
    return [sum(r["size"] for r in rows), sum(r["lines"] for r in rows), len(rows)]


def summary(test):
    info = test.get("summary")
    if info:
        yield f"<h3>{escape(test['log'])} · " + ("Exact output" if test["exact"] else "Tests") + "</h3>"
        yield f"<p>{info['total']} named results · {escape(str(info['counts']))} · {info['unexplained']} unexplained skips"
        for name, reason in info["skips"]:
            yield f"<p>Skipped {escape(name)} · {escape(reason or 'MISSING REASON')} · blocks until reviewed"
        for issue in info["issues"]:
            yield "<p class=over>" + escape(issue)


def measurements(files):
    yield "<table><tr><th>Callable<th>Lines / 40<th>Depth / 3<th>Complexity / 8"
    for name, row in files.items():
        for fn, start, size, depth, paths in row.get("calls", []):
            yield f"<tr><td>{escape(name)}:{start} {escape(fn)}<td>{bar(size, 40)}<td>{bar(depth, 3)}<td>{bar(paths, 8)}"
    yield "</table><h3>Documents · lines / 120 and words / 20</h3>"
    for name, row in files.items():
        if "words" in row:
            yield f"<p>{escape(name)} {bar(row['lines'], 120)}<br>"
            yield " ".join(bar(n, 20) for n in row["words"])
        if row.get("rust_review") or row.get("review"):
            yield f"<p>Review {escape(name)} · {escape(', '.join(row.get('review', row.get('rust_review'))))}"


def detail(phase, snapshot, directory):
    yield f"<h2>{phase.title()}</h2>"
    yield from measurements(snapshot["files"])
    yield "<h3>Similar files</h3>"
    for a, b, ratio, exact in snapshot["duplicates"]:
        yield f"<p>{escape(a)} · {escape(b)} · {ratio:.2%}" + (" identical bytes" if exact else "")
    yield "<p>Excluded · " + escape(", ".join(snapshot["excluded"]) or "None")
    for test in snapshot["checks"]:
        yield from summary(test)
        raw = (directory / test["log"]).read_bytes()
        yield f"<details><summary>{escape(str(test['command']))} · exit {test['status']}</summary>"
        yield "<pre>" + escape(raw.decode(errors="replace")) + "</pre></details>"


def render(data, directory):
    yield """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Source comparison</title><style>
body{max-width:72rem;margin:auto;padding:4%;font:16px/1.55 system-ui;color:#153243}
h1,h2{letter-spacing:-.03em}h2{border-top:3px solid #087469;padding-top:1rem}
table{width:100%;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}
td,th{padding:.6rem;border-bottom:1px solid #ccd7d7}th{background:#edf6f4}
span{white-space:nowrap}meter{width:4rem}.over{color:#a12511;font-weight:bold}
pre{white-space:pre-wrap}body{overflow-wrap:anywhere}summary{cursor:pointer}
</style><h1>Source comparison</h1>"""
    yield "<strong>" + escape(data.get("status", "Blocked")) + "</strong>"
    yield "<pre>" + escape(data["note"]) + "</pre>"
    if data["test_change"]:
        yield "<p>Test outcomes or exact outputs changed. Compare the captured logs."
    if data["protected"]:
        yield "<p>Protected changes · " + escape(", ".join(data["protected"]))
    left, right = data["before"]["files"], data["after"]["files"]
    yield "<table><tr><th>Group<th>Bytes<th>Lines<th>Files"
    for kind in ("code", "docs", "tests", "other", "All"):
        yield "<tr><th>" + kind
        for a, b in zip(totals(left, kind), totals(right, kind)):
            yield f"<td>{a:,} → {b:,} ({b - a:+,})"
    yield "</table><h2>Changed files</h2>"
    for name in sorted(left.keys() | right.keys()):
        a, b = left.get(name, {}), right.get(name, {})
        if a.get("sha256") != b.get("sha256"):
            yield f"<p>{escape(name)} · {b.get('size', 0) - a.get('size', 0):+} bytes · {b.get('lines', 0) - a.get('lines', 0):+} lines"
    for phase in ("before", "after"):
        yield from detail(phase, data[phase], directory)
    yield (
        "<details><summary>Hashes and measurements</summary><pre>"
        + escape(json.dumps(data, indent=2))
        + "</pre></details></html>"
    )


def page(data, directory):
    return "\n".join(render(data, directory))
