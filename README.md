# Clean code and docs

Tighten a working build without breaking its behavior, requirements, or tests.
Use one standalone [SKILL.md](SKILL.md) with a capable file-access coding agent.
Finish with measured code and prose visuals, plus actual test results.

## Start

Download `SKILL.md` alone, or clone this repository for the examples and validation evidence.
Open your project in an agent with file access and command execution.
Supply this prompt:

```text
Read /path/to/clean-code-docs/SKILL.md.
Clean /path/to/my-project as the final build step.
Preserve functionality, original assertions, requirement meaning, and required interfaces.
Run the existing tests and show the before-and-after visual dashboard.
```

Alternatively, install the folder through your agent's skill installer and invoke `$clean-code-docs`.
Use the existing project compilers and test runners.
Choose Python only, Rust only, or Python + Rust from the actual solution and language mandates.
Run both suites and their real integration path for mixed projects.
Expect no Python package, Rust binary, custom auditor, or BUILD folder dependency from this skill itself.

## See the cleanup

Inspect these measured, synthetic Python, Rust, and mixed-project trials.
Compare every original assertion against the cleaned build; preserve the original test sources.
Read [validation scope and reproduction](VALIDATION.md) before interpreting these results.

![Before-and-after code length, complexity, and nesting by callable](assets/code-cleanup.svg)

![Before-and-after longest sentence by document](assets/docs-cleanup.svg)

![Source size separated into code, tests, docs, and other files](assets/source-size.svg)

Inspect [the measured values](assets/results.json) and [the reproducible trial bundle](validation/trials.zip).
Treat these examples as bounded evidence; verify your own project's behavior and supported syntax.

## Keep the hard targets

Apply the full thresholds, counting profile, protection rules, and visual requirements from `SKILL.md`.
Remove dead code, unused arguments, redundant wrappers, duplicate content, orphaned files, and indexed build exhaust.
Keep substantive classes, required invariants, and necessary integration boundaries.
Report genuine contract conflicts and unavailable checks explicitly.
Separate compliance from actual reduction; claim bloat elimination only when measured code/docs and total source shrink.
Keep tests, documentation, and other-file growth visible alongside code savings.

## Fit the workflow

Run this step after the build works and before delivery or release.
Keep original sources, recovery copies, private jobs, environments, and run outputs outside public source publication.
Use [Requirements Tasker](https://github.com/jpet121/Requirements-Tasker),
[Simplest Solution Tasker](https://github.com/jpet121/Simplest-Solution-Tasker),
and [Human Workflow Tasker](https://github.com/jpet121/Human-Workflow-Tasker) for the preceding stages when useful.
Use this skill independently when those stages already exist elsewhere.

Use the [MIT license](LICENSE) for this distribution.
