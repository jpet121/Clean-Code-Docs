"""Preview or apply extraction of a returning instance-method branch."""

import argparse
import ast
import json
import keyword
from pathlib import Path

from measure import digest
from python_focus import locate, scope


def _binding(node):
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
        return node.id
    if isinstance(node, ast.alias):
        return node.asname or node.name.split(".")[0]
    return getattr(node, "name", None)


def _check_helper(tree, helper):
    if not helper.isidentifier() or not helper.startswith("_") or keyword.iskeyword(helper):
        raise ValueError("Choose a private name")
    if any(_binding(n) == helper for n in ast.walk(tree)):
        raise ValueError("Duplicate helper name")


def _method(tree, name, helper):
    method = locate(tree, name)
    _check_helper(tree, helper)
    args = method.args
    unsupported = (
        method.decorator_list,
        args.defaults,
        args.kwonlyargs,
        args.vararg,
        args.kwarg,
        args.posonlyargs,
    )
    if "." not in name or not args.args or any(unsupported):
        raise ValueError("Unsupported declaration")
    params = [a.arg for a in args.args]
    return method, params


def _returning_branch(method):
    body = method.body[int(ast.get_docstring(method) is not None) :]
    branch = body[0] if body else None
    if not isinstance(branch, ast.If) or not isinstance(branch.body[-1], ast.Return):
        raise ValueError("Expected a returning branch")  # noqa: TRY004
    if any(
        isinstance(n, (ast.Yield, ast.YieldFrom, ast.NamedExpr, ast.Await, ast.Nonlocal))
        for n in ast.walk(branch)
    ):
        raise ValueError("Unsupported control flow")
    return branch


def draft(source, name, helper):
    method, params = _method(ast.parse(source), name, helper)
    branch = _returning_branch(method)
    lines = source.splitlines(True)
    start, end = branch.lineno, branch.body[-1].end_lineno
    if start >= end or method.col_offset == 0:
        raise ValueError("Expected a multi-line method")
    newline = b"\r\n" if b"\r\n" in source else b"\n"
    moved = lines[start:end]
    pad = b" " * method.col_offset
    call = f"return {params[0]}.{helper}({', '.join(params[1:])})".encode()
    decl = f"def {helper}({', '.join(params)}):".encode()
    body = b"".join(l[4:] if l.startswith(b"    ") else l for l in moved)
    lines[start:end] = [b" " * branch.body[0].col_offset + call + newline]
    lines.insert(method.lineno - 1, pad + decl + newline + body.rstrip(b"\r\n") + newline)
    result = b"".join(lines)
    changed = ast.parse(result)
    new = locate(changed, name.rsplit(".", 1)[0] + "." + helper)
    if list(map(ast.dump, branch.body)) != list(map(ast.dump, new.body)):
        raise ValueError("Changed statements")
    scope(result, name, scope(source, name)[0])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("helper")
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    old = json.loads(Path("before.json").read_bytes())
    filename, fn = old["focus"].rsplit(":", 1)
    path = args.project / filename
    source = path.read_bytes()
    if (
        path.is_symlink()
        or not path.resolve().is_relative_to(args.project.resolve())
        or digest(source) != old["files"][filename]["sha256"]
    ):
        cli.error("Check the original source")
    result = draft(source, fn, args.helper)
    if args.write:
        path.write_bytes(result)
    else:
        print(result.decode())
