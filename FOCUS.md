# Focused checks

Back up the source first. Use a fresh evidence folder outside the project.
Run these commands there using absolute tool paths. Windows users can use `python.exe`.
Only use trusted projects. Test discovery, Cargo build scripts and procedural macros can execute arbitrary code.

## Python

Choose a production function or method and run the baseline.

```
python python_focus.py PROJECT --trusted --focus store.py:Store.get
```

Use `--tests DIR` for a project-relative discovery directory. Unittest requires every case to pass.
For serial pytest, install pytest in the active environment. Add `--pytest --config pytest.ini` and optionally `--markers "not slow"`.
Review skips, expected failures, deselections and collection order. Unexpected passes and changed outcomes block delivery.

Add `--also file.py:function` for more declarations. Use `--doc README.md:3-4` for complete paragraphs.
Select one span per file or add `--batch` for several disjoint edits.
In batch mode keep paragraph line counts and imported call counts fixed.
Preserve signatures, docstrings, inline literals and local link destinations. Change each selection.
Outside batch mode, add only adjacent private helpers. Inspect name collisions, decorators and changed dispatch.

Use `--show-focus` to inspect selected Python code privately.
For a returning branch, preview `python extract_branch.py PROJECT _helper` before editing. Use `--write` only for approved changes.
Check exceptions, stack sensitivity and subclass behavior yourself.

After editing, reuse the same interpreter, evidence folder and project. The command inherits the earlier selection.

```
python python_focus.py PROJECT --trusted --after "Review findings"
```

Read both logs, before.json, after.json and report.html. Inspect full test lists in the JSON files.

## Rust

Install the [parser wheels](requirements-rust.txt) and prepare a locked, offline Cargo workspace.
Expansion requires nightly Rust. On stable Rust, explicitly authorize process-local compiler expansion with `--stable-crate CRATE_NAME`.
Use underscores in the Rust identifier. For explicit packages, use `--stable-members` instead.
Choose a library by default or pass `--bin NAME` or `--test NAME`.

```
python expand.py PROJECT before.json --trusted --scan --focus src/lib.rs:count --save old --test-scopes lib --log before.log
```

Review the selected source with `--show-focus` or `--number-focus`.
Pipe a braced replacement body and optional adjacent private helpers into `python replace.py before.json PROJECT/src/lib.rs`.
For exact line reuse add `--copy-lines`. Place `@copy 2-4` alone at column one to insert those declaration-relative lines.
Review visibility, comments, macro expansion, attributes and helper names before applying any edit.

```
python expand.py PROJECT after.json --trusted --scan --against before.json --save new --check-views old --test-scopes lib --log after.log
```

Add `--require-edit` to reject unchanged focused source. Add `--report report.html --note "Review findings"` to save a comparison.

Repeat target, authorization and feature flags on both runs. Use `--view-module outer::inner` for a nested compiler scope.
Use one comma-separated module path per profile if paths differ. Inspect uncovered changes manually.

### Profiles and inputs

Repeat `-p PACKAGE` to choose members. Use `--features LIST` or `--no-default-features` for a single configuration.
Alternatively, repeat `--profile PACKAGE=FEATURES`. Include `default` explicitly to enable default features.
Use `--profile counts=extra --profile counts=` to measure two configurations.
Match each with a test scope, such as `--test-scopes lib,tests`. Run any additional integration checks separately.
Use `--source-map` on both runs. On the baseline add `--expect-input src/extra.rs=on,off` for conditional source files.
Approve external files individually with `--external-rust PATH`. Inspect generated files and resolved features in every profile.
Reuse only trusted external Cargo targets dedicated to this checkout. Set absolute CARGO_TARGET_DIR and opt in with `--reuse-target`.
Use `--no-debuginfo` only when debug symbols are unnecessary. Use clean builds when dependency tracking is uncertain.

## Separate snapshots

Run `python measure.py --pair ORIGINAL EDITED` in a new external directory.
For separate scans run `python measure.py PROJECT > before.json` and repeat after editing with a fresh filename.
Check exit codes, missing Rust counts and filename-based test roles. Keep notes and logs as UTF-8.
Build the dashboard with `python measure.py before.json after.json notes.txt before.log after.log > report.html`.
