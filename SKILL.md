---
name: clean-code-docs
description: Simplify working Python and Rust projects and verify behavior, source changes and documentation against a protected original.
---

# Clean code and docs

## Start with a contract

1. Identify users, entry points, requirements, dependencies, consumers and acceptance tests. Resolve conflicting instructions before editing.
2. Preserve an untouched backup. Make two disposable copies of the working project. Keep all evidence outside both.
3. Run the original suites before editing. Save commands, versions, test IDs, results, configuration and actual logs.
4. Use [the comparison tool](README.md) to inventory both copies. Review roles, exclusions, generated files and aliases.
5. Agree on editable files and exceptions. Protect tests, license notices, quoted material, original inputs and requirement mappings.

## Simplify the second copy

Follow the data from each public entry point. Remove unreachable paths, redundant decisions and forwarding layers.
Check consumers before deleting anything. Preserve callbacks, signatures, defaults, exceptions, ordering, side effects and platform behavior.
Prefer direct code. Inline small single-use helpers when doing so improves understanding and respects project rules.
Investigate duplicate pairs above 80%. Verify byte equality before replacing a copy. Check every pointer after relocation.
Review callables above 40 lines, nesting above three or complexity above eight. Include attributes, comments and blank lines.
Check inner functions separately. Review macros, conditional compilation, embedded tests and generated Rust with the compiler.
Write for the reader's task. Put prerequisites and risks first. Use active verbs and show recovery steps.
Keep documents within 120 lines and sentences within 20 words. Preserve required wording and disclose exceptions.
Review wrapped paragraphs, tables, prompts, docstrings and code samples. Check links and accessibility manually.

## Review every finding before delivery

Individual review is mandatory. Read each flagged source location in context, including tests and nested functions.
Record each original finding, decision, rationale and supporting evidence privately. Never accept a group solely by its count.
Fix defects and add regression tests. Keep clear code when further splitting would obscure its purpose.
Rescan after edits. Complete the [individual review](README.md#review-every-finding) for every remaining or new finding.
Reconcile the original list with the final scan. Record manual findings and exclusions separately.
Run `review.py EVIDENCE --check` on the final trusted comparison immediately before delivery.
Require exit zero and record the accepted report hash privately. Measurements and focused commands cannot authorize delivery.
Do not recommend release with unresolved findings, missing reasons, stale reviews or unapproved exceptions.

## Verify and deliver

Run the same suites on both copies. Include malformed data, boundaries, error recovery and actual cross-language integration.
Compare identities, skip reasons and assertions. A successful exit alone cannot prove equivalence.
Run deterministic output probes on both copies, including literal backslashes, empty strings, Unicode and malformed inputs.
Confirm a known regression fails and a correct control passes. Check output files and failure handling independently.
Record every skipped test, its reason, lost coverage and blocking decision. Require explicit approval for optional exceptions.
Check all changed files against the approved scope. Compare interfaces and test discovery independently.
For Rust, use identical locked workspaces, targets, features and profiles. Review generated code and macro expansions for each configuration.
Reject unapproved changes. Restore the affected edits, rerun checks and disclose missing tools or unresolved differences.
Keep provenance and ordered records intact. Reconcile interrupted writes. Consolidate required records losslessly in JSONL outside public releases.
Verify source hashes, categories, dependencies and links after relocation. Remove only authorized debris.
Show the dashboard, test evidence, exclusions and exceptions. Separate measured savings from judgments.
Claim overall shrinkage only when code, documentation and total maintained bytes all decrease without changing scope.
