---
name: retire-blueprint
description: Retire one blueprint, checking its plan against what was built. Use in the session of the interactive issue a blueprint's build is done under, when the owner asks to retire the blueprint.
#
# Notes for whoever edits this skill:
# - Retiring is a skill, not an agent, because it needs the owner's call on each thing the plan has
#   that wasn't built, and a subagent can't ask the owner.
# - A run can't retire a blueprint, because a run can't load this skill (AD-432-1).
---

# Retiring a blueprint

This skill retires one blueprint, in the session of the issue that retires it, as "Retiring" in
`blueprints.md` says. That issue is the session's issue. `blueprints.md` and `github.md` are files
of the factory standards, which this session gets from the path the repo's CLAUDE.md gives, else
from the standards plugin's skill.

The steps go in order. A step that stops waits for the owner. Once the owner says to go on, untick
the checklist below and start again from the first step.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] Every issue in `issues` is closed, apart from the session's issue
- [ ] The things the plan has that the default branch lacks are posted
- [ ] The owner has settled each thing
- [ ] The rest of "Retiring" holds
- [ ] The PR is open
```

## Every issue in `issues` is closed, apart from the session's issue

Read the blueprint's `issues` front matter field. See each issue's state with
`gh issue view <number> --repo <owner/name> --json state`, leaving out the session's issue. When an
issue is open, stop, and tell the owner which issues are open.

## The things the plan has that the default branch lacks are posted

Fetch origin, and read the blueprint in full. Check each thing it plans, such as a file, a
behavior, a check or a step, against origin's default branch, by reading its files and searching
them. List each thing the default branch doesn't have, with where the blueprint plans it, by its
heading.

Post the list as a comment on the session's issue, even when it's empty, so the owner sees what was
checked.

## The owner has settled each thing

Ask the owner about each thing on the list that "The owner's decisions" in the session's issue's
body doesn't already settle: is it new work, or is it left out? Add each answer to
the session's issue's body, as "The owner's decisions" in `github.md` says, since an answer to leave
a thing out is what lets the blueprint retire without it.

For each thing that's new work, open an issue for it, as `github.md` says, and add its number to the
blueprint's `issues`, as "An issue that follows a blueprint" there says. Then stop until the new
work is done.

## The rest of "Retiring" holds

Do the rest of what "Retiring" in `blueprints.md` asks, until each of its conditions holds.

## The PR is open

Open the PR, as `github.md` says. Its description's first line is `Part of #<number>`, for the
session's issue.
