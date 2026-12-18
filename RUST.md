# Rust measurements
Use Python 3.10 or newer with the [pinned parsers](requirements-rust.txt).
Run these commands from the skill directory to prepare a local environment when needed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements-rust.txt
```

Use the prepared interpreter for [measurement](measure.py). Keep evidence outside the source tree.
```sh
.venv/bin/python measure.py /path/to/project > before.json
```

On Windows, use `.venv\Scripts\python.exe`. Scanning needs no network access.
Repeat after cleanup and render the report as described in [the skill](SKILL.md).
The helper parses source. It never compiles Rust, executes macros or infers enabled features.
Run the required native suites separately.
## Counting profile

The `source-v1` profile measures functions with bodies, including methods, trait defaults, nested functions and closures.
Count lines inclusively from the first outer attribute or outer documentation comment through the body's end.
Include blank lines and comments within that span. List nested callables separately. Ignore bodyless declarations.
Count each callable from complexity one and depth zero. Exclude nested callable decisions from the parent.

- Count each if, if let, while, while let, for and let-else as one decision and one nesting level.
- Keep else-if chains at the same level. Count an if inside an explicit else block as nested.
- Count an unconditional loop toward nesting only. Count each short-circuit operator as one decision.
- Count a match as one nesting level. Add one decision per arm after the first and one per guard.
- Treat pattern alternatives within a single arm as one arm. Count guard short circuits separately.
- Treat question-mark propagation as implicit. Count explicit conditions only. Count async blocks within their containing callable.
## Review boundaries

The helper scans every syntactic configuration. It lists macro invocations and definitions under `rust_review` without expanding token trees.
Check macro arguments, custom attributes, generated callables and feature-specific paths against the actual build.
Distinguish same-named functions and closures by file, line and source order.
A missing parser, invalid UTF-8 or rejected syntax leaves `calls` absent. The renderer requires a reviewed replacement.
Do not infer an empty file from missing metrics. Preserve warnings when adding manually reviewed rows.
Treat unresolved constructs as incomplete. Do not report compiler validity from parse success.

## Compiler capture

Only use on trusted packages with authorization to execute build scripts and procedural macros. Offline builds still execute local code.
Keep the snapshot and outputs outside the project. Prepare a locked Cargo package with cached dependencies and nightly Rust.
Run `python3 expand.py PROJECT before.json --trusted --save before-view` after scanning. Repeat with new names after cleanup.
Stable users may explicitly add `--stable-crate NAME` for process-local unstable expansion using RUSTC_BOOTSTRAP.
Use the Rust target identifier with underscores. Compiler support varies.
Default selection measures the library. Select `--bin NAME` or `--test NAME` for another target.
Repeat for applicable configurations using `--features LIST` or `--no-default-features`. Match selections across snapshots.
Read rust_builds artifacts separately. Expanded rows cover ordinary and generated code together in compiler formatting.
Copy generated counts from `declarations`. Count syntax nodes, never matching lines. Multiple declarations can share one line.
Public aliases require plain `pub`. Test functions require direct `#[test]`. Review conditional attributes and nonstandard tests separately.
Use the saved impl context for attribution. Rows identify name, first line, span, depth and complexity.
Generated files cover this package’s OUT_DIR Rust files, including potentially inactive code. Counts overlap. Never add these views.
Review remaining macros, other outputs and unsupported syntax manually. Run the actual tests independently.

## Workspace capture

Scan the workspace root once. From the skill directory run the following on an authorized locked workspace.

```sh
python3 expand.py ROOT before.json --trusted -p events -p records --save before-view
```

Repeat with the after snapshot and a new output directory. Substitute actual Cargo package names.
For stable Rust add `--stable-members` only with explicit approval for unstable expansion of all selected target names.
Cargo shares a temporary target directory within this command. Each invocation still starts clean.
Run separate captures for different features, toolchains or target selections. Use a common workspace toolchain and Cargo configuration.
Use `macro_exports` on producer source for registration attributes. Check conditional exports against compiler output.
Inspect `trait_impls` in each expanded consumer. Distinguish user types from helper types and built-in derives.
These lists include ordinary implementations. Confirm attribution against source and retain compiler output for review.

Expanded tests can lose direct test attributes. Check `harness_tests` for compiler test descriptors and confirm names against Cargo.
Registration counts include ignored cases. Never infer successful execution or an empty suite from compiler syntax.

## Independent profiles

Repeat `--profile PACKAGE=FEATURES` to expand different local feature sets with separate Cargo invocations and a shared temporary target directory.
Each list disables defaults unless it contains `default`. An empty list disables all optional selections.
For example, use `--profile parser=std,unicode --profile parser=default --profile lexer=`.
Replace package and feature flags with profiles. Keep the same trust requirements and stable opt-in as workspace capture.
Use local feature names. For forwarded dependency syntax, run separate captures with Cargo feature flags.
Check each build’s resolved features. Saved directories follow argument order. Compare matching configurations only.

## Optional build reuse

For repeated trusted builds, set an absolute external CARGO_TARGET_DIR dedicated to this checkout and toolchain before native tests.
Then add `--reuse-target` to compiler capture. Cargo may reuse build products. Each expansion writes a fresh temporary file.
Keep the target separate from evidence and source. Never share it with untrusted projects.
Prefer isolated captures for nonreproducible builds, suspect timestamps, changed environments or undeclared build inputs.

## Combined checks

Use `--scan` with a new external snapshot to scan and expand in one command.
Only with permission to execute native tests, add `--test-scopes lib,tests --log before.log` for two library profiles.
Each scope maps positionally to one profile. This runs locked offline Cargo tests before expansion with matching feature selections.
Inspect the new external log. Keep all additional required suites. A failed command stops capture.
For repeated runs set CARGO_TARGET_DIR to a dedicated empty external directory or a trusted Cargo test directory.
With `--reuse-target`, expansion products occupy a separate subdirectory so unstable flags cannot invalidate ordinary test builds.

## Behavior-preserving refactors

For combined checks, add `--against before.json` only on the after run. Use fresh output paths and the same profiles.
Trust only your own reviewed baseline. A checksum detects accidental changes but cannot authenticate hostile evidence.
Both runs execute tests and compile. Identical artifact bytes reuse syntax metrics when the helper and parser versions match.
The comparison checks named test outcomes by command, generated Rust file sets and contents, and compiler-marked trait implementation bodies.
Inspect all changed expansions and test logs. Check ignored cases, unsupported output and changes outside the requested scope independently.
The guard rejects intentional generated changes. For those, omit the option and review both outputs explicitly.

## Single-function scope
See [faster focused checks](FOCUS.md) for compiler comparisons.

For one top-level Rust extraction add `--focus src/lib.rs:function_name` to the initial combined scan.
Use `--against before.json` on the after scan. The reference supplies the focus automatically.
Keep the original signature and surrounding bytes. Place plain private helpers inside the replacement, preferably after the original function.
The guard accepts plain comments and `#[inline]`. It rejects unrelated measured file changes and new public helpers.
Review attributes and macro effects manually. Check reported peaks against limits, including nested closures.
