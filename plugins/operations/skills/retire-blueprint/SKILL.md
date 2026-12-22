---
name: retire-blueprint
description: Retire one blueprint, checking its plan against what was built. Use when the issue orchestrator's list has finished a blueprint's build, or when the owner asks to retire a blueprint.
#
# Which parts of the skill meet which items:
# - "Each missing thing is settled" meets FR-691-2 and FR-691-6.
# - "The PR is merged" meets FR-691-3. Starting the waiting script again at most once when nothing is
#   wrong meets FR-688-4, and telling the owner when the wait runs out again meets FR-688-5.
#
# The line `waited 60 minutes` in "The PR is merged" restates TR-688-1.
#
# Notes for whoever edits this skill:
# - Retiring is a skill, not an agent, because it can need the owner's call on a thing the plan has
#   that wasn't built, and a subagent can't ask the owner.
# - A run can't retire a blueprint, because a run can't load this skill (AD-432-1).
---

# Retiring a blueprint

This skill retires one blueprint, as "Retiring" in `blueprints.md` says. That section also says
which issue retires the blueprint, called the retiring issue here. `blueprints.md` and `github.md`
are files of the factory standards, which this session gets from the path the repo's CLAUDE.md
gives, else from the standards plugin's skill.

Either the issue orchestrator loads this skill, or the owner asks for it. When a step has something
for the owner, the issue orchestrator puts it in its final report. A session the owner asked tells
the owner right away.

The steps go in order. When a step says to stop, the blueprint stays active. To go on later, untick
the checklist below and start again from the first step.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] Nothing else has to be done first
- [ ] The missing things are posted
- [ ] Each missing thing is settled
- [ ] The PR is open
- [ ] The PR is merged
```

## Nothing else has to be done first

Fetch origin, and read the blueprint's `issues` front matter field on origin's default branch. See
each issue's state with `gh issue view <number> --repo <owner/name> --json state`, leaving out the
retiring issue. When an issue is open, stop. Tell the owner the blueprint is still active, and which issues are open.

Read the retiring issue. When it says something has to be done before the blueprint retires, such as
a check against the real system, and nothing shows it's done, stop, and tell the owner what's left.

## The missing things are posted

Read the blueprint in full. Check these against origin's default branch, by reading its files and
searching them:

- Each thing the blueprint plans, such as a file, a behavior, a check or a step.
- Each condition under "Retiring" in `blueprints.md` that says where the blueprint's facts have to
  be, such as in the technical spec, a code comment, a check or the files the code reads.

List each thing the default branch doesn't have, with where the blueprint has it, by its heading.
Leave out what "The owner's decisions" in the retiring issue's body says to leave out.

Post the list as a comment on the retiring issue, even when it's empty, so the owner sees what was
checked.

## Each missing thing is settled

When the list is empty, go on to the next step. Otherwise, sort each thing on it:

- **It's clear.** The docs and the owner's decisions say what to build, and nothing suggests it was
  left out on purpose, such as a merged PR that says it did the work another way. Don't ask the
  owner whether to do it. Open a task issue for it, as `github.md` says, as a sub-issue of the
  retiring issue. Put things that fit in one run together in one issue. Add its number to the
  blueprint's `issues`, in a PR that changes nothing else, and merge that PR as "The PR is merged"
  says.
- **It's not clear.** What to build is open, or it may have been left out on purpose. A thing that's
  still missing after an issue this step opened for it has merged goes here too. Ask the owner
  whether it's new work or left out, with what you found and what you recommend.

When you opened an issue, it goes through the factory. The issue orchestrator adds it to its list. A
session the owner asked loads this plugin's `issue-orchestrator` skill, with the new issues as its
list.

Then stop, until each new issue has merged and the owner has answered each question. Add each answer
to the retiring issue's body, as "The owner's decisions" in `github.md` says, since an answer to
leave a thing out is what lets the blueprint retire without it.

## The PR is open

In a worktree of your own, set the blueprint's `status` to `retired` and its `retired` to today's
date. Change nothing else. Open the PR, as `github.md` says. Its description's first line is
`Part of #<number>`, for the retiring issue.

## The PR is merged

Merge the PR without asking the owner. Whether its base branch requires the merge queue is the PR's
`isMergeQueueEnabled`:

```bash
gh api graphql -f query='query($owner: String!, $name: String!, $number: Int!) { repository(owner: $owner, name: $name) { pullRequest(number: $number) { isMergeQueueEnabled } } }' -F owner=<owner> -F name=<name> -F number=<PR number>
```

When it's `true`, add the PR to the merge queue:

```bash
gh pr merge <number> --repo <owner/name>
```

From a checkout of the factory's repo, start the waiting script in the background, and don't look at
the PR until the script ends:

```bash
uv run wait-for-merge <owner/name> <PR number>
```

The last line of its output says how the wait ended. On `checks passed`, which comes only on a branch
that doesn't require the merge queue, merge the PR, then check that it merged:

```bash
gh pr merge <number> --merge --repo <owner/name>
```

On `waited 60 minutes`, find out why the PR hasn't merged. When nothing is wrong and the PR is still
on its way to merge, such as in the merge queue with its checks running, start the waiting script
again, at most once for each PR. When the wait runs out again with nothing wrong, leave the PR open, and tell the
owner it hasn't merged yet, with what you found.

On any other line but `merged`, when something is wrong after `waited 60 minutes`, or when the script
ends with an error, find out why. Fix it when the fix changes only the blueprint. Otherwise leave the
PR open, and tell the owner what stopped it.
