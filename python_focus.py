"""Focused capture for reviewed Python modules and documentation and trusted unittest or pytest discovery."""
import argparse
import ast
import io
import tokenize
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import batch
from passages import fingerprint as digest
import passages
from measure import scan, save_report


RUN = """
import json, sys, unittest
class Results(unittest.TextTestResult):
    def addSuccess(self, test):
        super().addSuccess(test)
        passed.append(test.id())
output = sys.argv[2]
passed = []
suite = unittest.defaultTestLoader.discover(sys.argv[1])
result = unittest.TextTestRunner(verbosity=2, resultclass=Results).run(suite)
if not result.wasSuccessful() or result.skipped or result.expectedFailures or not passed or len(passed) != result.testsRun:
    sys.exit(1)
with open(output, 'x') as out:
    json.dump(passed, out)
"""


DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def select(nodes, name, types):
    matches = [i for i, n in enumerate(nodes) if isinstance(n, types) and n.name == name]
    if len(matches) != 1:
        raise ValueError(f"Expected a unique declaration for {name}")
    return matches[0]


def locate(data, fn, parse=ast.parse):
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    if encoding != "utf-8" or b"\r" in data.replace(b"\r\n", b""):
        raise ValueError("Focus requires plain UTF-8 with LF or CRLF")
    nodes = parse(data).body
    *parents, name = fn.split(".")
    for parent in parents:
        nodes = nodes[select(nodes, parent, ast.ClassDef)].body
    return nodes, select(nodes, name, DEFS)


def check_helpers(nodes, begin, index, end):
    helpers = nodes[begin:index] + nodes[index + 1:end]
    if not begin <= index < end:
        raise ValueError("Missing surrounding definitions")
    for n in helpers:
        if not isinstance(n, DEFS) or not n.name.startswith("_") or n.decorator_list:
            raise ValueError("Only contiguous private helper functions allowed")
    check_names(nodes[:begin] + [nodes[index]] + nodes[end:], helpers)


def check_names(others, helpers):
    names = [node.name for node in helpers]
    existing = {node.name for node in others if hasattr(node, "name")}
    if len(set(names)) != len(names) or existing.intersection(names):
        raise ValueError("Helper name conflicts with a definition")


def scope(data, fn, previous=None):
    nodes, index = locate(data, fn)
    item = nodes[index]
    end = len(nodes) - previous["remaining"] if previous else index + 1
    begin = previous["begin"] if previous else index
    check_helpers(nodes, begin, index, end)
    offset = batch.offsets(data)
    first, last = item.body[0], nodes[end-1]
    start = offset(first.lineno, first.col_offset)
    stop = offset(last.end_lineno, last.end_col_offset)
    def declaration(node):
        return min([node.lineno] + [d.lineno for d in node.decorator_list])
    line = declaration(nodes[begin])
    frozen = dict(begin=begin, prefix=digest(data[:offset(line, 0)]),
                  header=digest(data[offset(declaration(item), 0):start]), suffix=digest(data[stop:]),
                  doc=ast.get_docstring(item, clean=False), remaining=len(nodes)-end)
    if previous and frozen != previous:
        raise ValueError("Signature, docstring or surrounding source changed")
    return frozen, line, last.end_lineno


def inventory(root, spec, old, snap):
    name, fn = spec.rsplit(":", 1)
    if name not in snap["files"] or not name.endswith(".py") or snap["files"][name]["kind"] != "code":
        raise ValueError("Choose a measured production module")
    data = (root/name).read_bytes()
    if digest(data) != snap["files"][name]["sha256"]:
        raise ValueError("Changed during scan")
    frozen, first, last = scope(data, fn, old and old["frozen"])
    return name, frozen, first, last


def target(root, spec, previous, snap):
    name, frozen, first, last = inventory(root, spec, previous, snap)
    rows, peak = batch.measurements(snap["files"][name]["calls"], first, last)
    return dict(frozen=frozen, spec=spec, rows=rows, peak=peak)


def plan(old, specs, docs, grouped=False):
    if old:
        specs = [row["spec"] for row in old["targets"]]
        docs = [row["spec"] for row in old["passages"]]
    names = [s.rsplit(":", 1)[0] for s in specs + docs]
    unique = set(names)
    if not grouped and len(unique) != len(names):
        raise ValueError("Choose one target per file")
    return specs, docs, unique


def validate_changes(snap, old, names):
    changed = {k for k in set(old["files"]) | set(snap["files"])
               if old["files"].get(k) != snap["files"].get(k)}
    if changed != names or snap["excluded"] != old["excluded"]:
        raise ValueError(f"Review edit scope. Missing {sorted(names-changed)}, unexpected {sorted(changed-names)}. "
                         "Check exclusions as well.")


def capture(root, spec, tests, log, old, pytest_args=None, also=(), docs=(), grouped=False):
    grouped = "batch" in old if old else grouped
    specs, docs, names = plan(old, [spec, *also], list(docs), grouped)
    snap = scan(root)
    if old:
        validate_changes(snap, old, names)
    if grouped:
        batch.capture(root, snap, old, specs, docs, locate)
    else:
        prior = old if old else {}
        targets = prior.get("targets", [None] * len(specs))
        snap["targets"] = [target(root, s, previous, snap) for s, previous in zip(specs, targets, strict=True)]
        snap["passages"] = [passages.passage(root, snap["files"], s, old and old["passages"][i]["frozen"])
                            for i,s in enumerate(docs)]
    primary = snap["targets"][0].copy()
    snap.update(frozen=primary.pop("frozen"), focus=primary)
    run_tests(root, tests, log, snap, pytest_args)
    return snap


def runner(tests, cases, options):
    if options is None:
        return [RUN, tests, str(cases)]
    script = Path(__file__).with_name("collect_pytest.py").read_text(encoding="utf-8")
    return [script, str(cases), "-p", "no:cacheprovider", "-q",
            "--strict-markers", "--strict-config", *options, tests]


def run_tests(root, tests, log, snap, options):
    with tempfile.TemporaryDirectory() as tmp:
        cases = Path(tmp).resolve()/"cases.json"
        with log.open("xb") as stream:
            subprocess.run([sys.executable, "-B", "-c", *runner(tests, cases, options)], cwd=root,
                           stdout=stream, stderr=subprocess.STDOUT, check=True)
        result = json.loads(cases.read_bytes())
        snap.update({"cases": result} if options is None else result)
        snap["log_hash"] = digest(log.read_bytes())
    if scan(root, hashes_only=True) != {k:v["sha256"] for k,v in snap["files"].items()}:
        raise ValueError("Tests changed measured files")


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    add = parser.add_argument
    add("project", type=Path)
    add("--trusted", action="store_true", required=True)
    add("--batch", action="store_true")
    add("--focus")
    add("--also", action="append", default=[], help="Another module.py:function")
    add("--doc", action="append", default=[], help="Prose range path:first-last")
    add("--pytest", action="store_true")
    add("--show-focus", action="store_true", help="Print trusted baseline source")
    add("--config", help="Project-relative pytest configuration")
    add("--markers", help="Explicit pytest marker expression")
    add("--tests", default=".")
    add("--after", metavar="MANUAL_NOTE")
    args = parser.parse_args()
    root = args.project.resolve(strict=True)
    if Path.cwd().is_relative_to(root):
        parser.error("Run in a separate evidence directory")
    return parser, args, root


def pytest_options(parser, args, root):
    if not args.pytest:
        if any((args.config, args.markers)):
            parser.error("Config and markers require --pytest")
        return None
    if args.after is not None:
        parser.error("The after run inherits test settings")
    options = []
    if args.config:
        path = (root/args.config).resolve(strict=True)
        if not path.is_file() or not path.is_relative_to(root):
            parser.error("Select an in-project configuration file")
        options.extend(["-c", str(path)])
    if args.markers:
        options.extend(["-m", args.markers])
    return options


def prepare(parser, args, root, runtime):
    args.runner = pytest_options(parser, args, root)
    old = None
    stage = "before"
    if args.after is not None:
        if not args.after.strip() or any((args.batch, args.focus, args.also, args.doc, args.show_focus, args.tests != ".")):
            parser.error("Provide only manual findings. Scope comes from before.json.")
        old = json.loads(Path("before.json").read_bytes())
        if "targets" not in old or old["runtime"] != runtime:
            parser.error("Use the same tool version, runtime and project")
        if digest(Path("before.log").read_bytes()) != old["log_hash"]:
            parser.error("Baseline log changed")
        args.runner = old.get("pytest_args")
        args.focus, args.tests = old["focus"]["spec"], old["tests"]
        stage = "after"
    return old, stage, paths(parser, args, root, stage)


def paths(parser, args, root, stage):
    tests = (root/args.tests).resolve(strict=True)
    if not args.focus or not tests.is_dir() or not tests.is_relative_to(root):
        parser.error("Choose a function and in-project test directory")
    dest = Path(stage+".json")
    if dest.exists() or (stage == "after" and Path("report.html").exists()):
        parser.error("Choose fresh evidence paths")
    return dest


def same_multiset(old, snap, key):
    return (key in ("cases", "deselected") and "outcomes" in old and key in snap
            and sorted(old[key]) == sorted(snap[key]))


def check_records(old, snap):
    reordered = []
    for key in ("cases", "pytest_config", "deselected", "outcomes"):
        if old.get(key) == snap.get(key):
            continue
        if not same_multiset(old, snap, key):
            raise ValueError(f"Test evidence changed in {key}")
        changed = [a for a, b in zip(old[key], snap[key]) if a != b]
        examples = [str(row[0] if key == "cases" else row)[:120] for row in changed[:2]]
        reordered.append(f"{len(changed)} {key} positions, e.g. {examples!r}")
    return reordered


def comparison(old, snap):
    reordered = check_records(old, snap)
    if "outcomes" not in snap:
        return f"{len(snap['cases'])} passing unittest IDs matched."
    order = f"Order changed for {'; '.join(reordered)}. Review ordering." if reordered else "Order matched."
    return (f"pytest {snap['pytest_config']['version']} · {len(snap['cases'])} IDs and outcomes matched. "
            f"{snap['outcomes']} · {len(snap['deselected'])} deselected. {order} "
            "Review skips, expected failures, warnings and coverage separately.")


def show_source(root, spec, snap):
    name, fn = spec.rsplit(":", 1)
    data = (root/name).read_bytes()
    if digest(data) != snap["files"][name]["sha256"]:
        raise ValueError("Source changed before display")
    _, first, last = scope(data, fn)
    print(f"{spec} · lines {first}–{last}")
    print("\n".join(data.decode().split("\n")[first-1:last]))


def describe(old, snap):
    yield comparison(old, snap)
    yield "Signatures, docstrings, surrounding text and other measured files matched."
    yield "Check meaning, coverage and rule exceptions separately."
    for a, b in zip(old["targets"], snap["targets"], strict=True):
        name = b["spec"].rsplit(":", 1)[0]
        delta = snap["files"][name]["size"] - old["files"][name]["size"]
        yield f"{b['spec']} · peak lines/depth/complexity {a['peak']} → {b['peak']} · file {delta:+} bytes"
        yield f"Named callable {a['rows'][0][2:]} → {b['rows'][0][2:]}"
    yield from passages.summary(old["passages"], snap["passages"])


def main():
    parser, args, root = options()
    runtime = [str(root), sys.executable, sys.version]
    old, stage, dest = prepare(parser, args, root, runtime)
    snap = capture(root, args.focus, args.tests, Path(stage+".log"), old, args.runner, args.also, args.doc, args.batch)
    snap.update(tests=args.tests, runtime=runtime, pytest_args=args.runner)
    if old:
        if digest(Path("before.log").read_bytes()) != old["log_hash"]:
            parser.error("Baseline log changed during tests")
        snap["summary"] = "\n".join(describe(old, snap))
        print(snap["summary"])
    with dest.open("x") as stream:
        json.dump(snap, stream, indent=2)
    if old:
        save_report(Path("report.html"), old, snap, args.after, [Path("before.log"), Path("after.log")])
    else:
        if args.show_focus:
            for row in snap["targets"]:
                show_source(root, row["spec"], snap)
            for row in snap["passages"]:
                print(row["spec"], row["text"])
        print(snap.get("outcomes", {"passed": len(snap["cases"])}), snap["focus"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
