# Clean code and docs

Clean a working Python, Rust or mixed project before delivery.
Preserve behavior and original tests. See measured changes in code, prose and source size.

## Start

Download [SKILL.md](SKILL.md) alone and give a coding agent file and command access.
Use this prompt.

```text
Read /path/to/clean-code-docs/SKILL.md and clean /path/to/my-project.
Run the tests and show the before-and-after dashboard.
```

Alternatively, install this folder through your agent's skill installer and invoke `$clean-code-docs`.
Supply the project's compilers and test runners. Mixed builds require both suites and their integration path.
The skill needs no companion tools or BUILD folder.
Keep originals, recovery copies, private jobs, environments and run outputs outside public releases.

## Historical examples

See [trial totals and limitations](VALIDATION.md) for three synthetic projects tested with the original skill.
Open individual charts for details. Verify each new project's contracts and behavior independently.

![Before-and-after code length, complexity, and nesting by callable](assets/code-cleanup.svg)

![Before-and-after longest sentence by document](assets/docs-cleanup.svg)

![Source size separated into code, tests, docs, and other files](assets/source-size.svg)

Use the [MIT license](LICENSE) for this distribution.
