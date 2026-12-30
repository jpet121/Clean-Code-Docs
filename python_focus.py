"""Capture, constrain and verify edits in a trusted Python project."""

import argparse
import ast
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import batch
import passages
from measure import digest, save_report, scan


def _declaration(tree, qualified):
    for name in qualified.split("."):
        siblings = tree.body
        matches = [n for n in siblings if getattr(n, "name", None) == name]
        if len(matches) != 1:
            raise ValueError(qualified)
        tree = matches[0]
    if not isinstance(tree, (ast.FunctionDef, ast.AsyncFunctionDef)):
        # Invalid selection in the source, not a caller type error.
        raise ValueError(qualified)  # noqa: TRY004
    return tree, siblings


def locate(tree, qualified):
    return _declaration(tree, qualified)[0]


def _protected_source(data, fn, siblings):
    names = [n.name for n in siblings if hasattr(n, "name")]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate declaration")
    start, end = batch.offsets(data, fn)
    body = fn.body[int(ast.get_docstring(fn) is not None) :]
    if not body:
        raise ValueError("Missing body")
    head = data[start : batch.offsets(data, body[0])[0]]
    first = fn.decorator_list[0].lineno if fn.decorator_list else fn.lineno
    prefix = b"".join(data.splitlines(True)[: first - 1])
    return {
        "before": digest(prefix),
        "after": digest(data[end:]),
        "signature": digest(data[len(prefix) : start] + head),
        "names": names,
    }


def scope(data, name, old=None):
    fn, siblings = _declaration(ast.parse(data), name)
    frozen = _protected_source(data, fn, siblings)
    if old and frozen != old:
        additions = set(frozen["names"]) - set(old["names"])
        extra = [n for n in siblings if getattr(n, "name", None) in additions]
        if not extra:
            raise ValueError("Outside selected body")
        scope(_without_helpers(data, fn, siblings, extra), name, old)
    return frozen, fn


def _without_helpers(data, fn, siblings, extra):
    positions = [siblings.index(n) for n in extra + [fn]]
    if max(positions) - min(positions) != len(extra):
        raise ValueError("Helpers must be adjacent")
    lines = data.splitlines(True)
    for n in reversed(extra):
        if not isinstance(n, ast.FunctionDef) or not n.name.startswith("_") or n.decorator_list:
            raise ValueError("Only private helpers allowed")
        del lines[n.lineno - 1 : n.end_lineno]
    return b"".join(lines)


def plan(first, others, docs):
    selected = ([first] if first else []) + others + docs
    if len({x.split(":")[0] for x in selected}) != len(selected):
        raise ValueError("Use --batch for repeated paths")
    return selected


def validate_changes(new, old, expected):
    a, b = old["files"], new["files"]
    if a.keys() != b.keys() or {k for k in a if a[k]["sha256"] != b[k]["sha256"]} != expected:
        raise ValueError("Changed files do not match the requested scope")


def comparison(a, b):
    for key in ("pytest_config", "outcomes", "deselected"):
        if a.get(key) != b.get(key):
            raise ValueError("Test selection changed")
    if a["cases"] != b["cases"]:
        if "pytest_config" not in a or sorted(a["cases"]) != sorted(b["cases"]):
            raise ValueError("Case identities or outcomes changed")
        return "Order changed"
    return "Matching test records"


def _target(root, files, spec, previous):
    path, fn = spec.rsplit(":", 1)
    if files.get(path, {}).get("kind") != "code":
        raise ValueError(spec)
    data = (root / path).read_bytes()
    frozen, node = scope(data, fn, previous)
    return {"spec": spec, "frozen": frozen, "line": node.lineno}


def selections(root, snap, old, cfg):
    targets, docs = cfg["targets"], cfg["docs"]
    if old:
        validate_changes(snap, old, {x.split(":")[0] for x in targets + docs})
    if cfg["batch"]:
        return batch.capture(root, snap, old, targets, docs, locate)
    plan(None, targets, docs)
    snap.update(targets=[], passages=[])
    for i, spec in enumerate(targets):
        previous = old["targets"][i]["frozen"] if old else None
        snap["targets"].append(_target(root, snap["files"], spec, previous))
    for i, spec in enumerate(docs):
        snap["passages"].append(
            passages.passage(root, snap["files"], spec, old["passages"][i]["frozen"] if old else None)
        )


def _baseline(cli, root, runtime):
    old = json.loads(Path("before.json").read_bytes())
    cfg = old["selection"]
    if (
        cfg["root"] != str(root)
        or cfg["runtime"] != runtime
        or digest(Path("before.log").read_bytes()) != old["log_hash"]
    ):
        cli.error("Baseline changed")
    return old, cfg


def _selection(cli, args, root):
    runtime = [sys.executable, sys.version]
    if args.after:
        flags = ("also", "doc", "focus", "config", "tests", "markers", "pytest", "batch")
        if any(getattr(args, k) for k in flags):
            cli.error("Selection inherited from baseline")
        return _baseline(cli, root, runtime)
    if not args.focus:
        cli.error("Choose --focus")
    cfg = {k: getattr(args, k) for k in ("batch", "pytest", "config", "markers")}
    cfg.update(
        root=str(root),
        runtime=runtime,
        targets=[args.focus, *args.also],
        docs=args.doc,
        tests=args.tests or ".",
    )
    return None, cfg


def _capture_tests(root, cfg, snap, log):
    runner = Path(__file__).with_name("collect_tests.py").resolve()
    with tempfile.TemporaryDirectory() as tmp, log.open("xb") as output:
        record = Path(tmp) / "results"
        cmd = [sys.executable, "-B", runner, record, json.dumps(cfg)]
        subprocess.run(cmd, cwd=root, stdout=output, stderr=subprocess.STDOUT, check=True)
        snap.update(json.loads(record.read_bytes()))
    snap["log_hash"] = digest(log.read_bytes())
    if scan(root, hashes_only=True) != {k: v["sha256"] for k, v in snap["files"].items()}:
        raise ValueError("Sources changed during tests")


def _finish(cli, args, root, snap, old, dest, log):
    cfg = snap["selection"]
    if args.show_focus:
        for target in snap["targets"]:
            path, fn = target["spec"].rsplit(":", 1)
            data = (root / path).read_bytes()
            print(ast.get_source_segment(data.decode(), locate(ast.parse(data), fn)))
    if old:
        if digest(Path("before.log").read_bytes()) != old["log_hash"]:
            cli.error("Changed baseline log")
        snap["summary"] = comparison(old, snap) + " · " + ", ".join(cfg["targets"])
        if snap["passages"]:
            snap["summary"] += " · " + next(passages.summary(old["passages"], snap["passages"]))
    with dest.open("x") as f:
        json.dump(snap, f, indent=2)
    if old:
        print(save_report(Path("report.html"), old, snap, args.after, [Path("before.log"), log]))


def _arguments():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("--trusted", required=True, action="store_true")
    for flag in ("pytest", "batch", "show-focus"):
        cli.add_argument("--" + flag, action="store_true")
    for flag in ("config", "markers", "focus", "tests", "after"):
        cli.add_argument("--" + flag)
    for flag in ("also", "doc"):
        cli.add_argument("--" + flag, action="append", default=[])
    args = cli.parse_args()
    return cli, args


def _scan_project(cli, root, cfg):
    for value in (cfg["tests"], cfg["config"]):
        if value and not (root / value).resolve().is_relative_to(root):
            cli.error("Keep selection inside the project")
    snap = scan(root)
    if any(name.endswith(".rs") and "calls" not in row for name, row in snap["files"].items()):
        cli.error("Resolve missing Rust metrics before capture")
    return snap


def main():
    cli, args = _arguments()
    from compare import checked

    checked(args.project)
    root = args.project.resolve()
    if Path.cwd().is_relative_to(root):
        cli.error("Use a separate evidence directory")
    stage = "after" if args.after else "before"
    dest = Path(stage + ".json")
    if dest.exists() or Path("report.html").exists():
        cli.error("Use fresh outputs")
    old, cfg = _selection(cli, args, root)
    snap = _scan_project(cli, root, cfg)
    snap.update(selection=cfg, focus=cfg["targets"][0])
    selections(root, snap, old, cfg)
    log = Path(stage + ".log")
    _capture_tests(root, cfg, snap, log)
    _finish(cli, args, root, snap, old, dest, log)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main()
