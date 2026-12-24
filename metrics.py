"""Local source measurements. No imports from the project being inspected."""

import ast
import re
from collections import Counter, deque
from difflib import SequenceMatcher
from functools import cache

BLOCKS = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Match, ast.comprehension)
CONTEXTS = (ast.With, ast.AsyncWith, ast.Try, getattr(ast, "TryStar", ast.Try))


def _control(item, depth, score):
    if isinstance(item, BLOCKS):
        depth += 1
        score[4] += 1
    elif isinstance(item, CONTEXTS):
        depth += 1
    elif isinstance(item, ast.ExceptHandler):
        score[4] += 1
    if isinstance(item, ast.Match):
        score[4] += len(item.cases) - 2 + sum(c.guard is not None for c in item.cases)
    elif isinstance(item, ast.BoolOp):
        score[4] += len(item.values) - 1
    elif isinstance(item, ast.comprehension):
        score[4] += len(item.ifs)
    score[3] = max(score[3], depth + len(getattr(item, "generators", ())))
    return depth


def _callable(item):
    decorators = getattr(item, "decorator_list", [])
    first = decorators[0].lineno if decorators else item.lineno
    body = {item.body} if isinstance(item, ast.Lambda) else set(item.body)
    return [getattr(item, "name", "lambda"), first, item.end_lineno - first + 1, 0, 1], body


def python_calls(data):
    tree = ast.parse(data) if not isinstance(data, ast.AST) else data
    functions = (ast.Lambda, ast.AsyncFunctionDef, ast.FunctionDef)

    rows = []
    todo = deque([(tree, None, 0)])
    while todo:
        item, score, depth = todo.popleft()
        if isinstance(item, functions):
            own, body = _callable(item)
            rows.append(own)
            todo.extend(
                (child, own if child in body else None, 0) for child in ast.iter_child_nodes(item)
            )
            continue
        if score is not None:
            depth = _control(item, depth, score)
        for child in ast.iter_child_nodes(item):
            if type(child) not in (ast.Name, ast.Constant) and child._fields:
                todo.append((child, score, depth))
    yield from rows


@cache
def grammar():
    import tree_sitter as ts
    import tree_sitter_rust as rust

    return ts.Parser(ts.Language(rust.language()))


def attributes(node):
    prev = node.prev_named_sibling
    while prev and prev.type in ("attribute_item", "block_comment", "line_comment"):
        if prev.type == "attribute_item" or prev.text.startswith((b"///", b"/**")):
            yield prev
        prev = prev.prev_named_sibling


def _rust_decisions(node):
    tag = node.type
    paths = 0
    if tag == "match_arm":
        paths += int(node.prev_named_sibling is not None) + int(
            node.child_by_field_name("pattern").child_by_field_name("condition") is not None
        )
    if tag == "let_chain":
        paths += sum(x.type == "&&" for x in node.children)
    if tag == "binary_expression":
        paths += int(node.child_by_field_name("operator").text in (b"&&", b"||"))
    return paths


def rust_score(body):
    stack = [(body, 0)]
    peak, paths = 0, 1
    while stack:
        node, level = stack.pop()
        tag = node.type
        if tag in ("function_item", "closure_expression"):
            continue
        if tag in (
            "if_expression",
            "for_expression",
            "while_expression",
            "loop_expression",
            "match_expression",
        ):
            level += int(node.parent.type != "else_clause")
            paths += int(tag not in ("loop_expression", "match_expression"))
        if tag == "let_declaration" and node.child_by_field_name("alternative"):
            level += 1
            paths += 1
        paths += _rust_decisions(node)
        peak = max(peak, level)
        stack.extend((child, level) for child in node.named_children)
    return peak, paths


def _rust_modules(root):
    modules = []
    for item in root.named_children:
        if item.type != "mod_item" or not item.text.endswith(b";"):
            continue
        attrs = [re.sub(rb"\s+", b"", a.text) for a in attributes(item) if a.type == "attribute_item"]
        modules.append((item.child_by_field_name("name").text.decode(), attrs == [b"#[cfg(test)]"]))
    return modules


def rust_source(data, root=None):
    root = root or grammar().parse(data).root_node
    if root.has_error:
        raise ValueError("Rust syntax requires manual review")
    stack, calls, notes = [root], [], []
    while stack:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        if node.type.startswith(("macro_", "attribute_item")):
            notes.append(f"{node.type} at line {node.start_point.row + 1}")
        if node.type not in ("function_item", "closure_expression"):
            continue
        name = node.child_by_field_name("name")
        start = min(attributes(node), key=lambda a: a.start_byte, default=node)
        body = node.child_by_field_name("body")
        score = (0, 1) if body.type == "closure_expression" else rust_score(body)
        calls.append(
            [
                name.text.decode() if name else "closure",
                start.start_point.row + 1,
                node.end_point.row - start.start_point.row + 1,
                *score,
            ]
        )
    return {"calls": calls, "review": notes, "_modules": _rust_modules(root)}


def describe(extension, data):
    if extension == ".py":
        return {"calls": list(python_calls(data))}
    if extension == ".rs":
        return rust_source(data)
    if extension in (".md", ".rst"):
        plain = re.sub(r"\]\([^\n]*?\)", "]", data.decode())
        parts = re.split(r"\n\s*\n|[|]|(?<=[.!?])\s+|\n(?=[#*-] )", plain)
        return {
            "words": [
                len(re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", p))
                for p in parts
                if re.search(r"[^\W\d_]", p)
            ]
        }
    return {}


DUPLICATE_THRESHOLD = 0.8


def can_exceed(matches, total):
    """Even a perfect alignment cannot score above twice the available overlap divided by total length."""
    return total > 0 and 2 * matches / total > DUPLICATE_THRESHOLD


def similarity(a, b):
    if type(a) != type(b):
        return 0
    size = len(a) + len(b)
    if not size:
        return 1
    if not can_exceed(min(len(a), len(b)), size):
        return 0
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    if long[: len(short)] == short or long[-len(short) :] == short:
        return 2 * len(short) / size
    return max(SequenceMatcher(a=x, b=y, autojunk=False).ratio() for x, y in ((a, b), (b, a)))


def _overlap(seq, index, path):
    hits = Counter()
    for token, count in Counter(seq).items():
        bucket = index.setdefault(token, [])
        for previous, frequency in bucket:
            hits[previous] += min(frequency, count)
        bucket.append((path, count))
    return hits


def pairs(contents):
    # Accumulate a multiset upper bound for only the current document.
    index, seen, empty = {}, {}, []
    for path, data in contents.items():
        try:
            seq = data.decode().splitlines()
        except UnicodeDecodeError:
            seq = data
        if not seq:
            for previous in empty:
                yield [*sorted((previous, path)), 1.0, contents[previous] == data]
            empty.append(path)
            continue
        hits = _overlap(seq, index, path)
        for previous, overlap in hits.items():
            other = seen[previous]
            if not can_exceed(overlap, len(other) + len(seq)):
                continue
            exact = contents[previous] == data
            score = 1.0 if exact else similarity(other, seq)
            if score > DUPLICATE_THRESHOLD:
                yield [*sorted((previous, path)), score, exact]
        seen[path] = seq
