---
name: issue-orchestrator
description: See a list of GitHub issues through the factory to merge, starting a run supervisor for each. Use when the owner asks a session to run one issue, several issues, or a parent issue's sub-issues through the factory.
#
# Which parts of the skill meet which items:
# - Its opening, which starts a run supervisor even for a list of one issue, meets FR-652-2.
# - "The list and the checkouts are known", which takes a parent's open sub-issues as the list,
#   meets FR-652-1.
# - In "Each issue starts once the issues blocking it have merged", giving each run supervisor the
#   path of the owner's checkout of the issues' repo helps meet FR-698-1.
# - "Each issue starts once the issues blocking it have merged" meets FR-652-3. Its rule on an issue
#   that fixes a known problem meets FR-652-4.
# - In "Each run supervisor's summary is acted on", "Split" meets FR-652-5, and "Needs the owner"
#   meets FR-652-6 and FR-652-7.
# - "Each blueprint the list finished is retired" meets FR-691-1.
# - "The owner's checkout of the issues' repo is up to date" meets FR-694-1, with the checks in "A
#   checkout is brought up to date". "The list and the checkouts are known" finds the checkout.
# - "The owner has the final report" meets FR-691-5, FR-691-4 and FR-694-2.
#
# Notes for whoever edits this skill:
# - A run supervisor does each issue's work, because an issue's work, such as its tests, its run
#   and its PR, fills a context fast. A session that did every issue's work itself would re-read
#   all of it on each model call. A run supervisor's context ends with its issue, and only its
#   summary reaches the issue orchestrator.
# - A run supervisor's prompt gives its parent issue, for FR-652-8, but not the other issues on the
#   list. Issues with no parent are standalone, so their run supervisors don't need to know about
#   each other. Issues whose work does need that are a parent's sub-issues.
# - The factory's checkout's main is brought up to date before each run supervisor starts, because
#   the issue orchestrator runs the script that reserves and releases slots, and reads
#   `factory.toml`, from the factory's checkout. A checkout behind origin/main has old ones.
# - "A free slot is reserved before each run supervisor starts" carries out FR-630-2, FR-630-3 and
#   TR-630-1.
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
- [ ] The list and the checkouts are known
- [ ] Each issue starts once the issues blocking it have merged
- [ ] Each run supervisor's summary is acted on
- [ ] Each blueprint the list finished is retired
- [ ] The owner's checkout of the issues' repo is up to date
- [ ] The owner has the final report
```

## The list and the checkouts are known

Read each issue on the list. For a parent issue, the list is its open sub-issues, and the parent
is read too. Note each blocked-by link between them.

You run the script that reserves a slot, and read `factory.toml`, from a checkout of the factory's
repo. If the session isn't in one, ask the owner for its path.

Find the owner's checkout of the issues' repo too. Each run supervisor gets its path, and its
default branch is brought up to date at the end. For the factory's own issues, it's the factory's
checkout. Otherwise, look in the folder that holds the factory's checkout for one whose
`git -C <path> remote get-url origin` is the issues' repo. If there's none, ask the owner for its
path, and go on without waiting for the answer. The owner may have no checkout of it.

For either checkout, use the main checkout's path, not a worktree's. It's the first path that
`git -C <path> worktree list` prints.

## Each issue starts once the issues blocking it have merged

Start a run supervisor for an issue once every issue that blocks it has merged and a slot is
reserved for it, as "A free slot is reserved before each run supervisor starts" below says. Wait
for a slot for each unblocked issue at the same time.

When an issue on the list fixes a problem you know could fail the run or the checks of another issue
on the list, the other issue waits for the fix. Mark it on GitHub as blocked by the fix, and post a comment on it saying which
problem it waits on, as "Blocked-by links" in `github.md` says. It then starts once the fix merges,
like any other blocked issue.

Just before you start each run supervisor, bring the factory's checkout's `main` up to date, as "A
checkout is brought up to date" below says. When a step there fails, don't start the run supervisor,
and release its issue's slot, as below. Tell the owner which step failed, with its error.

Give each run supervisor, in its prompt:

- the repo, as `<owner/name>`, and the issue's number
- the parent issue's number, if the issue has one
- the path of the factory's checkout
- the path of the owner's checkout of the issues' repo, if you know of one, even when it's the
  factory's checkout

Don't edit an issue while its run supervisor is working on it. The run supervisor may edit it.

### A checkout is brought up to date

These steps bring a checkout's default branch, `<branch>`, up to date with origin's:

1. Fetch origin: `git -C <checkout> fetch origin`.
2. Check that the checkout is on `<branch>`, with `git -C <checkout> branch --show-current`. Check
   that it has no local changes to tracked files, with
   `git -C <checkout> status --porcelain --untracked-files=no`, which prints nothing then. An
   untracked file doesn't count, since a fast-forward leaves it alone, and the merge refuses when
   origin/<branch> adds a file at its path. Check that its `<branch>` has no commits
   origin/<branch> lacks, with `git -C <checkout> rev-list --count origin/<branch>..<branch>`, which
   prints `0` then.
3. Move `<branch>` forward: `git -C <checkout> merge --ff-only origin/<branch>`.

When the fetch, a check or the merge fails, stop there. Never switch the checkout to another branch,
reset it, or change its files any other way, since other sessions work in it.

### A free slot is reserved before each run supervisor starts

Only a few SFEs may run on this machine at once. A slot is room for one more. Before you bring
`main` up to date for an issue's run supervisor, wait for a slot and reserve it. Run this
command with the Bash tool in the background:

```bash
bash <checkout>/tools/wait-and-reserve-sfe-slot.sh <owner/name> <issue number>
```

It counts the SFEs running on this machine, from any session, and the slots reserved for run
supervisors that haven't started their SFE yet, once a minute, with no model call. It ends once it
has reserved a slot for the issue. Wait for Claude Code's notice that it ended, and don't check on
it while it runs, since each look is a model call. When it exits with 0, bring `main` up to date
and start the run supervisor. When it exits with another status, don't start the run supervisor.
Tell the owner, with the error it printed.

The run supervisor's run frees its slot once its SFE starts. When a run supervisor hands back its
summary, whatever its outcome, release its issue's slot, in case its SFE never started:

```bash
bash <checkout>/tools/wait-and-reserve-sfe-slot.sh --release <owner/name> <issue number>
```

The limit is soft. When more SFEs run than the limit, such as ones another session started, stop
nothing. Only wait for a slot before you start another run supervisor.

## Each run supervisor's summary is acted on

A summary's first line is its outcome: merged, split, or needs the owner. A notice that a run
supervisor is waiting on its own background work, such as its run, isn't its summary. Wait for the
summary.

Once a run supervisor hands back its summary, release its issue's slot first, as "A free slot is
reserved before each run supervisor starts" says.

- **Merged:** start the issues it unblocks.
- **Split:** add the new issues to the list, with their blocked-by links, and start the ones that
  are unblocked.
- **Needs the owner:** move the issue to Needs attention on the board when it isn't there already,
  as below. Bring the question or the report to the owner, with its evidence. Hold every issue that
  the waiting issue blocks. The other issues go on.

A merged summary can say the issue waits on the owner, for a PR that's part of its issue. The work
is on the default branch, so start the issues it unblocks as for any merged summary. The run has
already moved the issue to Needs attention, so the issue stays open there, and goes in the final
report as waiting on the owner.

To move an issue to Needs attention, read the board's owner and number from `[board]`, and the
status's name from `[statuses.needs_attention]`, in the factory checkout's
`src/software_factory/factory.toml`. See the issue's status with
`gh issue view <number> --repo <owner/name> --json projectItems`. When it isn't already that status:

1. Get the issue's item ID on the board with
   `gh project item-add <board number> --owner <board owner> --url <issue URL> --format json`.
   For an issue already on the board, it hands back the item it has.
2. Get the board's ID with `gh project view <board number> --owner <board owner> --format json`,
   and the Status field's ID and its option IDs with
   `gh project field-list <board number> --owner <board owner> --format json`.
3. Set the status:
   `gh project item-edit --id <item ID> --project-id <board ID> --field-id <Status field ID> --single-select-option-id <Needs attention option ID>`.

When a summary doesn't say enough to act on, read that run supervisor's transcript.

## Each blueprint the list finished is retired

When no issue on the list can go on, fetch origin and find each blueprint in `docs/blueprints/` on
the default branch of the issues' repo whose `status` is `active` and whose `issues` front matter
field has an issue on the list. For each one, load this plugin's `retire-blueprint` skill and follow
it, without asking the owner first.

When that skill opens a new issue, add the issue to the list and start it like any other. Once no
issue on the list can go on again, come back to this step.

Keep what the skill has for the owner, such as a question or the issues that are still open, for the
final report. A blueprint that stays active holds up nothing else.

## The owner's checkout of the issues' repo is up to date

When no issue on the list can go on, and each blueprint the list finished is retired or can't be yet,
bring the default branch of the owner's checkout of the issues' repo up to date, as "A checkout is
brought up to date" above says. `gh repo view <owner/name> --json defaultBranchRef` gives the
branch's name. Skip this step when the owner has no checkout of the repo. When a step fails, keep
which one, with its error, for the final report. When the owner hasn't answered where the checkout
is, keep that for the final report instead.

## The owner has the final report

Once the step above is done, report to the owner:

- each issue that merged, with its PR
- each start or resume that a run supervisor's summary names as past its turn budget, with its
  issue, the agent and the turns it took
- each issue that waits on the owner, and why
- each issue that the waiting ones hold
- each blueprint an issue on the list follows, with the PR that retired it, or with what keeps it
  active: each issue that's still open, and each thing the owner has to decide or do first
- each new run that a run supervisor's summary names as made after a fix, with its issue, what the
  fix changed and why
- when the owner's checkout of the issues' repo couldn't be brought up to date, why
- follow-up work the run supervisors found that no issue covers
