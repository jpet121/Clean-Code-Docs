# Historical validation

These synthetic trials used the [original skill](https://github.com/jpet121/clean-code-docs/blob/7f7b916be45cae1b0a79334741e38462c25df4f0/SKILL.md) on 2026-12-14.
They do not establish performance of the revised instructions.
Use only `SKILL.md` for routine cleanup.

## Maintained source totals

| Project | Bytes before | Bytes after | Reduction |
| --- | ---: | ---: | ---: |
| Python | 6,060 | 4,348 | 28.3% |
| Rust | 6,258 | 4,265 | 31.8% |
| Mixed | 11,115 | 8,678 | 21.9% |

Totals include code, tests, docs and other files.
Consult [raw measurements](assets/results.json) for callable details and the original skill hash.
Use the [trial archive](validation/trials.zip) for reproduction, transcripts and source hashes.

## Behavior checks

| Environment | Tests | Additional comparisons |
| --- | --- | --- |
| Python 3.14.5 | 5 | 130 inputs |
| Windows GNU Rust and Cargo 1.100.1 | 3 | 101 inputs |
| Mixed | 3 Rust and 7 Python integration | 102 CLI and 10 adapter cases |

Trials preserved test bytes, embedded Rust tests, quoted input, requirements, Unicode handling, errors and public interfaces.
Mixed R3 and R14 governed CLI and Option behavior. R2's library clause did not apply.
The optional formatter was unavailable.

## Source breakdown

Counts include provenance growth and embedded tests within implementation files.
They exclude compilers, environments, targets, Git internals, outputs and recovery archives.
LF endings stayed unchanged. These measurements cover source size only.

| Mode | Category | Bytes before | Bytes after | Lines before | Lines after | Files before/after | Functions before/after |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Python | code | 1549 | 586 | 67 | 32 | 1/1 | 4/1 |
| Python | tests | 1374 | 1374 | 56 | 56 | 1/1 | 5/5 |
| Python | docs | 2857 | 1953 | 62 | 52 | 3/3 | 0/0 |
| Python | other | 280 | 435 | 7 | 9 | 5/3 | 0/0 |
| Rust | code | 1905 | 658 | 98 | 33 | 1/1 | 4/3 |
| Rust | tests | 1077 | 1077 | 49 | 49 | 1/1 | 3/3 |
| Rust | docs | 2771 | 1867 | 62 | 54 | 3/3 | 0/0 |
| Rust | other | 505 | 663 | 18 | 20 | 7/5 | 0/0 |
| Mixed | code | 4897 | 3289 | 201 | 127 | 2/2 | 12/6 |
| Mixed | tests | 2124 | 2124 | 52 | 52 | 1/1 | 8/8 |
| Mixed | docs | 3591 | 2672 | 73 | 63 | 3/3 | 0/0 |
| Mixed | other | 503 | 593 | 18 | 18 | 7/5 | 0/0 |

## Measurement limits

See the original skill for callable spans, nesting, complexity, prose and symmetric duplicate scoring.
Each comprehension generator adds one nesting level. Filters count as decisions within that scope.
Review covered resolved reuse, required callbacks, native test discovery, reachability, compatibility pointers and lossless debug consolidation.
The cleaned trials retained required entrypoints and removed seeded wrappers, unused arguments, dead functions and unnecessary classes.
Review found no remaining scoped ceiling, duplicate, depth, orphan, indexed artifact or prose violations.
Recheck supported syntax, protected contracts, integrations and tests on every new project.

View [code](assets/code-cleanup.svg), [prose](assets/docs-cleanup.svg) or [source size](assets/source-size.svg).
