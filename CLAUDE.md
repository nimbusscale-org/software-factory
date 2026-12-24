# Software factory

## Doc map

| Doc | Path |
|---|---|
| Doc standards | `plugins/standards/skills/standards/` |
| Functional spec | `docs/functional-spec.md` |
| Technical spec | `docs/technical-spec.md` |
| Blueprints | `docs/blueprints/` |
| Spec notes: decisions with no spec home yet | `docs/blueprints/factory-spec-notes.md` |
| Factory overview, as built (rebuild with `/factory-overview`) | `docs/factory-overview.html` |
| Doc check script | `plugins/standards/skills/standards/check_docs.py` |
| Test check script | `plugins/standards/skills/standards/check_tests.py` |
| Code check script | `tools/check-code.sh` |
| GitHub standards | `plugins/standards/skills/standards/github.md` |
| Review rubric | `src/software_factory/prompts/review-rubric.md` |
| Code comment standards | `plugins/standards/skills/standards/code-comments.md` |
| Test standards | `plugins/standards/skills/standards/tests.md` |
| Eval how-to | `evals/README.md` |
| App server how-to | `app-server/setting-up.md` |

Before you write, change or review a doc, or code that a doc describes, read
`plugins/standards/skills/standards/SKILL.md`. If you can't find the standards, stop and say so in
your report. Don't write the docs from memory of them.

Work that changes the Python code in `src/` is done only when `bash tools/check-code.sh` passes.

Before you start work on an issue, write, update or close an issue, name a branch, or write a PR's
title or description, read `plugins/standards/skills/standards/github.md`.

Before you add, change or delete a code comment, move code that has comments, write or change a
prompt, or review a change that does, read `plugins/standards/skills/standards/code-comments.md`.

Before you write or change a test, read `plugins/standards/skills/standards/tests.md`.

Before you add an eval case, or write an issue or plan that adds one, read "When to add an eval
case" in `evals/README.md`.

## Work that's needed later

Don't open an issue for work that's only needed later, such as a follow-up in another repo, since
it goes out of date before it's picked up. Post a comment on the issue it depends on instead,
saying what's needed and when to open its issue. Open the issue when the work is picked up. This
doesn't apply to the parts of a split issue, which `github.md` says to open up front.

## Branches

Several sessions often work in this checkout at once. Make each branch in a worktree of your own,
such as with `git worktree add <path> -b <branch> origin/main`. Never switch branches in the shared
checkout, since every other session there moves onto your branch. GitHub deletes a PR's branch
when the PR merges, so after a merge, remove only your worktree and your local branch.

## Other projects in the factory's docs

The factory's specs and code comments don't name the projects it runs on, such as Dust Law. Write
the general point instead, such as "the projects the factory runs on need Node 24". The spec notes,
blueprints and research docs can name them.

## The factory overview

It isn't an issue when `docs/factory-overview.html` is out of date. The owner has it updated with
`/factory-overview` before they view it. So in any other work, don't update it, check it against the
code or the specs, or report that it differs from them.

## The board

When the labels or the board differ from `factory.toml` or `board/board.toml`, such as after a PR
changes them, run `uv run set-up-board` without asking. Run it with `--check` first to see what it
will change. It also updates the other repos the factory sets up, which is expected.

## Memory

Memory stays on one machine, and subagents never see it, so most rules belong in a doc instead.

- Before you save a memory, ask where the rule belongs. A rule for how the factory works goes in
  the standards or the specs. A rule for how we build the factory goes in this file. A decision
  with no spec home yet goes in the spec notes. If it has a home like that, propose the exact
  wording to me instead of saving it.
- Save a memory only when nothing else fits yet, such as a new direction the docs don't cover yet,
  or a fact about this machine. Tell me in one sentence that you saved it.
- When a memory's rule lands in a doc, delete the memory in the same change.

## Trying the work

The owner doesn't try the factory's own work. The agent tries it in the owner's place, as "When the
owner declines" in `github.md` says.

## While a run goes

While a factory run goes, start the next piece of work we've agreed on that doesn't need the run's
result. Don't wait for the run to end first.
