---
status: active
retired:
issues: [516]
---

# Checking which files the planner changed

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans a check, before the plan command pushes the planner's changes (FR-406-32), that the
planner changed only the files FR-406-3 lets it change: the blueprint the PR changes and the
project's specs.

## Why

The planner has Edit and Write with no limit on paths. Only its prompt keeps it to the blueprint
and the specs. A planner that edits code, a test or a prompt pushes that change to the PR's branch
with the rest, and nothing tells the owner.

## The check

Before the push, the workflow lists the files the planner's changes add, change or delete, and
compares them with the files FR-406-3 allows.

## Still open

- Which paths count as "the project's specs": the two spec files only, or anything under `docs/`.
- What the plan command does when the planner changed a file it may not: drop those changes and
  push the rest, push nothing, or push it all and say so in the comment.
- Whether a file the planner renamed or deleted counts as a change to that file.
- How the comment on the PR tells the owner about it.

## Phase 1. The check

Add the check before the push, with a test for each case above.

Done when the tests pass.
