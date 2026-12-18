---
name: clean-code-docs
description: Clean Python/Rust code and docs after a working build. Preserve behavior and tests; show measured before-and-after visuals.
---

# Clean code and docs
Use standalone with existing tools before delivery or on request.
Review instructions, requirements, entrypoints, tests, selected solution and complete file responsibilities.
Respect Python, Rust or mixed sources and mandates. Distinguish product languages, utilities, compilers and user runtimes.
Install only necessary, authorized prerequisites. Before editing, identify maintained sources, protected originals, generated artifacts and unsupported scope.
Save recoverable baseline bytes, category totals, callable/prose metrics and real test results outside maintained source.
Freeze code/tests/docs/other categories. Count mixed implementation/test modules as code and disclose embedded tests.
Exclude environments, outputs and archives consistently. Resolve deletion targets within the authorized root.
Preserve unrelated work, originals, provenance, requirement IDs/meaning and `REQUIREMENTS.md`.
Change protected wording only with authorization, retaining originals and clause mappings.

## Clean and measure
Preserve behavior, outputs, errors, invariants, interfaces, signatures, entrypoints, callbacks and necessary component/integration boundaries.
Follow approved class policy. Simplify redundant paths. Remove dead code, unused arguments, needless single-implementation abstractions and pure forwarders.
Inline helpers/modules under 25 lines unless reused at ≥3 distinct resolved sites.
Ignore loop iterations and hypothetical callers. Report contract conflicts without disguising unused arguments.

Limit each callable to 40 physical lines including decorators, attributes, comments and blanks. Measure nested callables separately.
Cap control nesting at 3 across conditionals, loops, contexts, exceptions, matches and comprehension generators.
Cap cyclomatic complexity at 8. Add independent decisions to one.
Count conditions, loop tests, exception handlers, conditional expressions, guards and short-circuit alternatives.
Include comprehension generators and filters, plus match alternatives after the first.

Confirm exact duplicates bytewise. Eliminate them and near duplicates scoring strictly above 80%.
Compare normalized UTF-8 lines or other data bytes using maximum bidirectional SequenceMatcher ratio with autojunk disabled.
Verify pointer targets, native aliases and actual consumers before replacing copies with supported pointers.
Limit directory depth below root to three. Eliminate maintained orphans by checking actual entrypoint, document and script reachability.
Remove indexed/committed `__pycache__`, `.pyc`, `.log` and fragmented `DBG-*.json` artifacts. Report untracked observations separately.
Merge debug fragments into one lossless JSONL stream per run retaining counts, values, provenance and run associations.

Cap each prompt/document at 120 physical lines and sentence-equivalent units at 20 lexical words.
Inspect wrapped paragraphs, table cells, docstrings, prompts and natural-language code spans.
Use imperative active voice. Cut filler, hedging and repeated code-enforced rules. Preserve meaning, quotations, factual uncertainty and authority boundaries.

## Verify
Keep original tests and assertions intact, including `test_*.py` and applicable Rust tests.
Add regressions only for meaningful gaps or defects. Recheck failures, valid neighbors and interactions after each substantive fix.
Require passing Python and/or Rust suites using required native tools. Test both suites and real integration for current mixed builds.
Rerun affected checks after final edits. Justify unchanged evidence reuse by dependencies or scope.
Mark missing tools, unsupported syntax and unresolved requirements incomplete. Stop and report on verified compliance, already-clean projects or genuine blockers.
Report reduction separately. Claim bloat elimination only if code/docs and total bytes shrink, including tests and other files.
Reject gains from reclassification, relocation, newline conversion, minification, padding or weakened contracts.

## Show results
Show measured visuals in chat. Keep portable SVG/HTML if rendering fails.
Show before/after bytes, physical lines, file counts and deltas by category. Include total net change.
Plot before/after sentence lengths per document and length/nesting/complexity per callable against 20 and 40/3/8 limits.
Include function/file growth and unchanged or increased totals. Claim only measured token, runtime or disk allocation savings.
Label trials, scope, counting profile, exclusions, exact locations, limits, tests, assertion preservation, duplicates and conflicts.
Separate measurements, judgments and missing verification. Supply concise results with source identities and actual test transcripts.
