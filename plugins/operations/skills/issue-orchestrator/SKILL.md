---
name: issue-orchestrator
description: See a list of GitHub issues through the factory to merge, starting a run supervisor for each. Use when the owner asks a session to run one issue, several issues, or a parent issue's sub-issues through the factory.
#
# Which parts of the skill meet which items:
# - Its opening, which starts a run supervisor even for a list of one issue, meets FR-652-2.
# - "The list and the owner's checkout are known", which takes a parent's open sub-issues as the
#   list, meets FR-652-1.
# - In "Each issue starts once the issues blocking it have merged", giving each run supervisor the
#   path of the owner's checkout of the issues' repo helps meet FR-698-1.
# - "Each issue starts once the issues blocking it have merged" meets FR-714-1, with "The published
#   image has each factory fix an issue needs". Its rule on an issue that fixes a known problem
#   meets FR-652-4.
# - Running the factory only with the operations plugin's commands, `wait-and-reserve-sfe-slot` and
#   `update-issue-status`, helps meet FR-689-17.
# - In "Each run supervisor's summary is acted on", "Split" meets FR-652-5, and "Needs the owner"
#   meets FR-652-6 and FR-652-7.
# - "The owner allows another continuation" meets FR-762-1 and FR-762-10. In "Needs the owner",
#   telling the owner that they can allow another continuation meets FR-762-11, and telling them that
#   the run can't be continued meets FR-762-12.
# - "Each blueprint the list finished is retired" meets FR-691-1.
# - "The owner's checkout of the issues' repo is up to date" meets FR-694-1. "The list and
#   the owner's checkout are known" finds the checkout.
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
# - "The published image has each factory fix an issue needs" goes by the image's own factory
#   version, not by the commit a workflow run started on. The publish workflow builds main's newest
#   commit, which can be later than the one that started it, so an image can have a change that its
#   workflow run's commit lacks.
# - What "The published image has each factory fix an issue needs" says of the image's factory
#   version restates TD-24. What it says of the publish workflow restates
#   `.github/workflows/publish-image.yml`.
# - It gives `gh run watch` no `--exit-status`, so the command fails only when the watch itself
#   does, not when the build does.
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

You run the factory with the commands `wait-and-reserve-sfe-slot` and `update-issue-status`. Each
runs by its name, from any folder.

`github.md` is a file of the factory standards, which this session gets from the path the repo's
CLAUDE.md gives, else from the standards plugin's skill.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] The list and the owner's checkout are known
- [ ] Each issue starts once the issues blocking it have merged
- [ ] Each run supervisor's summary is acted on
- [ ] Each blueprint the list finished is retired
- [ ] The owner's checkout of the issues' repo is up to date
- [ ] The owner has the final report
```

## The list and the owner's checkout are known

Read each issue on the list. For a parent issue, the list is its open sub-issues, and the parent
is read too. Note each blocked-by link between them.

Find the owner's checkout of the issues' repo. Each run supervisor gets its path, and its
default branch is brought up to date at the end. When the session is in a checkout whose
`git remote get-url origin` is the issues' repo, it's that one. Otherwise, ask the owner for its
path, and go on without waiting for the answer. The owner may have no checkout of it.

Use the main checkout's path, not a worktree's. It's the first path that
`git -C <path> worktree list` prints.

## Each issue starts once the issues blocking it have merged

Start a run supervisor for an issue once all of these hold:

1. Every issue on the list that blocks it has merged.
2. The newest published image has each merged change to the factory that you know the issue's run
   would fail without, as "The published image has each factory fix an issue needs" below says. Most
   issues need none.
3. A slot is reserved for it, as "A free slot is reserved before each run supervisor starts" below
   says.

Do these waits for different issues at the same time, so no issue holds up another.

When an issue on the list fixes a problem you know could fail the run or the checks of another issue
on the list, the other issue waits for the fix. Mark it on GitHub as blocked by the fix, and post a comment on it saying which
problem it waits on, as "Blocked-by links" in `github.md` says. It then starts like any other
blocked issue.

Give each run supervisor, in its prompt:

- the repo, as `<owner/name>`, and the issue's number
- the parent issue's number, if the issue has one
- the path of the owner's checkout of the issues' repo, if you know of one

Don't edit an issue while its run supervisor is working on it. The run supervisor may edit it.

### The published image has each factory fix an issue needs

A run uses the newest published image of the factory, and an image with a change to the factory comes
out some minutes after the change merges. So when you know that an issue's run would fail without a
change that merged in the factory's own repo, `nimbusscale-org/software-factory`, wait until an
image has the change, before you wait for a slot. Wait for no other merged change. A run clones the
issue's repo, so it has the work that merged there with no new image.

1. Get the commit the change merged as:
   `gh pr view <PR number> --repo nimbusscale-org/software-factory --json mergeCommit --jq .mergeCommit.oid`.
2. Pull the newest published image, and get its factory version, the start of the ID of the commit it
   was built from:

   ```bash
   docker pull --quiet ghcr.io/nimbusscale-org/software-factory-sfe:latest
   docker image inspect --format '{{ index .Config.Labels "software-factory.version" }}' ghcr.io/nimbusscale-org/software-factory-sfe:latest
   ```

3. Compare the two commits:
   `gh api repos/nimbusscale-org/software-factory/compare/<merge commit>...<factory version> --jq .status`.
   When it prints `ahead` or `identical`, the image has the change, so go on to wait for a slot.
4. Otherwise, get the newest run of the workflow that publishes the image:
   `gh run list --repo nimbusscale-org/software-factory --workflow publish-image.yml --limit 1 --json databaseId,status,conclusion,url`.
   - **It hasn't completed.** Wait for it with this command, with the Bash tool in the background.
     Don't check on it while it runs, since each look is a model call. When Claude Code's notice says
     it ended, go back to step 2, whatever the workflow run's conclusion. GitHub cancels a waiting
     workflow run when a newer one starts to wait, and step 4 then finds the newer one.

     ```bash
     gh run watch <databaseId> --repo nimbusscale-org/software-factory --interval 30
     ```

   - **It completed.** It may have published the image since you looked, or GitHub may not have
     started the workflow run for the change yet. Wait a minute, with `sleep 60` in the background,
     and go back to step 2. When you come here a second time in a row, no image with the change is
     on its way. Tell the owner, with the workflow run's `url` and its conclusion, such as `failure`.
     Then wait for a newer image, as below.

When a command in these steps fails, `gh run watch` included, wait a minute the same way, and run it
once more. When it fails again, tell the owner, with its error. After `gh run watch`, then wait for a
newer image, as below. After any other command, run it again until it works, with
`until <the command>; do sleep 60; done` in the background, and go on from its step.

To wait for a newer image, run this in the background, with the factory version step 2 last gave. It
ends once a newer image is published, whichever change that image was built for. Then go back to
step 2:

```bash
image=ghcr.io/nimbusscale-org/software-factory-sfe:latest
until docker pull --quiet "$image" && [[ "$(docker image inspect --format '{{ index .Config.Labels "software-factory.version" }}' "$image")" != "<factory version>" ]]; do sleep 60; done
```

Once you've told the owner, the issue waits on the owner until the image has the change, and the
other issues go on. Start its run supervisor as soon as the conditions above hold, whether or not the
owner has answered. When no other issue on the list can go on, don't hold the later steps or the
final report for it: the report lists it as waiting on the owner. Leave its wait running. When the
issue starts after the report, do the later steps again once it's done, with a new report.

### A free slot is reserved before each run supervisor starts

Only a few SFEs may run on this machine at once. A slot is room for one more. Before you start an
issue's run supervisor, wait for a slot and reserve it. Run this command with the Bash tool in the
background:

```bash
wait-and-reserve-sfe-slot <owner/name> <issue number>
```

It counts the SFEs running on this machine, from any session, and the slots reserved for run
supervisors that haven't started their SFE yet, once a minute, with no model call. It ends once it
has reserved a slot for the issue. Wait for Claude Code's notice that it ended, and don't check on
it while it runs, since each look is a model call. When it exits with 0, start the run supervisor.
When it exits with another status, don't start the run supervisor. Tell the owner, with the error it
printed.

The run supervisor's run frees its slot once its SFE starts. When a run supervisor hands back its
summary, whatever its outcome, release its issue's slot, in case its SFE never started:

```bash
wait-and-reserve-sfe-slot --release <owner/name> <issue number>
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
- **Needs the owner:** move the issue to Needs attention on the board, as below. Bring the
  question or the report to the owner, with its evidence. Hold every issue that the waiting issue
  blocks. The other issues go on. When the summary leaves an open PR with something left to fix, say
  that the owner can allow another continuation, which has the issue's run fix it on the same PR. When
  the summary says that the run can't be continued, tell the owner that instead, with the reasons.

A merged summary can say the issue waits on the owner, for a PR that's part of its issue. The work
is on the default branch, so start the issues it unblocks as for any merged summary. The run has
already moved the issue to Needs attention, so the issue stays open there, and goes in the final
report as waiting on the owner.

To move an issue to Needs attention, run this command. It changes nothing when the issue is already
there. When it fails, tell the owner, with the error it printed:

```bash
update-issue-status <owner/name> <issue number> needs-attention
```

When a summary doesn't say enough to act on, read that run supervisor's transcript.

### The owner allows another continuation

The owner can allow another continuation of an issue's run, however many it has had. It changes the
work on the PR the run opened, on the same PR and branch. When the owner allows one:

1. Add the issue to the list when it isn't there, such as in a session that didn't run it.
2. Reserve a slot for it, as "A free slot is reserved before each run supervisor starts" says. Wait
   for nothing else.
3. Start a run supervisor on the issue. Give it, in its prompt, what "Each issue starts once the
   issues blocking it have merged" lists, and these too:
   - that the owner has allowed one more continuation of the issue's run
   - what to fix: what the owner said, with each problem it's about as the last summary gave it, and
     how the problem was found
   - each other point on the PR that the owner decided, such as that a change to a protected file is
     fine, with what they decided

Then act on its summary like any other. Each permission covers one continuation. When the issue needs
the owner again, don't start another continuation until the owner allows it. When the final report has
already gone out, do the later steps again once the issue is done, with a new report.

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
bring the default branch of the owner's checkout of the issues' repo up to date with origin's. Skip
this step when the owner has no checkout of the repo. When the owner hasn't answered where the
checkout is, keep that for the final report instead.

`gh repo view <owner/name> --json defaultBranchRef` gives the branch's name, `<branch>` below:

1. Fetch origin: `git -C <checkout> fetch origin`.
2. Check that the checkout is on `<branch>`, with `git -C <checkout> branch --show-current`. Check
   that it has no local changes to tracked files, with
   `git -C <checkout> status --porcelain --untracked-files=no`, which prints nothing then. An
   untracked file doesn't count, since a fast-forward leaves it alone, and the merge refuses when
   origin/<branch> adds a file at its path. Check that its `<branch>` has no commits
   origin/<branch> lacks, with `git -C <checkout> rev-list --count origin/<branch>..<branch>`, which
   prints `0` then.
3. Move `<branch>` forward: `git -C <checkout> merge --ff-only origin/<branch>`.

When the fetch, a check or the merge fails, stop there, and keep which one, with its error, for the
final report. Never switch the checkout to another branch, reset it, or change its files any other
way, since other sessions work in it.

## The owner has the final report

Once the step above is done, report to the owner:

- each issue that merged, with its PR
- each start or resume that a run supervisor's summary names as past its turn budget, with its
  issue, the agent and the turns it took
- each issue that waits on the owner, and why
- each issue that the waiting ones hold
- each blueprint an issue on the list follows, with the PR that retired it, or with what keeps it
  active: each issue that's still open, and each thing the owner has to decide or do first
- each continuation that a run supervisor's summary names, with its issue, what it fixed and why
- each new run that a run supervisor's summary names as made after a fix, with its issue, what the
  fix changed and why, and what the summary gives on why it wasn't a continuation
- when the owner's checkout of the issues' repo couldn't be brought up to date, why
- follow-up work the run supervisors found that no issue covers
