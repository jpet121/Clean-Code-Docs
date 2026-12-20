"""Optional offline measurements for small, reviewed source trees. See SKILL.md."""
import ast
from collections import Counter, deque
import hashlib
from array import array
import itertools
import json
import re
import sys
import stat
from difflib import Match, SequenceMatcher
from html import escape
from pathlib import Path

CATEGORIES = ("code", "tests", "docs", "other")
EXCLUDE = {".git", "target", ".venv", "venv", "__pycache__", "node_modules"}
ARCHIVES = {".zip", ".tar", ".gz", ".xz", ".bz2", ".7z"}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
BRANCHES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While)
CONTEXTS = (ast.With, ast.AsyncWith, ast.Try, ast.Match)
WORDS = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")


def control_cost(node):
    depth = int(isinstance(node, BRANCHES + CONTEXTS) or type(node).__name__ == "TryStar")
    count = int(isinstance(node, BRANCHES + (ast.ExceptHandler,)))
    if isinstance(node, ast.BoolOp):
        count += len(node.values) - 1
    if isinstance(node, ast.Match):
        count += max(0, len(node.cases) - 1) + sum(c.guard is not None for c in node.cases)
    if hasattr(node, "generators"):
        depth = len(node.generators)
        count += sum(1 + len(g.ifs) for g in node.generators)
    return depth, count


def controls(node):
    """Return maximum control depth and additional decisions, excluding nested defs."""
    if isinstance(node, FUNCTIONS):
        return 0, 0
    depth, count = control_cost(node)
    children = [controls(child) for child in ast.iter_child_nodes(node)]
    return depth + max((d for d, _ in children), default=0), count + sum(c for _, c in children)


# Parsed nodes have concrete AST types. Only these nodes change body metrics.
CONTROL_NODES = frozenset(BRANCHES + CONTEXTS + (
    ast.ExceptHandler, ast.BoolOp, ast.ListComp, ast.SetComp, ast.DictComp,
    ast.GeneratorExp, getattr(ast, "TryStar", ast.Try),
))


def python_rows(data):
    """Preserve ast.walk order while accumulating metrics for each function body."""
    rows = []
    pending = deque([(ast.parse(data), None, 0)])
    while pending:
        node, row, depth = pending.popleft()
        if isinstance(node, FUNCTIONS):
            first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            row = [getattr(node, "name", "lambda"), first, node.end_lineno - first + 1, 0, 1]
            rows.append(row)
            # Defaults, annotations and decorators may contain separate lambdas.
            for field, value in ast.iter_fields(node):
                owner = row if field == "body" else None
                for child in value if isinstance(value, list) else (value,):
                    if isinstance(child, ast.AST):
                        pending.append((child, owner, 0))
            continue
        if row is not None and type(node) in CONTROL_NODES:
            extra, decisions = control_cost(node)
            depth += extra
            if depth > row[3]:
                row[3] = depth
            row[4] += decisions
        for child in ast.iter_child_nodes(node):
            if type(child) in (ast.Name, ast.Constant) or not child._fields:
                continue
            pending.append((child, row, depth))
    yield from rows


RUST_CALLS = {"function_item", "closure_expression"}
RUST_TESTS = {"if_expression", "while_expression", "for_expression"}
RUST_COMMENTS = {"line_comment", "block_comment"}


def rust_parser():
    """Load the optional grammar only when measuring Rust."""
    from tree_sitter import Language, Parser
    import tree_sitter_rust

    return Parser(Language(tree_sitter_rust.language()))


def rust_start(node):
    """Attach outer attributes and outer doc comments, including gaps between them."""
    first = node.start_point.row + 1
    sibling = node.prev_named_sibling
    while sibling is not None:
        if sibling.type == "attribute_item" or sibling.child_by_field_name("outer"):
            first = sibling.start_point.row + 1
        elif sibling.type not in RUST_COMMENTS:
            break
        sibling = sibling.prev_named_sibling
    return first


def rust_step(node):
    kind = node.type
    if kind == "let_declaration" and node.child_by_field_name("alternative"):
        return 1, 1
    if kind in RUST_TESTS:
        # An else-if chain shares a level. An explicit else block nests normally.
        return int(node.parent.type != "else_clause"), 1
    if kind == "match_block":
        arms = sum(child.type == "match_arm" for child in node.named_children)
        return 0, max(0, arms - 1)
    if kind == "match_pattern":
        return 0, int(node.child_by_field_name("condition") is not None)
    if kind in ("binary_expression", "let_chain"):
        return 0, sum(child.type in ("&&", "||") for child in node.children)
    return int(kind in ("match_expression", "loop_expression")), 0


def rust_controls(body):
    peak, complexity = 0, 1
    stack = [(body, 0)]
    while stack:
        node, level = stack.pop()
        if node.type in RUST_CALLS or node.type in ("macro_invocation", "macro_definition"):
            continue
        extra, decisions = rust_step(node)
        level += extra
        peak = max(peak, level)
        complexity += decisions
        for child in node.named_children:
            if child.named_child_count:
                stack.append((child, level))
    return peak, complexity


def macro_export(node):
    """Inspect registration attributes on Rust functions, never strings or templates."""
    prev = node.prev_named_sibling
    while prev and prev.type in ("attribute_item", "line_comment", "block_comment"):
        if prev.type == "attribute_item":
            attr = prev.named_children[0]
            kind = attr.named_children[0].text.decode() if attr.named_children else ""
            if kind in ("proc_macro", "proc_macro_attribute", "proc_macro_derive"):
                function = node.child_by_field_name("name").text.decode()
                export = function
                if kind == "proc_macro_derive":
                    tokens = attr.child_by_field_name("arguments")
                    if not tokens:
                        return None
                    export = next((c.text.decode() for c in tokens.named_children
                                   if c.type == "identifier"), None)
                return dict(kind=kind, name=export, function=function, line=node.start_point.row + 1)
        prev = prev.prev_named_sibling
    return None


def rust_rows(root, exports=None):
    rows, review = [], []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in ("macro_invocation", "macro_definition"):
            review.append(f"{node.type} at line {node.start_point.row + 1}")
            continue
        if exports is not None and node.type == "function_item":
            entry = macro_export(node)
            if entry:
                exports.append(entry)
        if node.type in RUST_CALLS:
            name = node.child_by_field_name("name")
            label = name.text.decode() if name else "closure"
            start = rust_start(node)
            length = node.end_point.row + 2 - start
            depth, cc = rust_controls(node.child_by_field_name("body"))
            rows.append([label, start, length, depth, cc])
        if node.named_child_count:
            stack.extend(reversed(node.named_children))
    return rows, review


def rust_tree(data):
    """Reparse only the grammar's missing tuple element in a unit-type where predicate."""
    parser = rust_parser()
    root = parser.parse(data).root_node
    if not root.has_error:
        return root, []
    buf, lines, stack = bytearray(data), [], [root]
    while stack:
        n = stack.pop()
        if n.is_error or n.is_missing:
            parent = n.parent
            if not (n.is_missing and n.type == "type_identifier" and parent.type == "tuple_type"
                    and parent.text == b"()" and parent.parent.type == "where_predicate"
                    and parent.parent.child_by_field_name("left") == parent):
                return root, []
            buf[parent.start_byte:parent.end_byte] = b"TT"
            lines.append(parent.start_point.row + 1)
        else:
            stack.extend(child for child in n.named_children if child.has_error)
    if not lines:
        return root, []
    return parser.parse(bytes(buf)).root_node, sorted(lines)


def legacy_try_metrics(data, root):
    """Recover only legacy try! macro sites in the source inventory, never in edits."""
    stack, sites = [root], {}
    while stack:
        node = stack.pop()
        if node.is_error or node.is_missing:
            if node.text != b"try!" or data[node.end_byte:node.end_byte + 1] != b"(":
                return None
            sites[node.start_byte] = node.start_point.row + 1
        else:
            stack.extend(c for c in node.children if c.has_error)
    if not sites:
        return None
    buf = bytearray(data)
    for start in sites:
        buf[start:start + 3] = b"tri"
    tree, units = rust_tree(bytes(buf))
    if tree.has_error:
        return None
    for start in sites:
        macro = tree.descendant_for_byte_range(start, start + 4)
        if macro.type != "macro_invocation" or macro.start_byte != start:
            return None
    result = rust_result(tree, units)
    result["rust_review"].append(f"Legacy try! normalized for inventory only at lines {sorted(sites.values())}. Check edition.")
    return result


def rust_metrics(data, *, modules=None):
    try:
        data.decode("utf-8")
        root, units = rust_tree(data)
    except (ImportError, OSError, TypeError, ValueError) as error:
        return {"rust_review": [f"Manual counts required: {error}"]}
    if modules is not None and b"mod" in data:
        modules.extend(module_declarations(root))
    if root.has_error:
        return legacy_try_metrics(data, root) or {"rust_review": ["Rust syntax error or unsupported syntax. Supply reviewed counts."]}
    return rust_result(root, units)


def rust_result(root, units):
    exports = []
    calls, review = rust_rows(root, exports)
    if units:
        review.append(f"Unit-type where predicates normalized only for parsing at lines {units}")
    return {"calls": calls, **({"macro_exports": exports} if exports else {}), "rust_review": review, "rust_profile": "source-v1"}


def prose(text):
    text = re.sub(r"\]\([^)\n]*\)", "]", text)
    units = re.split(r"\n\s*\n|\||\n(?=[#*-] )|(?<=[.!?])\s+", text)
    return [n for unit in units if (n := len(WORDS.findall(unit)))]


def category(path):
    if path.suffix in (".py", ".rs"):
        if path.name == "tests.py" or "tests" in path.parts or path.stem.startswith("test_") or path.stem.endswith("_test"):
            return "tests"
        return "code"
    return "docs" if path.suffix in (".md", ".rst") else "other"


def binary_run(a, b, alo, ahi, blo, bhi, save=None):
    """Find the longest common run, breaking ties by earliest a then b."""
    if max(ahi - alo, bhi - blo) <= 256:
        if alo < ahi and a.count(a[alo], alo, ahi) == ahi - alo:
            # Every possible match is a prefix of this uniform range.
            best = Match(alo, blo, 0)
            upper = min(ahi - alo, bhi - blo)
            while best.size < upper:
                size = (best.size + upper + 1) // 2
                j = b.find(a[alo:alo + size], blo, bhi)
                if j < 0:
                    upper = size - 1
                else:
                    best = Match(alo, j, size)
            return best
        # Only a strictly longer run can beat the earliest match.
        best = Match(alo, blo, 0)
        limit = ahi
        if ahi - alo >= 16:
            prefix = a[alo:alo + 8]
            repeat = a.find(prefix, alo + 1, ahi)
            if repeat >= 0 and a.startswith(a[repeat:ahi], alo):
                # Later suffixes also occur one period earlier.
                limit = repeat
        for i in range(alo, limit):
            if i + best.size >= ahi:
                break
            size = best.size + 1
            threshold = size + 7
            while i + size <= ahi:
                j = b.find(a[i:i + size], blo, bhi)
                if j < 0:
                    break
                best = Match(i, j, size)
                if size == threshold:
                    # Prefix matches are monotone for this starting offset.
                    upper = min(ahi - i, bhi - blo)
                    while best.size < upper:
                        probe = (best.size + upper + 1) // 2
                        j = b.find(a[i:i + probe], blo, bhi)
                        if j < 0:
                            upper = probe - 1
                        else:
                            best = Match(i, j, probe)
                    break
                size += 1
        return best
    if save is None and 2 * (ahi - alo) < bhi - blo:
        save = {}
    if save is not None and ahi - alo < bhi - blo:
        swapped = {}
        save[blo, bhi, alo, ahi] = binary_run(b, a, blo, bhi, alo, ahi, swapped)
        return swapped[alo, ahi, blo, bhi]
    edges, links, lengths, ends = [{}], [-1], [0], [blo - 1]
    last = 0
    for j in range(blo, bhi):
        value = b[j]
        state = len(edges)
        edges.append({})
        links.append(0)
        lengths.append(lengths[last] + 1)
        ends.append(j)
        edges[last][value] = state
        parent = links[last]
        last = state
        while parent >= 0 and value not in edges[parent]:
            edges[parent][value] = state
            parent = links[parent]
        if parent < 0:
            continue
        target = edges[parent][value]
        if lengths[parent] + 1 == lengths[target]:
            links[state] = target
            continue
        clone = len(edges)
        edges.append(edges[target].copy())
        links.append(links[target])
        lengths.append(lengths[parent] + 1)
        ends.append(ends[target])
        while parent >= 0 and edges[parent].get(value) == target:
            edges[parent][value] = clone
            parent = links[parent]
        links[state] = links[target] = clone

    if save is None:
        best = Match(alo, blo, 0)
        state = run = 0
        for i in range(alo, ahi):
            value = a[i]
            while state and value not in edges[state]:
                state = links[state]
                run = lengths[state]
            if value in edges[state]:
                state = edges[state][value]
                run += 1
                if run > best.size:
                    best = Match(i - run + 1, ends[state] - run + 1, run)
        return best

    best = Match(alo, blo, 0)
    reverse = Match(blo, alo, 0)
    state = run = 0
    for i in range(alo, ahi):
        value = a[i]
        while state and value not in edges[state]:
            state = links[state]
            run = lengths[state]
        if value in edges[state]:
            state = edges[state][value]
            run += 1
            if run > best.size:
                best = Match(i - run + 1, ends[state] - run + 1, run)
                reverse = Match(best.b, best.a, run)
            elif run == best.size and ends[state] - run + 1 < reverse.a:
                reverse = Match(ends[state] - run + 1, i - run + 1, run)
    save[blo, bhi, alo, ahi] = reverse
    return best


class BinaryMatcher(SequenceMatcher):
    """Match byte runs with the same earliest-start tie break as autojunk=False."""

    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        a, b = self.a, self.b
        ahi = len(a) if ahi is None else ahi
        bhi = len(b) if bhi is None else bhi
        saved = getattr(self, "saved", None)
        if saved and (alo, ahi, blo, bhi) in saved:
            return saved[alo, ahi, blo, bhi]
        return binary_run(a, b, alo, ahi, blo, bhi, getattr(self, "save", None))


class _BinaryRatio:
    """Sum disjoint matches without sorting or merging adjacent blocks."""
    find_longest_match = BinaryMatcher.find_longest_match

    def __init__(self, a, b):
        self.a, self.b = a, b

    def ratio(self):
        n, m = len(self.a), len(self.b)
        pending = [(0, n, 0, m)] if n and m else []
        matched = 0
        while pending:
            lo, hi, start, end = pending.pop()
            i, j, size = self.find_longest_match(lo, hi, start, end)
            if not size:
                continue
            matched += size
            if lo < i and start < j:
                pending.append((lo, i, start, j))
            if i + size < hi and j + size < end:
                pending.append((i + size, hi, j + size, end))
        return 2.0 * matched / (n + m) if n or m else 1.0


def byte_masks(b):
    masks = {}
    for i, byte in enumerate(b):
        masks[byte] = masks.get(byte, 0) | (1 << i)
    return masks


def common_bytes(a, b, masks=None):
    """Longest common subsequence bounds both directional matching scores."""
    if masks is None:
        masks = byte_masks(b)
    # Set bits mark columns where the LCS row increases by one.
    row = 0
    for byte in a:
        candidates = row | masks.get(byte, 0)
        row = candidates & ~(candidates - ((row << 1) | 1))
    return row.bit_count()


def report_duplicates(files):
    # Bound the temporary score table to 8128 pairs.
    groups = {}
    limit = max(91, min(128, len(files) // 4))
    for data in files.values():
        groups.setdefault(data, len(groups))
        if len(groups) > limit:
            break
    if len(groups) == len(files) or len(groups) > limit:
        del groups
        yield from duplicates(files)
        return
    bodies = {index: data for data, index in groups.items()}
    # Column j stores j scores for earlier bodies. Zero means below threshold.
    size = len(groups)
    scores = array("d", [0]) * (size * (size - 1) // 2)
    for i, j, score, _ in duplicates(bodies):
        scores[j * (j - 1) // 2 + i] = score
    ids = {name: groups[data] for name, data in files.items()}
    for left, right in itertools.combinations(ids, 2):
        i, j = ids[left], ids[right]
        if i == j:
            yield [left, right, 1.0, True]
        else:
            if i > j:
                i, j = j, i
            score = scores[j * (j - 1) // 2 + i]
            if score:
                yield [left, right, score, False]


def duplicates(files):
    units = {}
    for name, data in files.items():
        try:
            units[name] = data.decode().splitlines()
        except UnicodeDecodeError:
            units[name] = data
    counts = {}
    cached_left = None
    for left, right in itertools.combinations(units, 2):
        a, b = units[left], units[right]
        total = len(a) + len(b)
        if total and 5 * min(len(a), len(b)) <= 2 * total:
            continue
        exact = files[left] == files[right]
        if exact:
            yield [left, right, 1.0, True]
            continue
        if total:
            if type(a) is not type(b):
                continue  # decoded lines and integer bytes cannot share elements
            for key in (left, right):
                if key not in counts:
                    counts[key] = Counter(units[key])
            # Same multiset bound as quick_ratio, before building a position index.
            small, large = sorted((counts[left], counts[right]), key=len)
            overlap = sum(min(n, large[k]) for k, n in small.items() if k in large)
            if 5 * overlap <= 2 * total:
                continue
        if isinstance(a, bytes) and 256 <= total <= 32768:
            # Near copies usually need exact matching anyway. Sample disjoint
            # windows so one local change can land anywhere in the file.
            if len(a) == len(b):
                mid = len(a) // 2
                shared = ((a[:16] == b[:16]) + (a[-16:] == b[-16:]) +
                          (a[mid:mid + 16] == b[mid:mid + 16]))
            else:
                shared = 0
            if shared < 2:
                # combinations groups pairs by left file. Keep one index.
                if a is not cached_left:
                    masks = byte_masks(a)
                    cached_left = a
                if 5 * common_bytes(b, a, masks) <= 2 * total:
                    continue
        if isinstance(a, bytes):
            ab, ba = _BinaryRatio(a, b), _BinaryRatio(b, a)
            ab.save = ba.saved = {}
        else:
            ab = SequenceMatcher(None, a, b, autojunk=False)
            ba = SequenceMatcher(None, b, a, autojunk=False)
        score = max(ab.ratio(), ba.ratio())
        if score > 0.8:
            yield [left, right, score, exact]


def module_declarations(tree):
    for node in tree.named_children:
        if node.type != "mod_item" or node.child_by_field_name("body"):
            continue
        name = node.child_by_field_name("name")
        if name is None:
            continue
        attrs = []
        prev = node.prev_named_sibling
        while prev and prev.type in RUST_COMMENTS | {"attribute_item"}:
            if prev.type == "attribute_item":
                attrs.append(re.sub(rb"\s+", b"", prev.text))
            prev = prev.prev_named_sibling
        yield name.text.decode(), attrs == [b"#[cfg(test)]"], node.start_point.row + 1


def test_modules(declarations, rows):
    """Find direct, unambiguous out-of-line #[cfg(test)] modules in crate roots."""
    gated, shared = {}, set()
    for owner, modules in declarations.items():
        if "calls" not in rows[owner]:
            continue
        directory = Path(owner).parent
        for ident, test_only, line in modules:
            options = [directory / (ident + ".rs"), directory / ident / "mod.rs"]
            found = [p.as_posix() for p in options if p.as_posix() in rows]
            if len(found) != 1:
                continue
            target = found[0]
            if test_only:
                gated[target] = f"{owner}:{line}"
            else:
                shared.add(target)
    for target in gated.keys() - shared:
        rows[target].update(kind="tests", test_module=gated[target])


def redirected(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def checked_paths(root, exclude=()):
    """Reject redirects before descending, including Windows junctions."""
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            if redirected(path):
                raise ValueError(f"Review symlink or reparse point separately: {path.name}")
            yield path
            if path.name not in exclude and path.is_dir():
                pending.append(path)


def scan(root, *, hashes_only=False):
    if not root.is_dir() or redirected(root):
        raise ValueError("Expected a real project directory")
    declarations = {}
    files, rows, excluded = {}, {}, []
    for path in sorted(checked_paths(root, EXCLUDE)):
        rel = path.relative_to(root)
        name = rel.as_posix()
        if path.name in EXCLUDE or path.suffix in ARCHIVES:
            excluded.append(name)
            continue
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Unsupported entry: {name}")
        data = path.read_bytes()
        if hashes_only:
            rows[name] = hashlib.sha256(data).hexdigest()
            continue
        files[name] = data
        kind = category(rel)
        row = dict(kind=kind, size=len(data), lines=len(data.splitlines()),
                   sha256=hashlib.sha256(data).hexdigest())
        if path.suffix == ".py":
            row["calls"] = list(python_rows(data))
        if path.suffix == ".rs":
            modules = None
            if path.name in ("lib.rs", "main.rs", "mod.rs"):
                declarations[name] = modules = []
            row.update(rust_metrics(data, modules=modules))
        if kind == "docs":
            row["words"] = prose(data.decode())
        rows[name] = row
    if not rows:
        raise ValueError("No maintained files")
    if hashes_only:
        return rows
    test_modules(declarations, rows)
    return dict(files=rows, excluded=excluded, duplicates=list(report_duplicates(files)))


STYLE = """
body{max-width:1050px;margin:auto;padding:3%;font:16px/1.55 system-ui;color:#17343c}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:6px;text-align:left;border-bottom:1px solid #d2dede;vertical-align:top}
pre,td{overflow-wrap:anywhere;white-space:pre-wrap}h2{color:#106661}
meter{width:72px;accent-color:#08776c}strong{color:#ad3517}small{color:#435764}
"""


def indicator(value, limit):
    if value is None:
        return "—"
    label = f"<strong>{value}</strong>" if value > limit else str(value)
    return f'<meter min="0" max="{limit}" value="{min(value, limit)}"></meter> {label}'


def build_charts(snapshot):
    if snapshot.get("summary"):
        print("<h3>Verified comparison</h3><pre>", escape(snapshot["summary"]), "</pre>")
    if "focus" in snapshot and not snapshot.get("targets"):
        focus = snapshot["focus"]
        print("<h3>Refactor scope ·", escape(focus["spec"]), "</h3>")
        print("<p>Peak lines, nesting and complexity across the replacement ·", escape(str(focus["peak"])), "</p>")
        print("<pre>", escape("\n".join(map(str, focus["rows"]))), "</pre>")
    if snapshot.get("refactor_checks"):
        print("<h3>Refactor checks</h3><p>Matched test names and outcomes by command. Review changed expansions.</p>")
        for label, name, status, count in snapshot["refactor_checks"]:
            print("<p>", escape(f"{label} · {name} · {status} · {count} matching marked implementations"), "</p>")
    for path, row in snapshot["files"].items():
        if row.get("macro_exports"):
            print("<p>Procedural macro declarations ·", escape(path), escape(str(row["macro_exports"])), "</p>")
    for build in snapshot.get("rust_builds", []):
        print("<h3>Rust build ·", escape(build["label"]), "</h3>")
        print("<p>Separate views. Do not add expanded or generated rows to source totals.")
        print("Line numbers refer to each artifact. Expansion includes ordinary code.</p>")
        for name, row in build["artifacts"].items():
            print("<details><summary>", escape(name), "·", int(row["lines"]), "lines ·",
                  len(row["calls"]), "callables ·", escape(str(row["items"])), "</summary>")
            print("<p>", escape(str(row.get("declarations", "Review declaration subsets manually"))), "</p>")
            if row.get("harness_tests"):
                print("<details><summary>", len(row["harness_tests"]),
                      "compiler test registrations</summary><pre>",
                      escape("\n".join(row["harness_tests"])), "</pre></details>")
            if row.get("trait_impls"):
                print("<details><summary>Trait implementations</summary><pre>",
                      escape("\n".join(row["trait_impls"])), "</pre></details>")
            print("<table><tr><th>Callable and line<th>Lines ≤40<th>Depth ≤3<th>Complexity ≤8")
            for fn, line, length, depth, cc in row["calls"]:
                print("<tr><td>", escape(f"{fn} · {line}"), "<td>", indicator(length, 40),
                      "<td>", indicator(depth, 3), "<td>", indicator(cc, 8))
            print("</table><pre>", escape("\n".join(row["rust_review"])), "</pre></details>")


def review_roles(before, after):
    """Surface filename heuristics before presenting category subtotals."""
    paths = set()
    for snapshot in (before, after):
        for name, row in snapshot["files"].items():
            if row["kind"] == "tests" and not row.get("test_module") and "tests" not in Path(name).parts:
                paths.add(name)
    return sorted(paths)


def verify_report(path, text, comparison, note, logs):
    """Check exact bytes and required sections before acknowledging delivery."""
    from html import escape
    data = path.read_bytes()
    if data != text.encode("utf-8"):
        raise ValueError("Saved report differs from rendered comparison")
    sections = [f"<pre>{escape(note)}</pre>", "<pre> " + escape(comparison) + " </pre>"]
    for log in logs:
        sections.append(f"<summary> {escape(log.name)} </summary><pre> " +
                        escape(log.read_text(errors="replace")) + " </pre>")
    if any(section not in text for section in sections):
        raise ValueError("Missing report evidence or changed logs")
    return hashlib.sha256(data).hexdigest()


def save_report(report, before, after, note, logs):
    from contextlib import redirect_stdout
    from io import StringIO
    rendered = StringIO()
    with redirect_stdout(rendered):
        render(before, after, note, logs)
    text = rendered.getvalue()
    with report.open("x", encoding="utf-8", newline="") as stream:
        stream.write(text)
    digest = verify_report(report, text, after["summary"], note, logs)
    print("Verified saved HTML, manual note, comparison and both test logs. SHA256", digest)


def matched_sections(before, after, key):
    for old, new in zip(before.get(key, []), after.get(key, []), strict=True):
        if old["spec"] != new["spec"] or old["frozen"] != new["frozen"]:
            raise ValueError("Inconsistent report scope")
        yield old, new


def function_table(before, after):
    print("<h2>Selected Python functions</h2><table><tr><th>Baseline scope<th>Stage"
          "<th>Callable<th>Line<th>Lines ≤40<th>Depth ≤3<th>Complexity ≤8")
    for old, new in matched_sections(before, after, "targets"):
        for stage, row in (("Before", old), ("After", new)):
            for name, line, length, depth, cc in row["rows"]:
                print("<tr><td>", escape(row["spec"]), "<td>", stage, "<td>", escape(name),
                      "<td>", int(line), "<td>", indicator(length, 40),
                      "<td>", indicator(depth, 3), "<td>", indicator(cc, 8))
    print("</table>")


def focus_tables(before, after):
    if before.get("targets") or after.get("targets"):
        function_table(before, after)
    for old, new in matched_sections(before, after, "passages"):
        print("<h2>Documentation ·", escape(old["spec"]), "</h2>")
        print('<table style="table-layout:fixed"><tr><th>Before<th>After<tr>')
        for row in (old, new):
            print("<td>", escape(row["text"].rstrip()))
        print("<tr>")
        for row in (old, new):
            print("<td>", int(row["lines"]), "lines ·", int(row["words"]), "words<br>",
                  "Longest unit", indicator(row["longest"], 20), "·", int(row["over"]), "over 20 words")
        print("</table>")


def render(before, after, notes, logs):
    def profiles(snapshot):
        return sorted((b["label"], b["crate"], b["compiler"], sorted(b["features"]))
                      for b in snapshot.get("rust_builds", []))

    if profiles(before) != profiles(after):
        raise ValueError("Rust build configurations differ")
    print('<!doctype html><meta charset="utf-8"><title>Cleanup comparison</title>')
    print(f"<style>{STYLE}</style><h1>Cleanup comparison</h1><pre>{escape(notes)}</pre>")
    focus_tables(before, after)
    flagged = review_roles(before, after)
    if flagged:
        print("<p><strong>Review filename-based test classifications before using subtotals.</strong></p>")
        print("<pre>", escape("\n".join(flagged)), "</pre>")
    print("<h2>Maintained source</h2><table><tr><th>Category<th>Bytes<th>Lines<th>Files")
    old, new = before["files"], after["files"]
    for name in old.keys() & new.keys():
        if old[name]["kind"] != new[name]["kind"]:
            raise ValueError(f"Category changed: {name}")
    for kind in (*CATEGORIES, "total"):
        totals = []
        for files in (old, new):
            group = [v for v in files.values() if kind in ("total", v["kind"])]
            totals.append([sum(v["size"] for v in group), sum(v["lines"] for v in group), len(group)])
        print("<tr><td>", kind, *[f"<td>{a} → {b} ({b-a:+})" for a, b in zip(*totals)])
    print("</table><h2>File changes</h2><table><tr><th>File<th>Bytes<th>Lines")
    for name in sorted(old.keys() | new.keys()):
        print("<tr><td>", escape(name))
        for field in ("size", "lines"):
            a, b = [f.get(name, {}).get(field, 0) for f in (old, new)]
            print(f"<td>{a} → {b} ({b-a:+})")
    print("</table><p>Red exceeds a limit. Bars stop at the limit. Compare the two snapshots below.</p>")
    for title, snapshot in zip(("Before", "After"), (before, after)):
        charts(title, snapshot)
        build_charts(snapshot)
    print("<h2>Evidence</h2>")
    for path in logs:
        print("<details><summary>", escape(path.name), "</summary><pre>",
              escape(path.read_text(errors="replace")), "</pre></details>")


def report_inventory(snapshot):
    """Keep complete ordered pytest evidence in the companion snapshots."""
    if "pytest_config" not in snapshot:
        return snapshot
    inventory = snapshot.copy()
    for key in ("cases", "deselected"):
        rows = snapshot[key]
        if len(rows) <= 250:
            continue
        encoded = json.dumps(rows, separators=(",", ":")).encode("ascii")
        inventory[key] = dict(count=len(rows), ordered_sha256=hashlib.sha256(encoded).hexdigest(),
                              evidence="See matching before.json or after.json")
    return inventory


def charts(title, snapshot):
    print(f"<h2>{title}</h2><table><tr><th>Callable and line<th>Lines ≤40<th>Depth ≤3<th>Complexity ≤8")
    for name, row in snapshot["files"].items():
        if name.endswith(".rs") and "calls" not in row:
            raise ValueError(f"Supply reviewed Rust calls for {name}")
        for fn, line, length, depth, cc in row.get("calls", []):
            if not all(type(n) is int for n in (line, length, depth, cc)):
                raise ValueError("Invalid callable metrics")
            if min(line, length, cc) < 1 or depth < 0 or line + length - 1 > row["lines"]:
                raise ValueError(f"Check span for {name} {fn}")
            print("<tr><td>", escape(f"{name}:{line} {fn}"),
                  "<td>", indicator(length, 40), "<td>", indicator(depth, 3), "<td>", indicator(cc, 8))
    print("</table><h3>Document units in order · 20 words</h3>")
    for name, row in snapshot["files"].items():
        if "words" in row:
            print("<p>", escape(name), indicator(row["lines"], 120), "lines<br>",
                  " ".join(indicator(n, 20) for n in row["words"]))
    for name, row in snapshot["files"].items():
        if row.get("rust_review"):
            print("<p>Rust review ·", escape(name), escape(", ".join(row["rust_review"])), "</p>")
    print("<details><summary>File hashes, exclusions, metrics and duplicate pairs above 80%</summary>")
    print("<pre>", escape(json.dumps(report_inventory(snapshot), indent=2, ensure_ascii=False)), "</pre></details>")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = list(map(Path, sys.argv[1:]))
    if len(args) == 1:
        snapshot = scan(args[0])
        for name, row in snapshot["files"].items():
            if row.get("rust_review"):
                print(name, *row["rust_review"], sep=" · ", file=sys.stderr)
        print(json.dumps(snapshot, indent=2))
    elif len(args) >= 5:
        render(json.loads(args[0].read_bytes()), json.loads(args[1].read_bytes()),
               args[2].read_text(), args[3:])
    else:
        sys.exit("Use PROJECT or BEFORE.json AFTER.json NOTES BEFORE.log AFTER.log [MORE...]")
