# Clean Code Docs

Simplify Python and Rust projects. Compare both copies, rerun the original tests and review every finding before accepting changes.

Give your coding agent [SKILL.md](SKILL.md). Use Python 3.10 or newer.
For Rust, install [the parsers](requirements-rust.txt) in a private virtual environment.

## Compare two copies

Back up your project. Run outside both copies and choose a fresh output folder for every attempt.
Keep reports private. They contain paths, findings and test output.

```sh
python compare.py original edited evidence
```

Open `evidence/index.html` for the dashboard and `evidence/comparison.json` for details.
Scanning reads files without importing project code. Large binaries can slow comparisons.
Review exclusions for Git, environments, caches, targets, dependencies and archives.
Resolve links and permission errors before retrying.

## Run tests on trusted copies

Review both projects and every command first. Commands can change files and access your account.
Save argument lists in `checks.json`. Each runs from the project root in order without a shell.

```json
[["{python}", "-B", "-m", "unittest", "discover", "-v"]]
```

```sh
python compare.py original edited evidence-with-tests --trusted checks.json
```

Use `{python}` for this interpreter and `{root}` for each copy.
For Rust use `["cargo","test","--locked","--offline"]`. Add integration commands for mixed projects.
The tool compares recognized verbose unittest, pytest and Cargo test lines. Review unmatched output and skip reasons manually.

## Review every finding

Comparison writes `review.json` automatically and always stops before acceptance.

- Exit 1 blocks delivery after a failed command, changed tests or protected changes.
- Exit 2 indicates invalid inputs or evidence.
- Exit 3 means measurements only or review pending. Only comparisons with trusted checks can advance.

Open the checklist in the tested evidence folder. Inspect every flagged location in both copies, including tests.
Set each decision to `keep` for justified code or `exception` for an approved deviation.
Use `fixed` only for original findings resolved in the edited copy.
Explain each decision in `reason` with specific evidence. Preserve the order and all other fields.

Use only trusted evidence. Keep both copies, reports and logs in place.

```sh
python review.py evidence-with-tests --check
```

Only this command can accept a comparison with exit 0. Run it even when the checklist is empty.
It checks decisions, rescans both copies and verifies test logs without rerunning commands.
The original dashboard records the comparison stage. Save the final command output separately.
Recheck before delivery. After changes, repeat the comparison and review in a fresh folder.
Independently confirm test coverage, reasons, approvals and excluded files. Focused checks alone cannot authorize delivery.

## Interpret the report

Counts use physical lines and bytes. Callable complexity starts at one and increases with branches and short-circuit decisions.
Review syntax estimates for conditional Rust, macros, closures, Python annotations and comprehensions. Documentation counts are estimates.
Similarity compares decoded lines for text and bytes otherwise. Both directions count. The cutoff is strictly above 80%.

See [focused checks](FOCUS.md) for scoped edits, feature profiles, generated Rust and pytest evidence.
