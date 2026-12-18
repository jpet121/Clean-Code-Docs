---
name: clean-code-docs
description: Clean Python/Rust code and docs after a working build. Preserve behavior and tests; show measured before-and-after visuals.
---

# Clean code and docs
Use standalone before delivery or on request. Keep evidence outside the project.

## Choose a workflow
For trusted pytest or unittest projects, follow [Python checks](PYTHON.md) for functions, methods, test IDs and verified reports.
Select additional files with `--also` and `--doc`. Add `--batch` for multiple selections per file.

For Rust, activate the prepared environment or install [parser requirements](requirements-rust.txt) in an authorized isolated environment before both scans.
Check syntax-tree `calls` and `rust_review`. Keep compiler tests mandatory.
Follow [Rust counting and capture](RUST.md) for macros, generated code, workspace packages and independent feature profiles.
Scan the root once. Confirm authorized test scopes and resolved features per target before combining tests and captures.
Use `--against before.json` after refactoring. Review changed expansions and remaining gaps.
For conditional files, follow [focused checks](FOCUS.md) with `--source-map`. Approve each external input with `--external-rust`.
For trusted extractions, use `--show-focus` or combine `--number-focus` with `replace.py --copy-lines`.
Check nested module scope, peak metrics, diagnostics and rule conflicts. Restrict `--reuse-target` to dedicated trusted external Cargo test directories.
For focused Rust reports, add `--report report.html --note "Manual findings"` after editing.
Verify coverage using saved HTML and automatic summaries. Supply manual findings once.

## Manual snapshots and reports
For reviewed small UTF-8 projects with Python 3.10+, run `python3 measure.py PROJECT > before.json`. Repeat with `after.json` after editing.
Check exclusions, roles, spans and `declarations` totals against your inventory. Document overrides.
If parsing fails, disclose gaps and supply reviewed `files[path].calls` in both snapshots.
Use `["parse", 3, 12, 1, 2]` for name, first line, length, nesting and complexity.
Record scope, counting rules, checks, conflicts and interpretation in notes.txt.
Run `python3 measure.py before.json after.json notes.txt before.log after.log > report.html`. Append extra logs before redirection.
Check report numbers against JSON. Reuse charts and embedded evidence. Check semantics, links and prose separately.
Measure unsupported inputs manually.

## Establish the baseline
Review instructions, requirements, selected solution, entrypoints, tests and each file’s responsibilities.
Respect Python, Rust and mixed mandates. Distinguish product languages, utilities, compilers and user runtimes.
Install only necessary, authorized prerequisites.
Inventory paths, roles, digests and consumers once. Identify protected originals, generated artifacts and unsupported scope.
Confirm filename-based test classifications against callers. Correct mistaken `kind` values in both snapshots and record the reason.
Freeze code/tests/docs/other categories. Count mixed implementation/test files as code and disclose embedded tests.
Exclude environments, outputs and archives consistently. Resolve deletion targets within the authorized root.
Before editing, save recoverable bytes, category totals, callable/prose metrics and real test results outside maintained source.
Preserve unrelated work, originals, provenance, requirement IDs, meaning and `REQUIREMENTS.md`.
Change protected wording only with authorization. Retain originals and clause mappings.

## Simplify by contract
Preserve behavior, outputs, errors, invariants, interfaces, signatures, entrypoints, callbacks and necessary component/integration boundaries.
Follow approved class policy. Remove redundant paths, dead code, unused arguments, needless single-implementation abstractions and pure forwarders.
Inline helpers/modules under 25 lines unless reused at ≥3 distinct resolved sites.
Exclude loop iterations and hypothetical callers. Report conflicts without disguising unused arguments.
Before substituting lookups, check evaluation order, equality, hashability and normalization.
Compare outputs, exceptions and side effects on normal, boundary and malformed inputs. Include supported subclasses and cross-language differences.

Limit callables to 40 physical lines including decorators, attributes, comments and blanks. Measure nested callables separately.
Cap control nesting at 3 across conditionals, loops, contexts, exceptions, matches and comprehension generators.
Cap cyclomatic complexity at 8. Start at one.
Count conditions, loop tests, exception handlers, conditional expressions, guards, short-circuit alternatives, comprehension generators and filters.
Recount after rewrites. Count every match alternative after the first.

## Find duplicates
Confirm exact duplicates bytewise. Eliminate them and near duplicates scoring strictly above 80%.
Compare normalized UTF-8 lines or other data bytes using maximum bidirectional SequenceMatcher ratio with autojunk disabled.
For large sets, index units by file and frequency. Sum shared units’ minimum frequencies per pair to obtain overlap.
Compare two empty sequences directly. Otherwise skip pairs only if five times overlap ≤ twice their combined length.
Stream candidates per file. Score survivors both ways. Fall back to exhaustive comparison under memory pressure.
Recheck affected pairs after edits, moves, additions or deletions.
Verify pointer targets, native aliases and actual consumers before replacing copies with supported pointers.
Limit directory depth below root to three. Eliminate maintained orphans after checking entrypoint, document and script reachability.

## Preserve records
Stage one lossless JSONL stream per run outside the source tree.
Install required streams inside the deliverable unless policy requires external storage. Keep private records out of public releases.
Check links from a relocated delivery. Count required external files separately and include their bytes in overall totals.
Verify counts, values, order, provenance and run associations. Reconcile interrupted writes against originals before retrying.
Resolve conflicting run IDs and verify installed streams before removing fragments.
Remove indexed/committed `__pycache__`, `.pyc`, `.log` and fragmented `DBG-*.json` artifacts. Report untracked observations separately.

## Edit prose
Cap each prompt/document at 120 physical lines and sentence-equivalent units at 20 lexical words.
Inspect wrapped paragraphs, table cells, docstrings, prompts and natural-language code spans.
Use imperative active voice. Cut filler, hedging and repeated code-enforced rules. Preserve meaning, quotations, uncertainty and authority boundaries.

## Verify
Preserve original tests and assertions, including `test_*.py` and applicable Rust tests.
Add regressions only for meaningful gaps or defects. Recheck failures, valid neighbors and interactions after each substantive fix.
Reuse parsing, measurements or evidence only with unchanged scope, inputs, tools, policies and dependencies. Justify reuse.
Reuse a private Cargo target within one trial when dependency tracking covers edits. Confirm affected crates rebuild.
Use fresh targets for uncertain dependencies or required clean builds.
Require passing native suites for each language and real integration for mixed builds. Rerun affected checks after final edits.
Mark missing tools, unsupported syntax and unresolved requirements incomplete.
Stop and report on verified compliance, already-clean projects or genuine blockers.

## Show results
Show measured visuals in chat. Keep portable SVG/HTML if rendering fails.
Show before/after bytes, physical lines, file counts and deltas by category. Include total net change.
Plot sentence lengths per document and length/nesting/complexity per callable before and after against 20 and 40/3/8 limits.
Include function/file growth and unchanged or increased totals. Claim only measured token, runtime or disk allocation savings.
Separate whole cleanup timings from individual checks. Report reduction separately from compliance.
Claim bloat elimination only when code, docs and total bytes shrink including tests and other files.
Reject gains from reclassification, relocation, newline conversion, minification, padding or weakened contracts.
Label trials, scope, counting profile, exclusions, exact locations, tests, assertion preservation, duplicates and conflicts.
Separate measurements, judgments and missing verification. Supply source identities and actual test transcripts.
