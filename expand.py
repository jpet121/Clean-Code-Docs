"""Explicit, offline Cargo capture for trusted projects. See RUST.md."""
import argparse
import sys
from copy import copy
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from measure import checked_paths, redirected, verify_report, save_report, rust_result, rust_tree, scan

COMMENTS = ("line_comment", "block_comment")
ATTACHED = ("attribute_item", *COMMENTS)
DOC_PREFIXES = (b"///", b"//!", b"/**", b"/*!")
ITEMS = {"const_item", "static_item", "type_item", "struct_item", "enum_item",
         "trait_item", "impl_item", "macro_definition", "mod_item"}


def node_name(node):
    return node.child_by_field_name("name").text.decode()


def attribute(node, pattern):
    prev = node.prev_named_sibling
    while prev and prev.type in ATTACHED:
        if prev.type == "attribute_item":
            match = re.fullmatch(pattern, prev.text)
            if match:
                return match
        prev = prev.prev_named_sibling


def has_test_attribute(node):
    return bool(attribute(node, rb"#\s*\[\s*test\s*\]"))


def harness_marker(node):
    """Recognize compiler test descriptors separately from source #[test] functions."""
    kind = node.child_by_field_name("type")
    if not kind or kind.text.split(b"::")[-1] != b"TestDescAndFn":
        return None
    match = attribute(node, rb'#\s*\[\s*rustc_test_marker\s*=\s*"([^"]+)"\s*\]')
    return match[1].decode() if match else None


def derived_impl(node):
    return bool(attribute(node, rb"#\s*\[\s*automatically_derived\s*\]"))


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    return fingerprint(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def engine():
    import importlib.metadata as meta
    return digest([fingerprint(Path(p).read_bytes())
                   for p in (__file__, Path(__file__).with_name("measure.py"))] +
                  [meta.version(p) for p in ("tree-sitter", "tree-sitter-rust")])


def suites(text):
    results = []
    for section in re.split(r"(?m)^cargo test ", text)[1:]:
        command = section.splitlines()[0]
        cases = sorted(re.findall(r"(?m)^test (.+) \.\.\. (ok|ignored)(?:, [^\n]*)?$", section))
        counts = re.findall(r"test result: ok\. (\d+) passed; 0 failed; (\d+) ignored;", section)
        totals = [sum(map(int, column)) for column in zip(*counts)]
        observed = Counter(status for _, status in cases)
        if totals != [observed["ok"], observed["ignored"]]:
            raise ValueError("Unrecognized Cargo test evidence, review logs manually")
        results.append([command, list(map(list, cases))])
    if not results:
        raise ValueError("No Cargo test evidence")
    return sorted(results)


def evidence_digest(snapshot):
    inputs = {name: row["sha256"] for name, row in snapshot["files"].items()}
    return digest([inputs, snapshot["rust_builds"], snapshot.get("native_tests"),
                   snapshot.get("focus"), snapshot.get("input_rules")])


def reviewed_rows(path):
    before = json.loads(path.read_bytes())
    if before.get("engine") != engine() or before.get("build_digest") != evidence_digest(before):
        raise ValueError("Reference environment or metrics changed")
    if not before.get("native_tests"):
        raise ValueError("Reference lacks comparable test evidence")
    return before


def compare_builds(old, new):
    def indexed(builds):
        result = {b["label"]: b for b in builds}
        if len(result) != len(builds):
            raise ValueError("Duplicate compiler configuration")
        return result

    left, right = indexed(old), indexed(new)
    if not left or left.keys() != right.keys():
        raise ValueError("Changed profile selection")
    changes = []
    for label, a in left.items():
        b = right[label]
        if any(a[k] != b[k] for k in ("compiler", "features", "package", "crate")):
            raise ValueError("Changed toolchain or target")
        if a.get("external_hashes") != b.get("external_hashes"):
            raise ValueError("External Rust content changed")
        if a.get("inputs") != b.get("inputs"):
            raise ValueError("Workspace Rust input selection changed")
        if a["artifacts"].keys() != b["artifacts"].keys():
            raise ValueError("Generated file set changed")
        for name, row in a["artifacts"].items():
            other = b["artifacts"][name]
            same = row["sha256"] == other["sha256"]
            if not same and name != "expanded.rs":
                raise ValueError(f"Generated file changed: {label} {name}")
            if row.get("derived_impls", []) != other.get("derived_impls", []):
                raise ValueError(f"Compiler-marked derive implementations changed: {label}")
            changes.append([label, name, "identical" if same else "changed, inspect expansion",
                            len(row.get("derived_impls", []))])
    return changes


def artifact(data, name):
    data.decode("utf-8")
    root, units = rust_tree(data)
    if root.has_error:
        raise ValueError(f"{name}: rejected syntax, manual review required")
    row = rust_result(root, units)
    stack, counts = [root], Counter()
    declarations = dict(public_type_aliases=0, test_functions=0, macro_definitions=0, constants=0)
    impls, markers, derived = [], [], []
    while stack:
        node = stack.pop()
        if node.type == "type_item" and any(
                c.type == "visibility_modifier" and c.text == b"pub" for c in node.named_children):
            declarations["public_type_aliases"] += 1
        if node.type == "function_item" and has_test_attribute(node):
            declarations["test_functions"] += 1
        if node.type == "const_item":
            marker = harness_marker(node)
            if marker:
                markers.append(marker)
        if node.type == "impl_item" and node.child_by_field_name("trait"):
            trait = node.child_by_field_name("trait").text.decode()
            receiver = node.child_by_field_name("type").text.decode()
            impls.append(f"{trait} for {receiver}")
            if derived_impl(node):
                derived.append([impls[-1], fingerprint(data[node.start_byte:node.end_byte])])
        if node.type in ITEMS:
            counts[node.type] += 1
        if node.type not in ("macro_invocation", "macro_definition"):
            stack.extend(node.named_children)
    declarations.update(macro_definitions=counts["macro_definition"], constants=counts["const_item"])
    if derived:
        row["derived_impls"] = sorted(derived)
    if markers:
        row["harness_tests"] = sorted(markers)
    row.update(trait_impls=sorted(impls), declarations=declarations, size=len(data), lines=len(data.splitlines()),
               sha256=fingerprint(data), items=dict(sorted(counts.items())))
    return row


def verify(root, snapshot):
    live = scan(root, hashes_only=True)
    expected = {name: row["sha256"] for name, row in snapshot["files"].items()}
    if live != expected:
        raise ValueError("Source changed. Capture a new snapshot before expansion.")


def inputs():
    p = argparse.ArgumentParser(description=__doc__)
    add = p.add_argument
    add("project", type=Path)
    add("snapshot", type=Path)
    add("--trusted", required=True, action="store_true",
        help="Allow this project's build scripts and procedural macros to execute")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--bin")
    group.add_argument("--test")
    add("-p", "--package", action="append", help="Workspace member name, repeat to batch")
    add("--stable-members", action="store_true", help="Allow unstable expansion for selected targets")
    add("--profile", action="append", metavar="PACKAGE=FEATURES",
        help="Repeat for independent selections. Include default explicitly if wanted.")
    add("--features")
    add("--no-default-features", action="store_true")
    add("--stable-crate", help="Explicitly allow unstable expansion only for this Rust crate")
    add("--no-debuginfo", action="store_true", help="Request no debug symbols for Cargo dev and test builds")
    add("--report", type=Path, help="Write a new external HTML report with both test logs")
    add("--note", help="Manual review for --report")
    add("--require-edit", action="store_true", help="Stop before Cargo if focused source is unchanged")
    add("--expect-input", action="append", help="Require measured PATH=on,off in profile order")
    add("--external-rust", action="append", type=Path, help="Allow one reviewed external .rs file per flag")
    add("--source-map", action="store_true", help="Record workspace Rust inputs per library profile")
    add("--number-focus", action="store_true", help="Print focused source with relative line numbers")
    add("--show-focus", action="store_true", help="Print the exact editable source region")
    add("--view-module", help="One exact path or comma-separated paths in profile order")
    add("--check-views", type=Path, help="Verify focused changes against original saved views")
    add("--focus", help="Require a single Rust replacement, PATH:FUNCTION")
    add("--against", type=Path, help="Check trusted reference snapshot and reuse identical artifact metrics")
    add("--scan", action="store_true", help="Create a new workspace snapshot during capture")
    add("--test-scopes", help="Run one explicit lib or tests scope per profile, comma-separated")
    add("--log", type=Path, help="Fresh external path for native test output")
    add("--reuse-target", action="store_true",
        help="Cache expansions separately under a dedicated external CARGO_TARGET_DIR")
    add("--save", type=Path, help="New external folder for raw expansion and generated files")
    return p.parse_args()


def options(args):
    if args.bin:
        flags = ["--bin", args.bin]
    elif args.test:
        flags = ["--test", args.test]
    else:
        flags = ["--lib"]
    if args.features:
        flags.extend(["--features", args.features])
    if args.no_default_features:
        flags.append("--no-default-features")
    return flags


def metadata(root, env):
    command = ["cargo", "metadata", "--offline", "--locked", "--no-deps", "--format-version=1"]
    return json.loads(subprocess.check_output(command, cwd=root, env=env))


def selected_target(root, args, env):
    meta = getattr(args, "meta", None) or metadata(root, env)
    names = []
    for package in meta["packages"]:
        if Path(package["manifest_path"]).resolve() != root / "Cargo.toml":
            continue
        for target in package["targets"]:
            if args.bin or args.test:
                kind = "bin" if args.bin else "test"
                if kind in target["kind"] and target["name"] == (args.bin or args.test):
                    names.append(target["name"])
            elif set(target["kind"]) & {"lib", "rlib", "dylib", "cdylib", "staticlib", "proc-macro"}:
                names.append(target["name"])
    if len(names) != 1:
        raise ValueError("Choose one target from a package manifest")
    return names[0]


def build_environment(args):
    env = os.environ.copy()
    if getattr(args, "no_debuginfo", False):
        env.update(CARGO_PROFILE_TEST_DEBUG="0", CARGO_PROFILE_DEV_DEBUG="0")
    return env


def external_files(paths, root, target=None):
    result = {}
    for value in paths or ():
        path = value.resolve(strict=True)
        if (value.is_symlink() or path.is_relative_to(root) or not path.is_file()
                or path.suffix != ".rs" or (target and path.is_relative_to(target.resolve()))):
            raise ValueError("Choose an explicit external regular Rust source outside Cargo targets")
        key = "@external/" + path.name
        if key in result:
            raise ValueError("Duplicate external Rust basename")
        result[key] = (path, fingerprint(path.read_bytes()))
    return result


def workspace_inputs(data, workspace, entry, approved=None):
    """Read rustc's empty input rules, never retain environment records."""
    paths = set()
    for line in data.splitlines():
        if not line.endswith(".rs:") or line.startswith("#"):
            continue
        name = line[:-1].replace("\\ ", " ")
        path = (workspace / name).resolve()
        if approved and path in approved:
            paths.add(approved[path])
            continue
        if not path.is_relative_to(workspace) or not path.is_file():
            raise ValueError("Unsupported or external Rust dependency. Review source selection manually.")
        paths.add(path.relative_to(workspace).as_posix())
    if Path(entry).resolve().relative_to(workspace).as_posix() not in paths:
        raise ValueError("Missing Rust entry in compiler dependency records")
    return sorted(paths)


def compile_view(root, tmp, args):
    env = build_environment(args)
    env.pop("RUSTC_BOOTSTRAP", None)
    env["CARGO_TARGET_DIR"] = str(getattr(args, "target_dir", tmp / "target"))
    name = selected_target(root, args, env)
    if args.stable_crate:
        if name.replace("-", "_") != args.stable_crate:
            raise ValueError("Opt-in crate differs from selected Cargo target")
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", args.stable_crate):
            raise ValueError("Specify a single Rust crate identifier")
        env["RUSTC_BOOTSTRAP"] = args.stable_crate
    if getattr(args, "bootstrap", None):
        env["RUSTC_BOOTSTRAP"] = args.bootstrap
    output = tmp / "expanded.rs"
    output.unlink(missing_ok=True)
    command = ["cargo", "rustc", "--offline", "--locked", "--message-format=json",
               *options(args), "--", "-Zunpretty=expanded", "-o", str(output)]
    deps = tmp / "sources.d"
    if getattr(args, "source_map", False):
        deps.unlink(missing_ok=True)
        command.append("--emit=dep-info=" + str(deps))
    proc = subprocess.run(command, cwd=root, env=env, stdout=subprocess.PIPE, check=False)
    messages = [json.loads(line) for line in proc.stdout.splitlines()]
    if proc.returncode:
        errors = [x["message"].get("rendered", "") for x in messages if x["reason"] == "compiler-message"]
        raise RuntimeError("Cargo expansion failed. " + "".join(errors)[-3000:])
    targets = [x for x in messages if x["reason"] == "compiler-artifact"
              and Path(x["manifest_path"]).resolve() == root / "Cargo.toml"
              and x["target"]["name"] == name and "custom-build" not in x["target"]["kind"]]
    if not targets:
        raise ValueError("Missing selected Cargo artifact")
    target = targets[-1]
    if args.stable_crate and target["target"]["name"].replace("-", "_") != args.stable_crate:
        raise ValueError("Opt-in crate differs from selected Cargo target")
    approved = {path: key for key, (path, _) in getattr(args, "external_inputs", {}).items()}
    files = {"expanded.rs": output.read_bytes()}
    for msg in messages:
        if msg["reason"] == "build-script-executed" and msg["package_id"] == target["package_id"]:
            outputs = generated(getattr(args, "target_dir", tmp), Path(msg["out_dir"]))
            if files.keys() & outputs.keys():
                raise ValueError("Multiple build outputs share a file name")
            for key in outputs:
                physical = (Path(msg["out_dir"]) / key.removeprefix("generated/")).resolve()
                if physical in approved:
                    raise ValueError("Ambiguous generated source")
                approved[physical] = "@" + key
            files.update(outputs)
    if getattr(args, "source_map", False):
        target["inputs"] = workspace_inputs(deps.read_text(), args.workspace_root,
                                            target["target"]["src_path"], approved)
    return target, files


def generated(tmp, out):
    if not out.is_dir() or redirected(out) or not out.resolve().is_relative_to(tmp):
        raise ValueError("Unexpected build output location")
    files = {}
    for path in sorted(checked_paths(out)):
        if path.is_file() and path.suffix == ".rs":
            files["generated/" + path.relative_to(out).as_posix()] = path.read_bytes()
    return files


def members(root, args):
    packages = getattr(args, "package", None)
    if not packages:
        if getattr(args, "stable_members", False):
            raise ValueError("--stable-members requires explicit packages")
        return [(None, root)]
    if len(set(packages)) != len(packages) or args.stable_crate:
        raise ValueError("Choose distinct packages and use --stable-members for stable Rust")
    args.meta = metadata(root, os.environ)
    paths = {p["name"]: Path(p["manifest_path"]).resolve().parent for p in args.meta["packages"]
             if p["id"] in args.meta["workspace_members"]}
    plans, targets = [], []
    for name in packages:
        if name not in paths or not paths[name].is_relative_to(root):
            raise ValueError(f"Unknown or external workspace member {name}")
        folder = paths[name]
        target = selected_target(folder, args, os.environ).replace("-", "_")
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", target):
            raise ValueError("Unsupported target identifier")
        targets.append(target)
        plans.append((name, folder))
    if args.stable_members:
        args.bootstrap = ",".join(dict.fromkeys(targets))
    return plans


def selections(root, args):
    profiles = getattr(args, "profile", None)
    if not profiles:
        return [(package, member, args, package) for package, member in members(root, args)]
    if args.package or args.features or args.no_default_features or args.stable_crate:
        raise ValueError("Profiles replace package and feature flags")
    parsed = []
    for spec in profiles:
        name, sep, features = spec.partition("=")
        values = features.split(",") if features else []
        if not name or not sep or any(not re.fullmatch(r"[\w.+-]+", value) for value in values):
            raise ValueError("Use PACKAGE=feature,feature with local feature names")
        flags = tuple(sorted(set(values) - {"default"}))
        key = (name, flags, "default" not in values)
        if key in parsed:
            raise ValueError("Duplicate feature selection")
        parsed.append(key)
    common = copy(args)
    common.package = list(dict.fromkeys(name for name, _, _ in parsed))
    paths = dict(members(root, common))
    available = {p["name"]: p["features"] for p in common.meta["packages"]}
    plans = []
    for index, (name, flags, disabled) in enumerate(parsed, 1):
        if set(flags) - available[name].keys():
            raise ValueError(f"Unknown feature for {name}")
        config = copy(common)
        config.features = ",".join(flags) or None
        config.no_default_features = disabled
        plans.append((name, paths[name], config, f"{index:02d}-{name}"))
    return plans


def test_profiles(root, plans, scopes, log):
    if not scopes and log is None:
        return
    choices = scopes.split(",") if scopes else []
    if not log or len(choices) != len(plans) or set(choices) - {"lib", "tests"}:
        raise ValueError("Specify --log and one lib or tests scope per profile")
    if log.resolve().is_relative_to(root) or log.is_symlink():
        raise ValueError("Keep the test log outside the workspace")
    with log.open("xb") as output:
        for scope, (package, _, config, _) in zip(choices, plans):
            command = ["cargo", "test", "--offline", "--locked", "-p", package,
                       "--" + scope, *options(config)[1:]]
            output.write((" ".join(command) + "\n").encode())
            output.flush()
            subprocess.run(command, cwd=root, env=build_environment(config), stdout=output,
                           stderr=subprocess.STDOUT, check=True)


def batch(root, args, snapshot):
    saved = {}
    builds = snapshot.setdefault("rust_builds", [])
    plans = selections(root, args)
    prior = getattr(args, "reference", None)
    cache = {row["sha256"]: row for b in (prior or {}).get("rust_builds", [])
             for row in b["artifacts"].values()}
    if getattr(args, "test_scopes", None) or getattr(args, "log", None):
        if not args.profile or args.bin or args.test:
            raise ValueError("Test scopes require library profiles")
        test_profiles(root, plans, args.test_scopes, args.log)
        if not snapshot["rust_builds"]:
            try:
                snapshot["native_tests"] = suites(args.log.read_text())
            except ValueError:
                if prior:
                    raise
            if prior and snapshot.get("native_tests") != prior["native_tests"]:
                raise ValueError("Test names, status or selections changed")
    with tempfile.TemporaryDirectory() as folder:
        for package, member, config, directory in plans:
            if getattr(args, "source_map", False):
                config.workspace_root = root
                config.external_inputs = args.external_inputs
            target, files = compile_view(member, Path(folder).resolve(), config)
            version = subprocess.check_output(["rustc", "-vV"], cwd=member, text=True)
            prefix = ["-p", package] if package else []
            label = " ".join([*prefix, *options(config), version.splitlines()[0], *sorted(target["features"])])
            if getattr(config, "no_debuginfo", False):
                label += " [debug symbols off]"
            if any(b["label"] == label for b in builds):
                raise ValueError("Configuration already recorded")
            rows = {}
            for name, data in files.items():
                key = fingerprint(data)
                if key not in cache:
                    cache[key] = artifact(data, name)
                rows[name] = cache[key]
            builds.append(dict(label=label, compiler=version, features=target["features"],
                               crate=target["target"]["name"], package=package, artifacts=rows))
            if getattr(args, "source_map", False):
                inputs = target["inputs"]
                generated_keys = {"@" + key for key in files if key.startswith("generated/")}
                external = args.external_inputs
                reserved = generated_keys | external.keys()
                if reserved & snapshot["files"].keys():
                    raise ValueError("Virtual source name collides with workspace input")
                if set(inputs) - snapshot["files"].keys() - reserved:
                    raise ValueError("Unmeasured Rust dependencies. Review source selection manually.")
                builds[-1]["inputs"] = inputs
                builds[-1]["external_hashes"] = {k: external[k][1] for k in inputs if k in external}
                saved[f"{directory}/sources.json"] = json.dumps(inputs, indent=2).encode()
                print(directory, len(inputs), "Rust inputs")
            for name, data in files.items():
                saved[f"{directory}/{name}" if directory else name] = data
    return saved


def focus_region(root, snapshot, spec, prior=None):
    """Check a single top-level function replacement and contiguous private helpers."""
    name, sep, function = spec.rpartition(":")
    if not sep or not name.endswith(".rs") or name not in snapshot["files"]:
        raise ValueError("Select a measured Rust path and top-level function")
    data = (root / name).read_bytes()
    if fingerprint(data) != snapshot["files"][name]["sha256"]:
        raise ValueError("Focused input changed during capture")
    tree, _ = rust_tree(data)
    matches = [n for n in tree.named_children if n.type == "function_item"
               and node_name(n) == function]
    if tree.has_error or len(matches) != 1:
        raise ValueError("Expected one unambiguous top-level function")
    item = matches[0]
    signature = data[item.start_byte:item.child_by_field_name("body").start_byte]
    functions = [function]
    if prior is None:
        start, end = item.start_byte, item.end_byte
    else:
        old = prior["focus"]
        if old["spec"] != spec:
            raise ValueError("Focus changed")
        others = lambda s: {k: v["sha256"] for k, v in s["files"].items() if k != name}
        if others(prior) != others(snapshot):
            raise ValueError("Files outside requested refactor changed")
        start, end = old["start"], len(data) - old["tail"]
        if not start <= item.start_byte < item.end_byte <= end:
            raise ValueError("Function moved outside permitted region")
        if fingerprint(signature) != old["frozen"][2]:
            raise ValueError("Restore the exact function declaration including mut and whitespace. "
                             "Keep helpers private with optional #[inline] only.")
        region, _ = rust_tree(data[start:end])
        if region.has_error:
            raise ValueError("Unrecognized helper syntax")
        for node in region.named_children:
            if node.type in COMMENTS:
                continue
            if node.type == "attribute_item" and node.text == b"#[inline]":
                continue
            if node.type != "function_item":
                raise ValueError("Only plain functions allowed inside the replacement. Use private helpers with optional #[inline] only")
            helper = node_name(node)
            if helper == function:
                continue
            functions.append(helper)
            if any(c.type == "visibility_modifier" for c in node.named_children):
                raise ValueError("New helpers must be private")
    frozen = [fingerprint(chunk) for chunk in (data[:start], data[end:], signature)]
    if prior is not None and frozen != old["frozen"]:
        raise ValueError("Signature or surrounding source changed")
    first = data.count(b"\n", 0, start) + 1
    last = data.count(b"\n", 0, end) + 1
    rows = [r for r in snapshot["files"][name]["calls"] if r[1] <= last and r[1] + r[2] > first]
    if not rows:
        raise ValueError("Missing callable measurements")
    peak = [max(row[i] for row in rows) for i in (2, 3, 4)]
    declaration = data.count(b"\n", 0, item.start_byte) + 1
    attached = [declaration - r[1] for r in rows if r[0] == function and r[1] <= declaration]
    prefix = attached[0] if len(attached) == 1 else None
    return dict(spec=spec, prefix=prefix, functions=functions, start=start, tail=len(data) - end, frozen=frozen, rows=rows, peak=peak)


def module_body(tree, module):
    """Walk direct module children only. Never select a function by suffix."""
    for part in module.split("::") if module else ():
        choices = [child for child in tree.named_children
                   if child.type == "mod_item" and node_name(child) == part]
        if len(choices) != 1 or not choices[0].child_by_field_name("body"):
            raise ValueError("Missing or ambiguous expanded module: " + module)
        tree = choices[0].child_by_field_name("body")
    return tree


def outside_tokens(data, functions, module=None):
    """Compare nontrivia Rust tokens outside explicitly scoped module functions."""
    tree, _ = rust_tree(data)
    if tree.has_error:
        raise ValueError("Unsupported expansion syntax")
    found = set()
    skip = set()
    for node in module_body(tree, module).named_children:
        if node.type != "function_item":
            continue
        name = node_name(node)
        if name not in functions:
            continue
        if name in found:
            raise ValueError("Ambiguous expanded function")
        found.add(name)
        skip.add(node.id)
        previous = node.prev_named_sibling
        if previous and previous.type == "attribute_item" and previous.text == b"#[inline]":
            skip.add(previous.id)
    if found != set(functions):
        raise ValueError("Expanded scope ambiguous or inactive. Review manually.")
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.id in skip:
            yield ("replacement", b"") if node.child_by_field_name("name") and (
                node_name(node) == functions[0]) else ("helper", b"")
            continue
        if node.type in COMMENTS and not node.text.startswith(DOC_PREFIXES):
            continue
        if node.child_count and not node.type.endswith("_literal") and node.type != "token_tree":
            stack.extend(reversed(node.children))
        else:
            yield node.type, data[node.start_byte:node.end_byte]


def scope_hash(data, functions, module=None):
    result = hashlib.sha256()
    for kind, value in outside_tokens(data, functions, module):
        if kind != "helper":
            result.update(kind.encode() + b"\0" + len(value).to_bytes(8, "big") + value)
    return result.hexdigest()


def module_paths(module, count):
    if module is None:
        return [None] * count
    paths = module.split(",")
    if len(paths) not in (1, count) or any(
            not re.fullmatch(r"(?:r#)?[^\W\d]\w*", part)
            for path in paths for part in path.split("::")):
        raise ValueError("Supply one exact module or one per profile in capture order")
    return paths * count if len(paths) == 1 else paths


def focus_source(root, focus):
    name = focus["spec"].rsplit(":", 1)[0]
    data = (root / name).read_bytes()
    return data[focus["start"]:len(data)-focus["tail"]]


def check_views(reference, current, raw, baseline, module=None):
    old = {b["label"]: b for b in reference["rust_builds"]}
    paths = module_paths(module, len(current["rust_builds"]))
    changed = 0
    for pos, build in enumerate(current["rust_builds"], 1):
        label = build["label"]
        prior = old[label]
        name = f"{pos:02d}-{build['package']}/expanded.rs"
        before = (baseline / name).read_bytes()
        if fingerprint(before) != prior["artifacts"]["expanded.rs"]["sha256"]:
            raise ValueError("Baseline compiler view hash mismatch or profile order changed")
        if before == raw[name]:
            continue
        path = paths[pos - 1]
        if scope_hash(before, reference["focus"]["functions"], path) != scope_hash(
                raw[name], current["focus"]["functions"], path):
            raise ValueError("Expanded Rust changed outside the selected functions")
        changed += 1
    return changed


def input_rules(values, files, count):
    rules = {}
    for spec in values or ():
        name, _, flags = spec.rpartition("=")
        states = flags.split(",")
        generated = name.startswith("@generated/") and all(
            piece not in ("", ".", "..") for piece in name.split("/"))
        if (name in rules or (name not in files and not generated) or not name.endswith(".rs")
                or len(states) != count or set(states) - {"on", "off"}):
            raise ValueError("Use a measured Rust path once with on or off per profile")
        rules[name] = states
    return rules


def check_inputs(builds, rules):
    for path, expected in rules.items():
        if path.startswith("@generated/") and not any(
                path[1:] in b.get("artifacts", {}) for b in builds):
            raise ValueError("Unknown generated Rust artifact")
        actual = ["on" if path in build["inputs"] else "off" for build in builds]
        if actual != expected:
            raise ValueError(f"{path} expected {expected}, compiler reported {actual}. "
                             "Review resolved features and conditional modules.")


def source_summary(builds, name):
    groups = [set(b["inputs"]) for b in builds]
    lines = ["Compiler Rust inputs in profile order. File membership does not establish item coverage."]
    for i, group in enumerate(groups, 1):
        external = len(builds[i-1].get("external_hashes", {}))
        generated = sum(key.startswith("@generated/") and key[1:] in builds[i-1]["artifacts"]
                        for key in group)
        lines.append(f"Profile {i}: {len(group)} inputs. {len(group)-external-generated} workspace, "
                     f"{generated} generated, {external} external. Focus file " +
                     ("present." if name in group else "absent."))
        for key in sorted(group):
            if key.startswith("@generated/") and key[1:] in builds[i-1]["artifacts"]:
                lines.append(f"Generated input {key} · SHA256 " + builds[i-1]["artifacts"][key[1:]]["sha256"])
            if key in builds[i-1].get("external_hashes", {}):
                lines.append(f"External input {key} · SHA256 " + builds[i-1]["external_hashes"][key])
    for path in sorted(set.union(*groups) - set.intersection(*groups)):
        selected = [str(i) for i, group in enumerate(groups, 1) if path in group]
        lines.append(path + " in profiles " + ", ".join(selected))
    return lines


def warning_review(before, after):
    """Compare Cargo log headings only. Full diagnostics remain in both logs."""
    from collections import Counter
    def headings(log):
        return Counter(line for line in log.splitlines() if line.startswith(("warning:", "warning[")))
    old, new = headings(before), headings(after)
    lines = ["Cargo warning headings (before → after). Review locations in logs."]
    for heading in sorted(old.keys() | new.keys()):
        lines.append(f"{old[heading]} → {new[heading]} {heading}")
    return "\n".join(lines) if len(lines) > 1 else "No Cargo warning headings in test logs."


def summary(before, after):
    focus = after["focus"]
    name = focus["spec"].rsplit(":", 1)[0]
    rows = [r for f in after["files"].values() for r in f.get("calls", [])]
    old, new = before["files"][name], after["files"][name]
    lines = [
        f"Scope {focus['spec']} · {len(after['files'])} measured files. Other measured files unchanged.",
        "Signature and surrounding source matched. Source-v1 counts nested callables separately.",
        f"Peak lines, nesting and complexity {before['focus']['peak']} → {focus['peak']}",
        f"File change {new['size']-old['size']:+} bytes, {new['lines']-old['lines']:+} lines.",
        f"{sum(n>40 or d>3 or c>8 for _,_,n,d,c in rows)} over-limit callables. "
        f"{len(after['duplicates'])} duplicate candidates. Review unresolved findings.",
    ]
    for build in after["rust_builds"]:
        row = build["artifacts"]["expanded.rs"]
        lines.append(f"{build['package']} · resolved {build['features']} · {len(row['calls'])} expanded "
                     f"callables · {len(row.get('derived_impls', []))} matching marked implementations.")
    if "inputs" in after["rust_builds"][0]:
        lines.append("Verified input membership and generated and external SHA256 values per profile.")
        lines.extend(source_summary(after["rust_builds"], name))
    for cmd, cases in after["native_tests"]:
        passed = sum(case[1] == "ok" for case in cases)
        lines.append(f"cargo test {cmd} · {passed} passed, {len(cases)-passed} ignored. Names and statuses matched.")
    if "view_module" in after:
        lines.append("Expanded module for changed views: " + after["view_module"])
    if "checked_views" in after:
        lines.append(f"{after['checked_views']} changed expansions. Outside tokens matched after "
                     "excluding whitespace, ordinary comments and scoped functions with inline markers.")
    lines.append("Review semantics and rule conflicts separately. Other targets and feature selections remain unverified.")
    for path, row in after["files"].items():
        if "test_module" in row:
            lines.append(f"Test module {path} from {row['test_module']} · verify shared uses")
    return "\n".join(lines)


def capture_paths(args):
    root = args.project.resolve(strict=True)
    create = getattr(args, "scan", False)
    path = args.snapshot.resolve(strict=not create)
    if create and path.exists():
        raise ValueError("Choose a fresh snapshot for --scan")
    if getattr(args, "log", None) and args.log.resolve() == path:
        raise ValueError("Keep the test log separate from the snapshot")
    if path.is_relative_to(root) or args.snapshot.is_symlink():
        raise ValueError("Keep the snapshot outside the source tree")
    if args.save and (args.save.exists() or args.save.resolve().is_relative_to(root)):
        raise ValueError("Choose a new external output directory")
    if getattr(args, "reuse_target", False):
        target = Path(os.environ.get("CARGO_TARGET_DIR", ""))
        if not target.is_absolute() or target.is_symlink() or not target.is_dir():
            raise ValueError("Set an absolute external CARGO_TARGET_DIR from a trusted test run")
        target = target.resolve()
        if target.is_relative_to(root) or root.is_relative_to(target) or path.is_relative_to(target):
            raise ValueError("Keep source, snapshot and Cargo target separate")
        prepared = (target / "CACHEDIR.TAG").is_file() or (target / ".rustc_info.json").is_file()
        if not prepared and any(target.iterdir()):
            raise ValueError("Expected an empty or prepared Cargo target directory")
        cache = target / "clean-code-docs-expansion"
        if cache.is_symlink():
            raise ValueError("Unexpected symlink in expansion cache")
        args.target_dir = cache
    return root, create, path


def prepare_focus(args, root, snapshot, create):
    if getattr(args, "against", None):
        if not create or not args.test_scopes:
            raise ValueError("Reference checks require --scan and native test scopes")
        args.reference = reviewed_rows(args.against)
    prior = getattr(args, "reference", None)
    spec = getattr(args, "focus", None) or (prior or {}).get("focus", {}).get("spec")
    if spec:
        if not create or (prior and not prior.get("focus")):
            raise ValueError("Use --focus with fresh scans beginning at the baseline")
        focus = snapshot["focus"] = focus_region(root, snapshot, spec, prior)
        prefix = focus["prefix"]
        if prefix is not None:
            print(f"{prefix} attached lines count toward 40. At most {max(0, 40-prefix)} "
                  "lines remain including the declaration and closing brace.")
        print("Focused rows", focus["rows"], "peaks", focus["peak"])
    if getattr(args, "require_edit", False):
        if not prior or not spec:
            raise ValueError("--require-edit needs a focused --against run")
        name = spec.rsplit(":", 1)[0]
        if prior["files"][name]["sha256"] == snapshot["files"][name]["sha256"]:
            raise ValueError("No source edit detected. Check replacement errors before running Cargo.")
    if getattr(args, "show_focus", False) or getattr(args, "number_focus", False):
        if not spec:
            raise ValueError("--show-focus requires a focused scan")
        display_focus(args, root, spec, snapshot["focus"])
    return prior, spec


def display_focus(args, root, spec, focus):
    print(f"Replace only bytes starting at {focus['start']}, leaving {focus['tail']} trailing bytes.")
    print("Keep docs and attributes frozen. For private implementation notes use ordinary // comments.")
    print("Extract contiguous private functions. The only supported helper attribute is #[inline].")
    if focus["prefix"]:
        src = root / spec.rsplit(":", 1)[0]
        prefix = src.read_bytes()[:focus["start"]].rstrip().splitlines()[-focus["prefix"]:]
        if any(re.match(rb"\s*#\s*\[\s*cfg(?:_attr)?\b", line) for line in prefix):
            print("Conditional declaration. Prefer a nested helper to inherit the gate. "
                  "Check inactive builds for unused helpers.")
    source = focus_source(root, focus)
    tree, _ = rust_tree(source)
    for item in tree.named_children:
        if item.type != "function_item" or node_name(item) != focus["functions"][0]:
            continue
        params = item.child_by_field_name("parameters")
        bindings = [n.child_by_field_name("pattern").text.decode() for n in params.named_children
                    if n.type == "parameter" and any(c.type == "mutable_specifier" for c in n.named_children)]
        if bindings:
            print("Frozen mutable bindings:", ", ".join(bindings),
                  "Keep mut. If moving mutations to helpers, consider &mut references to the local bindings.")
    if getattr(args, "number_focus", False):
        print("Use replace.py --copy-lines with @copy FIRST-LAST alone at column one for unchanged lines.")
        for number, line in enumerate(source.decode().split("\n"), 1):
            print(f"{number:3} | {line}")
    else:
        print(source.decode())


def capture_options(args, root, path, prior, spec, snapshot):
    views = getattr(args, "check_views", None)
    module = getattr(args, "view_module", None)
    if module is not None and (not views or not module or any(not p for p in module.split("::"))):
        raise ValueError("Use --view-module with --check-views and a crate-relative module path")
    if views and not (prior and spec and args.profile and views.is_dir()):
        raise ValueError("Use --check-views with a focused baseline, --against and matching profiles")
    if views:
        module_paths(module, len(args.profile))
        region, _ = rust_tree(focus_source(root, snapshot["focus"]))
        if any(n.type in COMMENTS and n.text.startswith(DOC_PREFIXES) for n in region.named_children):
            raise ValueError("New doc comments affect checked views. Review documentation manually "
                             "or use ordinary comments for private implementation notes.")
    report = getattr(args, "report", None)
    original_log = None
    if report:
        if not prior or not spec or not args.note or not args.note.strip():
            raise ValueError("Report requires a focused reference and manual --note")
        if (report.exists() or report.is_symlink() or report.resolve().is_relative_to(root)
                or report.resolve() in (path, args.log.resolve())):
            raise ValueError("Choose a new separate external report")
        original_log = args.against.with_suffix(".log")
        if suites(original_log.read_text()) != prior["native_tests"]:
            raise ValueError("Baseline log differs from recorded tests")
    return views, module, report, original_log


def check_activity(spec, builds, prior):
    source = spec.rsplit(":", 1)[0]
    if not any(source in b["inputs"] for b in builds):
        raise ValueError("Focused source absent from all selected library profiles")
    if prior:
        for build, old in zip(builds, prior["rust_builds"]):
            if source not in build["inputs"] and build["artifacts"] != old["artifacts"]:
                raise ValueError("Expansion changed while focused source was inactive")


def capture_inputs(args, root, snapshot, create, prior, spec):
    mapped = getattr(args, "source_map", False)
    if mapped and not (args.profile and create and args.save):
        raise ValueError("--source-map requires a fresh --scan with --profile and --save")
    if prior and any(("inputs" in b) != mapped for b in prior["rust_builds"]):
        raise ValueError("Use the same source mapping option on both captures")
    expected = getattr(args, "expect_input", None)
    external = getattr(args, "external_rust", None)
    if external and not mapped:
        raise ValueError("--external-rust requires --source-map")
    if expected and not mapped:
        raise ValueError("--expect-input requires --source-map")
    if not mapped:
        return batch(root, args, snapshot), mapped
    allowed = external_files(external, root, getattr(args, "target_dir", None))
    args.external_inputs = allowed
    if prior:
        old = {k: v for b in prior["rust_builds"] for k, v in b.get("external_hashes", {}).items()}
        if old != {k: v[1] for k, v in allowed.items()}:
            raise ValueError("External Rust files changed since baseline")
    rules = input_rules(expected, snapshot["files"].keys() | allowed.keys(), len(args.profile))
    if prior and rules and rules != prior.get("input_rules", {}):
        raise ValueError("Source expectations changed after baseline")
    if prior:
        rules = prior.get("input_rules", {})
    files = batch(root, args, snapshot)
    if external_files(getattr(args, "external_rust", None), root, getattr(args, "target_dir", None)) != allowed:
        raise ValueError("External Rust inputs changed during capture")
    used = {k for b in snapshot["rust_builds"] for k in b["external_hashes"]}
    if used != allowed.keys():
        raise ValueError("Unused external Rust approval")
    check_inputs(snapshot["rust_builds"], rules)
    snapshot["input_rules"] = rules
    if spec:
        check_activity(spec, snapshot["rust_builds"], prior)
    return files, mapped


def capture(args):
    root, create, path = capture_paths(args)
    original = None if create else path.read_bytes()
    snapshot = scan(root) if create else json.loads(original)
    if not create:
        verify(root, snapshot)
    start = len(snapshot.get("rust_builds", []))
    prior, spec = prepare_focus(args, root, snapshot, create)
    views, module, report, original_log = capture_options(args, root, path, prior, spec, snapshot)
    files, mapped = capture_inputs(args, root, snapshot, create, prior, spec)
    if snapshot.get("rust_builds") and not start:
        snapshot.update(engine=engine(), build_digest=evidence_digest(snapshot))
    if getattr(args, "against", None):
        checks = compare_builds(args.reference["rust_builds"], snapshot["rust_builds"])
        snapshot["refactor_checks"] = checks
        if views:
            snapshot["checked_views"] = check_views(prior, snapshot, files, views, module)
            if module:
                snapshot["view_module"] = module
        if spec:
            snapshot["summary"] = summary(prior, snapshot)
            if report:
                snapshot["summary"] += "\n" + warning_review(original_log.read_text(), args.log.read_text())
            print(snapshot["summary"])
        else:
            for check in checks:
                print(*check)
    save_capture(args, root, snapshot, path, original, files)
    if report:
        save_report(report, prior, snapshot, args.note, [original_log, args.log])
    print_capture(snapshot, mapped, spec, start)


def save_capture(args, root, snapshot, path, original, files):
    create = original is None
    verify(root, snapshot)
    if not create and path.read_bytes() != original:
        raise ValueError("Snapshot modified during capture")
    if args.save:
        for name, data in files.items():
            dest = args.save / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        out = Path(tmp) / "snapshot.json"
        out.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        if create:
            os.link(out, path)
        else:
            out.replace(path)


def print_capture(snapshot, mapped, spec, start):
    if snapshot.get("summary"):
        return
    if mapped and spec:
        for line in source_summary(snapshot["rust_builds"], spec.rsplit(":", 1)[0]):
            print(line)
        for command, cases in snapshot.get("native_tests", []):
            print(command, len(cases), "named cases")
    for build in snapshot["rust_builds"][start:]:
        print(build["label"])
        for name, row in build["artifacts"].items():
            print(name, len(row["calls"]), "callables", row["declarations"])
            if "harness_tests" in row:
                print(len(row["harness_tests"]), "compiler test registrations, separate from direct attributes")
            if not mapped and len(row["trait_impls"]) <= 30:
                print(row["trait_impls"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    capture(inputs())
