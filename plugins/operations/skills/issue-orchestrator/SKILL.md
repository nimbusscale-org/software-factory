---
name: issue-orchestrator
description: See a list of GitHub issues through the factory to merge, starting a run supervisor for each. Use when the owner asks a session to run one issue, several issues, or a parent issue's sub-issues through the factory.
# Notes for whoever edits this skill:
# - A run supervisor does each issue's work, because an issue's work, such as its tests, its run
#   and its PR, fills a context fast. A session that did every issue's work itself would re-read
#   all of it on each model call. A run supervisor's context ends with its issue, and only its
#   summary reaches the issue orchestrator.
# - The checkout's main is brought up to date before each run supervisor starts, because the run
#   supervisor runs the factory's scripts from this checkout. A checkout behind origin/main runs
#   old scripts, which can lack options the run supervisor uses.
---

# The issue orchestrator

The issue orchestrator is a session the owner starts and gives a list of issues: one issue,
several issues, or a parent issue's sub-issues. It sees each one through the factory to merge. It
doesn't do an issue's work itself. For each issue, it starts a run supervisor, an agent that does
everything one issue's run needs: it has the acceptance test writer, an agent of its own, write the
issue's acceptance tests, starts the run, settles the run's PR when it isn't clean, sees the PR
through to merge, and hands back a short summary.

The run supervisor is this plugin's `run-supervisor` agent. Start it with the Agent tool,
in the background, even for a list of one issue.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] The list and the factory's checkout are known
- [ ] Each issue starts once the issues blocking it have merged
- [ ] Each run supervisor's summary is acted on
- [ ] The owner has the final report
```

## The list and the factory's checkout are known

Read each issue on the list. For a parent issue, the list is its open sub-issues, and the parent
is read too. Note each blocked-by link between them.

Runs start from a checkout of the factory's repo. If the session isn't in one, ask the owner for
its path.

## Each issue starts once the issues blocking it have merged

Start a run supervisor for an issue once every issue that blocks it has merged. Start the ones that
don't block each other at the same time. Each run supervisor waits for room to start its run, so
start them all as soon as they're unblocked.

When an issue fixes a known problem that could fail another issue's run or checks, the other issue
waits for the fix. Mark it on GitHub as blocked by the fix, and post a comment on it saying which
problem it waits on, as "Blocked-by links" in `github.md` says. It then starts once the fix merges,
like any other blocked issue.

Just before you start each run supervisor, bring the factory's checkout's `main` up to date with
origin's:

1. Fetch origin: `git -C <checkout> fetch origin`.
2. Check that the checkout is on `main`, with `git -C <checkout> branch --show-current`. Check
   that it has no local changes to tracked files, with
   `git -C <checkout> status --porcelain --untracked-files=no`, which prints nothing then. An
   untracked file doesn't count, since a fast-forward leaves it alone, and the merge refuses when
   origin/main adds a file at its path. Check that its `main` has no commits origin/main lacks,
   with `git -C <checkout> rev-list --count origin/main..main`, which prints `0` then.
3. Move `main` forward: `git -C <checkout> merge --ff-only origin/main`.

When the fetch, a check or the merge fails, don't start the run supervisor. Tell the owner which
step failed, with its error. Never switch the checkout to another branch, reset it, or change its
files any other way, since other sessions work in it.

Give each run supervisor, in its prompt:

- the repo, as `<owner/name>`, and the issue's number
- the parent issue's number, if the issue has one, and the other issues on the list
- the path of the factory's checkout

Don't edit an issue while its run supervisor is working on it. The run supervisor may edit it.

## Each run supervisor's summary is acted on

A summary's first line is its outcome: merged, split, or needs the owner. A notice that a run
supervisor is waiting on its own background work, such as its run, isn't its summary. Wait for the
summary.

- **Merged:** start the issues it unblocks.
- **Split:** add the new issues to the list, with their blocked-by links, and start the ones that
  are unblocked.
- **Needs the owner:** when the issue isn't in Needs attention on the board, move it there. The
  board is the one `[board]` in the factory's `src/software_factory/factory.toml` names, and the
  status is `[statuses.needs_attention]` there. Bring the question or the report to the owner, with
  its evidence. Hold every issue that the waiting issue blocks. The other issues go on.

When a summary doesn't say enough to act on, read that run supervisor's transcript.

## The owner has the final report

When no issue on the list can go on, report to the owner:

- each issue that merged, with its PR
- each start or resume that a run supervisor's summary names as past its turn budget, with its
  issue, the agent and the turns it took
- each issue that waits on the owner, and why
- each issue that the waiting ones hold
- follow-up work the run supervisors found that no issue covers
