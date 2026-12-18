"""Preview or explicitly apply a guarded extraction from a trusted instance method."""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from python_focus import digest, locate, scope


def arguments(item):
    args = item.args
    if any((args.defaults, args.posonlyargs, args.kwonlyargs, args.vararg, args.kwarg)):
        raise ValueError("Only plain positional parameters are supported")
    names = [a.arg for a in args.args]
    if names[:1] != ["self"]:
        raise ValueError("Expected an instance method")
    annotations = [arg.annotation for arg in args.args] + [item.returns]
    if any(a is not None and not isinstance(a, ast.Name) for a in annotations):
        raise ValueError("Review complex annotations manually")
    return ", ".join(names[1:])


def branch_of(item):
    if not isinstance(item, ast.FunctionDef) or item.decorator_list:
        raise ValueError("Choose an undecorated synchronous method")
    body = item.body[int(ast.get_docstring(item, clean=False) is not None):]
    if not body or not isinstance(body[0], ast.If):
        raise ValueError("Expected a leading if statement")
    branch = body[0]
    if not isinstance(branch.body[-1], ast.Return):
        raise ValueError("The branch must end in return")
    unsafe = (ast.Yield, ast.YieldFrom, ast.Nonlocal, ast.Global, ast.NamedExpr)
    if any(isinstance(n, unsafe) for n in ast.walk(item)):
        raise ValueError("Review scope-sensitive constructs manually")
    return branch


def draft(data, fn, helper):
    if "." not in fn or not re.fullmatch(r"_[A-Za-z][A-Za-z0-9_]*", helper):
        raise ValueError("Choose a class method and a private helper name")
    nodes, index = locate(data, fn)
    item = nodes[index]
    branch = branch_of(item)
    params = arguments(item)
    source = data.decode()
    lines = source.splitlines(keepends=True)
    header = lines[item.lineno-1]
    if not header.rstrip().endswith(":") or not lines[branch.lineno-1].rstrip().endswith(":"):
        raise ValueError("Use one-line headers")
    if re.search(r"\b" + helper + r"\b", source):
        raise ValueError("Helper name already present")
    indent = " " * item.col_offset
    if not header.startswith(indent+"def "+item.name+"("):
        raise ValueError("Use ordinary space indentation")
    newline = header[len(header.rstrip("\r\n")):]
    start, stop = branch.lineno, branch.body[-1].end_lineno
    moved = [row.removeprefix("    ") for row in lines[start:stop]]
    signature = header.replace("def "+item.name+"(", "def "+helper+"(", 1)
    call = " " * branch.body[0].col_offset + f"return self.{helper}({params})" + newline
    end = item.end_lineno
    extra = newline + signature + "".join(moved).rstrip("\r\n")
    original = lines[:start] + [call] + lines[stop:end]
    changed = ("".join(original).rstrip("\r\n") + newline + extra +
               lines[end-1][len(lines[end-1].rstrip("\r\n")):] + "".join(lines[end:])).encode()
    validate(data, changed, fn, helper, branch)
    return changed


def validate(data, changed, fn, helper, branch):
    scope(changed, fn, scope(data, fn)[0])
    nodes, index = locate(changed, fn)
    moved = nodes[index+1]
    if moved.name != helper or list(map(ast.dump, moved.body)) != list(map(ast.dump, branch.body)):
        raise ValueError("Moved statements changed")
    updated = branch_of(nodes[index])
    if len(updated.body) != 1:
        raise ValueError("Unexpected statements")
    updated.body = branch.body
    old, position = locate(data, fn)
    if ast.dump(nodes[index]) != ast.dump(old[position]):
        raise ValueError("Unrelated statements changed")
    compile(changed, "<draft>", "exec")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("helper")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    before = json.loads(Path("before.json").read_bytes())
    name, fn = before["focus"]["spec"].rsplit(":", 1)
    root = args.project.resolve(strict=True)
    path = root/name
    info = path.lstat()
    if str(root) != before["runtime"][0] or not path.resolve().is_relative_to(root):
        parser.error("Use the original project")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        parser.error("Expected a single regular file")
    data = path.read_bytes()
    if digest(data) != before["files"][name]["sha256"]:
        parser.error("Source changed")
    new = draft(data, fn, args.helper)
    if not args.write:
        import difflib
        print("".join(difflib.unified_diff(data.decode().splitlines(True), new.decode().splitlines(True))))
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        out = Path(tmp)/"draft"
        out.write_bytes(new)
        os.chmod(out, stat.S_IMODE(info.st_mode))
        if path.lstat().st_ino != info.st_ino or path.read_bytes() != data:
            parser.error("Concurrent edit")
        out.replace(path)


if __name__ == "__main__":
    main()
