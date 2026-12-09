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

A blueprint is retired in the session of the interactive issue its build is done under, as "An
interactive issue" in `github.md` says. That's the parent of the task issues that build it, or,
when one task issue builds it, the interactive issue that sent that task issue to the factory. This
is the issue that retires the blueprint.

*Why:* retiring needs the owner's call on each part of the plan that wasn't built, and the owner is
in that session. A run has no one to ask.

It's retired when all of these hold:

- Each item that new code elsewhere could break is in the technical spec, sorted by the questions
  in "Which doc a fact goes in" in `project-docs.md`.
- Each rule about one object is a code comment or a test.
- Each rule a check can enforce is a check, such as a lint rule for imports.
- Its data and settings, such as a list of items and their weights, are in the files the code
  reads.
- Each thing the blueprint plans is on the default branch, or the owner agreed to leave it out.
- Every issue in `issues` is closed, except the issue that retires the blueprint.
- The doc is archived, frozen, with `status: retired` and the date in `retired`.

*Why:* each task issue's run checks only its own task, so a step of the plan that no task picked up
shows only when the plan is checked against the default branch. The issue that retires the
blueprint is still open while it does so, since it closes only once the blueprint is retired.
