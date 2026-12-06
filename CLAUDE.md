# Software factory

## Doc map

| Doc | Path |
|---|---|
| Doc standards | `plugin/skills/standards/` |
| Functional spec | `docs/functional-spec.md` |
| Technical spec | `docs/technical-spec.md` |
| Blueprints | `docs/blueprints/` |
| Factory overview, as built (rebuild with `/factory-overview`) | `docs/factory-overview.html` |
| Doc check script | `plugin/skills/standards/check_docs.py` |
| Test check script | `plugin/skills/standards/check_tests.py` |
| Code check script | `tools/check-code.sh` |
| GitHub standards | `plugin/skills/standards/github.md` |
| Review rubric | `src/software_factory/prompts/review-rubric.md` |
| Code comment standards | `plugin/skills/standards/code-comments.md` |
| Test standards | `plugin/skills/standards/tests.md` |
| Eval how-to | `evals/README.md` |

Before you write, change or review a doc, or code that a doc describes, read
`plugin/skills/standards/SKILL.md`. If you can't find the standards, stop and say so in your report.
Don't write the docs from memory of them.

Work that changes the Python code in `src/` is done only when `bash tools/check-code.sh` passes.

Before you start work on an issue, write, update or close an issue, name a branch, or write a PR's
title or description, read `plugin/skills/standards/github.md`.

Before you add, change or delete a code comment, move code that has comments, or review a change
that does, read `plugin/skills/standards/code-comments.md`.

Before you write or change a test, read `plugin/skills/standards/tests.md`.

Before you add an eval case, or write an issue or plan that adds one, read "When to add an eval
case" in `evals/README.md`.

## Work that's needed later

Don't open an issue for work that's only needed later, such as a follow-up in another repo. Post a
comment on the issue it depends on instead, saying what's needed and when to open its issue. Open
the issue when the work is picked up. This doesn't apply to the parts of a split issue, which
`github.md` says to open up front.

*Why:* an issue opened early goes out of date by the time it's picked up, because things change in
between.
