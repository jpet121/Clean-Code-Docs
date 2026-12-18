# Focused Python checks

Use only trusted UTF-8 projects with approved imports and test discovery. The helper runs project code with your interpreter.
Use LF or CRLF. Preserve signatures and docstrings. Edit only bodies and contiguous undecorated private helpers.
Review defaults, annotations, name collisions, dispatch, semantics, errors, rule exceptions and file categories including tests.py.

## Capture and compare
Back up sources. Start outside the project in a fresh evidence directory. Keep failed attempts and logs.
Choose one baseline command. Use a project-relative unittest directory (default `.`) or authorized serial pytest.
```
python3 -B python_focus.py PROJECT --trusted --focus module.py:function --tests DIR
```

For pytest methods, use the qualified name.
```
python3 -B python_focus.py PROJECT --trusted --pytest --focus src/store.py:Store.get
```

Add `--show-focus` to print trusted declarations and line spans privately.
After editing, keep the same environment, imports, plugins and tool files. The command inherits runner and selection.
```
python3 -B python_focus.py PROJECT --trusted --after "Manual findings"
```
Keep both JSON snapshots beside report.html. They retain full lists.
HTML shows counts and ordered SHA256 digests for lists exceeding 250 entries.

## Test coverage
Require all unittest cases to pass. Use manual checks for unittest skips, additional suites or other runners.
Pytest enforces strict configuration and markers without cacheprovider. Select `--config pytest.ini` or restrict coverage explicitly with `--markers expression`.
Confirm required coverage. Inspect skips, xfails, deselections and warnings. Require at least one pass.
Failures, unexpected passes and changed outcome records block verification. Compare multiplicity, outcomes and skip reasons. Review order changes separately.
Use manual checks for distributed runs, retries and unsupported plugins.

## Extract a returning branch

For a trusted instance method beginning with a returning if branch, preview with the following command.
```
python3 -B extract_branch.py PROJECT _helper
```
Add `--write` only for authorized edits. Keep backups and run all after checks.
Review stack sensitivity, instance dispatch, annotation evaluation, hidden name conflicts and single-use exceptions.
The tool compares moved statements and the reconstructed method using Python syntax trees. This cannot guarantee behavioral equivalence.
Keep leading comments before the first statement intact. Use manual edits for unsupported forms.

## Multiple files and prose

Add one target per additional module with `--also module.py:function`. Include plain documentation paragraphs with `--doc README.md:3-10`.
Repeat these options for separate files. Select entire paragraphs using inclusive baseline line numbers.
Keep inline literals, surrounding text and all other files fixed. Review meaning, references and formatting manually.
Run the usual after command with only manual findings.

## Several changes per file

Add `--batch` before editing. Repeat `--also` and `--doc` for disjoint bodies and fixed-line Markdown paragraphs.
Combine `--focus a.py:first --also a.py:second --also b.py:helper --doc GUIDE.md:3-4 --doc GUIDE.md:8-9`.
Change every selection. Keep declarations, docstrings, gaps, inline literals and local link destinations intact.
Use simple inline links to files with optional lowercase heading anchors. Avoid fenced documents.
The tool compares direct call counts for selected functions imported with `from .module import name`.
Review aliasing, shadowing, argument order, dynamic dispatch, anchors and behavior separately.
