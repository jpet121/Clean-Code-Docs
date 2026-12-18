# Focused Rust checks

## Capture
Supply identical ordered library profiles and fresh save directories. Pair baseline filenames such as before.json and before.log.
Select `--focus path/to/file.rs:function` before editing. Keep printed source private.
For authorized builds without symbol requirements, add `--no-debuginfo` twice, once per capture.
This disables Cargo dev and test debug symbols, preserving ordinary development assertions.
Keep normal builds for debugging, custom settings or symbol-sensitive behavior.

## Edit
On trusted sources, `--show-focus` prints the function and byte boundaries. Back up before authorized edits.
Pipe a braced body and optional helpers to `python3 -B replace.py before.json PROJECT/path.rs`.
The tool checks the original hash, syntax and declaration before replacing the file.
It rejects drafts exceeding 40 lines, depth 3 or complexity 8. Review exceptions manually.

To reuse lines, select `--number-focus` instead. Pipe replacements to `replace.py before.json PROJECT/path.rs --copy-lines`.
Place `@copy 2-5` alone at column one to insert lines 2 through 5 with original indentation.
Count from the declaration. Use literal mode for source containing directives.
Check bindings, comments, string whitespace and cfg gates. All replacement checks still apply.

## Compare expansions
Chain editing and capture with `&&`. Run all after checks. Add `--require-edit` to reject unchanged source before Cargo.
Supply the trusted raw baseline with `--against before.json --check-views before-view`.
For out-of-line modules, add `--view-module math::sinf` after editing. Specify the exact crate-root path without the function name.
One path covers every profile. For conditional paths, supply one per ordered profile, like `--view-module math::sinf,math::soft_sine`.
Changed expansions must expose the function and contiguous helpers there. Unchanged views receive byte checks only.
Surrounding token checks ignore ordinary comments, whitespace and scoped functions with simple inline markers.
Review other layouts manually without `--check-views`. Unsupported changes stop comparison.

Preserve existing documentation. Rust doc comments like `///` change expansions. Prefer ordinary `//` for private implementation notes.
Review new documentation manually before Cargo. Inspect macros, whitespace sensitivity, errors and semantics separately.
Preserve failure logs and retry with fresh paths.

## Verify inputs
Add `--source-map` to both profile captures. Compare rustc inputs in each ordered sources.json against reported differences.
Check expanded tokens for active items. File membership alone cannot establish activity. Check resolved features against requests.
The guard rejects unmeasured sources, unauthorized external Rust paths, input drift and edits in inactive profiles.
Use measured baseline paths with one flag per profile. For example, specify `--expect-input member/src/thread.rs=on,off`.
Later captures inherit expectations.

Add `--external-rust ../shared/file.rs` per reviewed file on both captures. Use distinct basenames outside Cargo targets.
External inputs remain untouched. Check hashed entries using `--expect-input @external/file.rs=on,off`.
Use selected package Cargo output names for generated inputs, such as `--expect-input @generated/host.rs=on,on`.
Counts cover compiler inputs only. Check emitted artifacts separately.

## Report
Add `--report report.html --note "Manual findings and exceptions"` after editing. Choose a fresh external path.
Reuse the automatic summary. Review HTML, warning headings, counts and changed log locations.
Check reported declaration sites for simple out-of-line cfg(test) modules. Review shared uses and custom paths manually.
