# Clean Code and Docs

Apply clean code practices to Python and Rust projects by checking test results, documentation and project size before accepting edits.

**Who it helps**

Maintainers preparing a working project for delivery.

## Why it matters

Shorter code can still change behavior.

The before and after report pairs size changes with test evidence.

## Quick start

Use a coding agent with file and command access and the project’s test tools.

1. Give the agent [SKILL.md](SKILL.md) and your project path.
2. Ask it to run the tests and show the comparison dashboard.

**Expected result**

You can review changes to code, prose and size alongside test results.

## Limits

Mixed projects require both toolchains. Size alone cannot establish quality.

## Help

Check the measurement scope below before interpreting the totals.

## Start
Give your coding agent [SKILL.md](SKILL.md), file access and command access.
```text
Read /path/to/clean-code-docs/SKILL.md and clean /path/to/my-project.
Run the tests and show the before-and-after dashboard.
```
Alternatively, install this folder with your agent’s skill installer and invoke `$clean-code-docs`.
Supply compilers and test runners. Mixed builds require both suites and integration checks.
The skill works alone without a BUILD folder. Keep originals, backups, private jobs, environments and outputs outside public releases.

## Optional tools
Keep helpers beside the skill. Use [measure.py](measure.py) with Python 3.10+ for offline metrics and HTML charts.
Follow [Python checks](PYTHON.md) for targeted edits, linked Markdown and test comparisons.
For trusted Rust builds, use [expand.py](expand.py) with [Rust setup and counting rules](RUST.md).
Compare workspace features, macro registrations, generated outputs and compiler tokens. See [focused checks](FOCUS.md) for scope and build reuse.

## Measurement scope

Use the helper on a reviewed, readable project copy. It never executes project code or tests.
It reads regular files into memory and checks pairs of normalized lines or binary bytes.
It skips Git metadata, common environments, build targets, caches and archives. Confirm exclusions before relying on totals.
It rejects symlinks. Review aliases, external records and generated files separately.
It treats Markdown and reStructuredText as docs. Review embedded tests, file roles, Markdown boundaries and Python AST counts.
Review flagged Rust syntax and macros. Keep the report private whenever its transcripts, paths or metadata contain sensitive material.
Check the command exit status before opening a redirected report.

## Historical examples

See [trial totals and limitations](VALIDATION.md) for three synthetic projects tested with the original skill.
Open individual charts for details. Verify each new project's contracts and behavior independently.

![Before-and-after code length, complexity, and nesting by callable](assets/code-cleanup.svg)

![Before-and-after longest sentence by document](assets/docs-cleanup.svg)

![Source size separated into code, tests, docs, and other files](assets/source-size.svg)

Use the [MIT license](LICENSE) for this distribution.
