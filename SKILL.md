---
name: clean-code-docs
description: Clean Python/Rust code and docs after a working build. Preserve behavior and tests; show measured before-and-after visuals.
---

# Clean code and docs

Apply this final cleanup step before delivery, or when the user requests cleanup of an existing project.
Use this file independently of any BUILD folder, custom audit application, or companion skill.
Use the host agent's available file, execution, analysis, and visualization tools.

## Establish scope and protect behavior

Read project instructions, requirements, entrypoints, existing tests, and the selected solution when available.
Identify Python only, Rust only, or Python + Rust from actual sources; preserve language mandates and necessary component boundaries.
Separate product languages from incidental utilities, build compilers, and end-user runtimes.
Use existing tools; install project prerequisites only when authorized and needed for actual execution.
Declare maintained sources, protected originals, generated artifacts, and unsupported scope before editing.
Preserve unrelated work, original test assertions, requirement IDs/meaning, and required interfaces.
Revise protected source wording only under actual authorization; retain its original version and clause mapping.
Capture recoverable baseline bytes, category totals, callable metrics, prose metrics, and actual test results outside maintained source.
Freeze code, tests, docs, and other classifications; count mixed implementation/test modules as code and disclose embedded tests.
Resolve deletion targets inside the authorized root; preserve original data and required provenance.

## Keep the hard targets

- Eliminate dead code and unused arguments.
- Remove unnecessary single-implementation abstractions and pure forwarding wrappers.
- Retain substantive behavior, required invariants, and necessary integration boundaries under the approved class policy.
- Limit functions to 40 physical lines, control-flow nesting to 3, and cyclomatic complexity to 8.
- Inline helpers/modules below 25 lines unless reused at least 3 distinct resolved times.
- Preserve required entrypoints, callbacks, and external signatures; report genuine contract conflicts instead of disguising unused arguments.
- Preserve every original assertion in `test_*.py`, applicable Rust tests, and `REQUIREMENTS.md`; require actual passing tests.
- Eliminate exact duplicates and near-duplicate content scoring strictly above 80%; use supported path pointers instead of copies.
- Verify pointer destinations, native aliases, and actual consumers before removing copies.
- Limit containing-directory depth to 3 beneath the project root.
- Eliminate orphaned maintained files through actual entrypoint/document/script reachability.
- Eliminate committed/indexed `__pycache__`, `.pyc`, `.log`, and fragmented `DBG-*.json` artifacts.
- Consolidate debug records into one lossless JSONL stream per run; preserve counts, values, provenance, and run associations.
- Limit each prompt/document file to 120 physical lines and each sentence-equivalent prose unit to 20 lexical words.
- Use imperative active voice; eliminate narrative filler, hedging, and redundant narration of code-enforced rules.
- Preserve necessary meaning, source quotations, factual uncertainty, and actual authority boundaries.

## Measure consistently

Count callable spans with decorators/attributes, comments, and blanks; measure nested callables separately.
Count nesting through conditional, loop, context, exception, match, and comprehension control flow.
Measure cyclomatic complexity as one plus independent decisions.
Count conditions, loop conditions, exception handlers, conditional expressions, guards, short-circuit alternatives, and comprehension generators/filters.
Count match alternatives after the first; disclose the counting profile and unsupported syntax.
Count resolved reuse sites, not loop iterations or invented callers.
Compare UTF-8 text by normalized lines and other content by bytes; confirm exact duplicates through byte equality.
Use the maximum forward/reverse SequenceMatcher ratio with autojunk disabled for the 80% comparison.
Inspect paragraphs across wrapped lines, table cells, docstrings, prompts, and natural-language code spans without hiding prose.
Keep exact locations and limits visible; separate machine measurements, source judgments, and unavailable verification.
Distinguish indexed exhaust from untracked observations; preserve genuinely protected inputs and disclose their exclusions.
Exclude environments, run outputs, and archives consistently; retain test growth and other-file changes in total net savings.
Reject gains manufactured through category changes, relocation, line-ending conversion, minification, padding, or weakened contracts.

## Apply and verify cleanup

Review complete files and their responsibilities; retain precise findings without per-symbol attestation bookkeeping.
Remove supported redundancies and simplify actual behavior paths; preserve observable outputs, error cases, and necessary boundaries.
Keep original tests intact; add regression coverage only for a meaningful uncovered behavior or discovered defect.
Recheck failing cases, valid neighbors, and affected interactions after each substantive repair.
Run actual Python tests for Python projects and actual Rust tests for Rust projects.
For mixed projects, execute both language suites and their real integration path against the current build.
Use required native compilers/runners; retain missing capabilities and unresolved requirements as incomplete.
Rerun affected checks after final edits; reuse unchanged evidence only with a concrete dependency/scope reason.
Stop when scoped targets and tests pass; report already-clean projects and genuine blockers without cosmetic repair loops.
Report compliance separately from reduction; require smaller code/docs and positive total savings before claiming bloat elimination.

## Deliver the visual dashboard

Show the actual visual in the conversation; retain a portable SVG/HTML chart when the host lacks inline rendering.
Use measured baseline/current data; label controlled trials, missing measurements, source scope, and counting profiles.
Show code, tests, docs, and other bytes, physical lines, file counts, deltas, and total net change separately.
Plot before/after sentence lengths by document; mark the 20-word ceiling.
Plot before/after function lengths, nesting, and complexity by callable; mark the 40/3/8 ceilings.
Show actual tests, preserved assertions, duplicate findings, exclusions, conflicts, and unresolved checks.
Include function/file growth and unchanged or increased totals; claim no unmeasured token, runtime, or disk-allocation savings.
Keep a concise supporting result with source identities and real test transcripts; provide the visual alongside it.
