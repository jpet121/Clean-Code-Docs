"""Compare two independent project copies and create a private evidence folder."""

import argparse
import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path

import review
from outcomes import parse
from dashboard import page
from metrics import describe, pairs

IGNORE = {".git", ".venv", "venv", "node_modules", "target", "__pycache__"}
PACKED = {".gz", ".tar", ".zip", ".xz", ".7z", ".bz2"}


def checked(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
        raise ValueError(f"Inspect linked path manually: {path}")
    return info.st_mode


def _entries(root):
    queue = [root]
    while queue:
        for p in queue.pop().iterdir():
            mode = checked(p)
            if p.name not in IGNORE and stat.S_ISDIR(mode):
                queue.append(p)
            else:
                yield p, mode


def inventory(root):
    skipped, content = [], {}
    for p, mode in _entries(root):
        key = p.relative_to(root).as_posix()
        if p.name not in IGNORE and not stat.S_ISREG(mode):
            raise ValueError(f"Unsupported file: {p}")
        if p.name in IGNORE or p.suffix in PACKED:
            skipped.append(key)
        else:
            content[key] = p.read_bytes()
    if not content:
        raise ValueError(f"No maintained files in {root}")
    return content, sorted(skipped)


def role(path):
    if path.suffix in (".md", ".rst"):
        return "docs"
    if path.suffix not in (".py", ".rs"):
        return "other"
    test = "tests" in path.parts or path.name == "tests.py"
    return "tests" if test or path.stem.startswith("test_") or path.stem.endswith("_test") else "code"


def _classify_modules(files):
    gated, shared = {}, set()
    for name, row in files.items():
        declarations = row.pop("_modules", ())
        path = Path(name)
        if path.name not in ("lib.rs", "main.rs", "mod.rs"):
            continue
        for ident, test_only in declarations:
            stem = path.parent / ident
            found = files.keys() & {stem.with_suffix(".rs").as_posix(), (stem / "mod.rs").as_posix()}
            if len(found) != 1:
                continue
            target = found.pop()
            if test_only:
                gated.setdefault(target, name)
            else:
                shared.add(target)
    for module in gated.keys() - shared:
        files[module].update(kind="tests", test_module=gated[module])


def _file_metrics(path, data, rust, memo):
    fingerprint = hashlib.sha256(data).hexdigest()
    key = path.suffix, fingerprint, rust
    if key not in memo:
        try:
            memo[key] = rust(data) if rust and path.suffix == ".rs" else describe(path.suffix, data)
        except (SyntaxError, ValueError, ImportError) as error:
            raise ValueError(f"{path}: {error}") from error
    return dict(
        size=len(data), lines=len(data.splitlines()), kind=role(path), sha256=fingerprint, **memo[key]
    )


def scan(root, memo=None, *, rust=None):
    memo = {} if memo is None else memo
    checked(root)
    bodies, skipped = inventory(root)
    files = {name: _file_metrics(Path(name), data, rust, memo) for name, data in sorted(bodies.items())}
    _classify_modules(files)
    signature = tuple((path, row["sha256"]) for path, row in files.items())
    if signature not in memo:
        memo[signature] = sorted(pairs(bodies))
    return {"files": files, "excluded": skipped, "duplicates": memo[signature]}


def evidence(command, raw):
    probe = command[0] == "{output}"
    summary = parse(raw, probe=probe)
    return {"summary": summary, "exact": probe, "sha256": hashlib.sha256(raw).hexdigest()}


def execute(root, commands, folder, phase, snapshot):
    results = []
    for number, command in enumerate(commands, 1):
        args = command[1:] if command[0] == "{output}" else command
        argv = [word.replace("{root}", str(root)).replace("{python}", sys.executable) for word in args]
        log = folder / f"{phase}-{number}.log"
        with log.open("xb") as output:
            result = subprocess.run(
                argv, check=False, cwd=root, stdout=output, stderr=subprocess.STDOUT
            )
        results.append(dict(command=command, status=result.returncode, log=log.name,
                            **evidence(command, log.read_bytes())))
        if result.returncode:
            break
    if commands:
        verify_inventory(root, snapshot, phase)
    return results


def verify_inventory(root, snapshot, phase):
    checked(root)
    bodies, excluded = inventory(root)
    live = {k: hashlib.sha256(v).hexdigest() for k, v in bodies.items()}
    added = set(excluded) - set(snapshot["excluded"])
    generated = [name for name in added if Path(name).name in {"target", "__pycache__"}]
    snapshot["excluded"] = sorted(snapshot["excluded"] + generated)
    if live != {k: v["sha256"] for k, v in snapshot["files"].items()}:
        raise ValueError(f"Tests changed the {phase} inventory. Restore the copy and retry.")


def protected(before, after):
    for name in sorted(before.keys() | after.keys()):
        a, b = before.get(name, {}), after.get(name, {})
        if a == b:
            continue
        if "tests" in (a.get("kind"), b.get("kind")) or Path(name).name in (
            "REQUIREMENTS.md",
            "LICENSE",
        ):
            yield name


def _check_logs(report, output):
    for phase in ("before", "after"):
        for number, check in enumerate(report[phase]["checks"], 1):
            name = f"{phase}-{number}.log"
            if check["log"] != name:
                raise ValueError("Unexpected test log")
            path = output / name
            checked(path)
            raw = path.read_bytes()
            recorded = dict(summary=check["summary"], exact=check["exact"], sha256=check["sha256"])
            if evidence(check["command"], raw) != recorded:
                raise ValueError("Test log changed")


def _write_report(report, output):
    _check_logs(report, output)
    content = json.dumps(report, indent=2).encode()
    records = json.dumps(review.checklist(content), indent=2).encode()
    for name, data in (
        ("comparison.json", content),
        ("review.json", records),
        ("index.html", page(report, output).encode()),
    ):
        path = output / name
        path.write_bytes(data)
        if path.read_bytes() != data:
            raise OSError("Incomplete report. Retry in a fresh folder.")


def _results(snapshot):
    return [(row["command"], row["summary"]["cases"], row["sha256"] if row["exact"] else None)
            for row in snapshot["checks"]]


def _outcome(report):
    before, after = report["before"], report["after"]
    report["protected"] = list(protected(before["files"], after["files"]))
    report["test_change"] = _results(before) != _results(after)
    failed = any(row["status"] or row["summary"]["issues"] for row in before["checks"] + after["checks"])
    if before["checks"] and all(check["exact"] for check in before["checks"]):
        return "Blocked"
    if any((report["protected"], failed, report["test_change"])):
        return "Blocked"
    return "Review pending" if before["checks"] else "Measurements only"


def validate_evidence(report, folder):
    memo = {}
    for phase in ("before", "after"):
        snap = report[phase]
        live = scan(Path(snap["root"]), memo)
        for key, value in live.items():
            if json.loads(json.dumps(value)) != snap[key]:
                raise ValueError(f"Changed {phase} inputs. Repeat comparison.")
    if _outcome(report) != "Review pending":
        raise ValueError("Comparison blocked")
    _check_logs(report, folder)


def compare(original, edited, output, commands, note):
    for path in (original, edited):
        checked(path)
    roots = original.resolve(), edited.resolve()
    if any(a.is_relative_to(b) for a, b in (roots, roots[::-1])):
        raise ValueError("Use two separate project copies.")
    if any(output.resolve().is_relative_to(root) for root in roots):
        raise ValueError("Keep evidence outside both copies.")
    output.mkdir()
    memo, report = {}, {"note": note}
    for phase, root in zip(("before", "after"), roots):
        snap = scan(root, memo)
        snap["root"] = str(root)
        snap["checks"] = execute(root, commands, output, phase, snap)
        report[phase] = snap
    report["blocked"] = True  # Only review.accept can authorize delivery.
    report["status"] = _outcome(report)
    _write_report(report, output)
    print(output / "index.html")
    print(report["status"])
    _instructions(report)
    return 1 if report["status"] == "Blocked" else review.PENDING


def _instructions(report):
    if report["status"] == "Review pending":
        print("Complete review.json and run review.py EVIDENCE --check.")
    elif report["status"] == "Blocked" and all(row["exact"] for row in report["before"]["checks"]):
        print("Output probes require a passing test suite.")


def _argument(word):
    return isinstance(word, str) and "\0" not in word


def _commands(path):
    commands = json.loads(path.read_bytes())
    if not isinstance(commands, list) or not commands:
        raise ValueError("Supply a nonempty JSON list of commands.")
    for command in commands:
        if not isinstance(command, list) or not command:
            raise ValueError("Supply a nonempty argument list for each command")
        if not all(map(_argument, command)):
            raise ValueError("Use nonempty argument lists of strings.")
        if command == ["{output}"]:
            raise ValueError("Supply an output command")
    return commands


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "edited", "output"):
        cli.add_argument(name, type=Path)
    cli.add_argument(
        "--trusted", type=Path, help="Execute reviewed command lists on both trusted copies"
    )
    cli.add_argument("--note", default="", help="Review findings")
    args = cli.parse_args()
    try:
        commands = _commands(args.trusted) if args.trusted else []
        return compare(args.original, args.edited, args.output, commands, args.note)
    except (OSError, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
