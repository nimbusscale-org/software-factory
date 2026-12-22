<!-- Restates FR-691-1, FR-691-2 and FR-691-3 for projects, which can't read the factory's specs. -->

# Blueprints

The standards for a blueprint: what it holds, and how it changes. The questions in "Which doc a
fact goes in", in `project-docs.md` in this folder, decide which facts go in one.

Read by the agents building the code it describes. It holds whatever is useful to build from
before the code exists, and nothing is ruled out. It can link to other docs, but other docs don't
link to it, since it's archived once the code is built. It's edited freely until then. It never
names a skill, since skills change and are used in other projects.

## Status

A blueprint opens with front matter that says whether it's still the plan to build from, and
which issues follow it:

```yaml
---
status: active
retired:
issues: [116, 160]
---
```

`status` is `active` until the blueprint retires, then `retired`. `retired` is empty until then,
then the date it retired, such as `2026-11-18`.

`issues` lists the number of each issue that follows the blueprint, in the repo the blueprint is
in. It's `[]` until the first such issue is opened. Where the work stands is in those issues'
states, not in the doc.

The status is about the doc only. It never tracks progress through the work, such as "phase 3
done". Progress is about the work in progress, so it goes in the commit message, as question 1 in
"Which doc a fact goes in" says.

## Retiring

A blueprint is retired under the interactive issue its build is done under, as "An interactive
issue" in `github.md` says. That's the parent of the task issues that build it, or, when one task
issue builds it, the interactive issue that sent that task issue to the factory. This is the issue
that retires the blueprint.

Once no issue on its list can go on, the issue orchestrator retires each blueprint that an issue on
its list follows, without waiting for the owner to ask. A session on the issue that retires the
blueprint does it when the owner asks. A run never does.

*Why:* retiring can need the owner's call on a thing the blueprint plans that wasn't built, and a
run can't ask the owner.

It's retired when all of these hold:

- Each item that new code elsewhere could break is in the technical spec, sorted by the questions
  in "Which doc a fact goes in" in `project-docs.md`.
- Each rule about one object is a code comment or a test.
- Each rule a check can enforce is a check, such as a lint rule for imports.
- Its data and settings, such as a list of items and their weights, are in the files the code
  reads.
- Each thing the blueprint plans is on the default branch, or the owner agreed to leave it out.
- Every issue in `issues` is closed, except the issue that retires the blueprint.
- Each thing that the issue that retires the blueprint says to do before it's retired is done, such
  as a check against the real system.
- The doc is archived, frozen, with `status: retired` and the date in `retired`.

*Why:* each task issue's run checks only its own task, so a thing the blueprint plans that no task
picked up shows only when the plan is checked against the default branch. The issue that retires the
blueprint is still open while it does so, since it closes only once the blueprint is retired.

Something can still be missing once every other issue is closed: a thing the blueprint plans, or a
fact that isn't in its home yet, as the conditions on where its facts go ask. When the docs and the
owner's decisions make clear what to build, and nothing suggests it was left out on purpose, the
agent that retires the blueprint opens a task issue for it and sends it through the factory, without
asking the owner. Otherwise the owner decides. The owner also decides when it's still missing after
that task issue has merged.

*Why:* asking the owner about work that clearly should be done only holds it up.

The PR that retires the blueprint changes only the blueprint. The agent that opened it merges it once
every required check on it passes, without waiting for the owner.

*Why:* any work that was missing has already gone through the factory, so the PR holds nothing for
the owner to check.
