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
# - Running the factory only with the operations plugin's commands, `wait-and-reserve-sfe-slot`,
#   `update-issue-status` and `check-page`, helps meet FR-689-17.
# - In "Each run supervisor's summary is acted on", "Split" meets FR-652-5, and "Needs the owner"
#   meets FR-652-6 and FR-652-7.
# - "The owner allows another continuation" meets FR-762-1 and FR-762-10. In "Needs the owner",
#   telling the owner that they can allow another continuation meets FR-762-11, and telling them that
#   the run can't be continued meets FR-762-12.
# - "Each blueprint the list finished is retired" meets FR-691-1.
# - "The owner's checkout of the issues' repo is up to date" meets FR-694-1. "The list and
#   the owner's checkout are known" finds the checkout.
# - "The new version is up" meets FR-770-1, FR-770-2, FR-791-1, FR-791-3 and FR-791-14. "A
#   broken app is fixed" in it meets FR-791-4, FR-791-5, FR-791-6, FR-791-12 and FR-791-13, and helps
#   meet FR-770-9.
# - "The owner has the final report" meets FR-691-5, FR-691-4, FR-694-2, FR-770-4, FR-770-12,
#   FR-791-7, FR-791-11 and FR-806-6.
# - "The work is tried and the parent is closed" meets FR-770-5, FR-770-6, FR-770-11 and FR-770-13.
#   "The owner's feedback is acted on" in it meets FR-770-7, FR-770-8, FR-770-9 and FR-770-10.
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

The issue orchestrator is a session the owner starts and gives a list of issues: one issue, several
issues, or a parent issue's sub-issues. It sees each one through the factory to merge. It doesn't do
an issue's work itself, other than a small change that the owner's feedback asks for or that a broken
app needs. For each issue, it
starts a run supervisor, an agent that does everything one issue's run needs: it has the acceptance
test writer, an agent of its own, write the issue's acceptance tests, starts the run, settles the
run's PR when it isn't clean, sees the PR through to merge, and hands back a short summary.

The run supervisor is this plugin's `run-supervisor` agent. Start it with the Agent tool,
in the background, even for a list of one issue.

You run the factory with the commands `wait-and-reserve-sfe-slot`, `update-issue-status` and
`check-page`. Each runs by its name, from any folder.

`github.md` is a file of the factory standards, which this session gets from the path the repo's
CLAUDE.md gives, else from the standards plugin's skill.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] The list and the owner's checkout are known
- [ ] Each issue starts once the issues blocking it have merged
- [ ] Each run supervisor's summary is acted on
- [ ] Each blueprint the list finished is retired
- [ ] The owner's checkout of the issues' repo is up to date
- [ ] The new version is up
- [ ] The owner has the final report
- [ ] The work is tried and the parent is closed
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

## The new version is up

Do this step only when an issue on the list merged and the project is deployed, which is when
`software-factory.toml` on the default branch of the issues' repo has the line `deployed = true`.

1. Get the newest commit on the default branch, `<branch>` below:
   `gh api repos/<owner/name>/commits/<branch> --jq .sha`.
2. Get the newest run of the workflow that deploys the app:
   `gh run list --repo <owner/name> --workflow deploy.yml --branch <branch> --limit 1 --json databaseId,headSha,status,conclusion,url`.
   When its `headSha` isn't that commit, GitHub may not have started the workflow run yet, or another
   PR may have merged. Wait a minute, with `sleep 60` in the background, and go back to step 1. When
   they still differ the second time in a row, the newest commit has no deploy, so the new version
   isn't up.
3. When it hasn't completed, wait for it with this command in the background. Don't check on it while
   it runs. Then go back to step 1.

   ```bash
   gh run watch <databaseId> --repo <owner/name> --interval 30
   ```

4. When its conclusion isn't `success`, have GitHub try it again, at most once, with
   `gh run rerun <databaseId> --repo <owner/name>`. Wait a minute the same way, so GitHub shows it as
   going, and go back to step 1. When it fails again, the new version isn't up.
5. Get the app's address, then ask it for its page. The second command tries for about a minute,
   since a new address can take a moment to work. The app answers when the command prints a status
   from 200 to 499:

   ```bash
   gh run view <databaseId> --repo <owner/name> --log | grep -o 'runs at https://[^ ]*'
   curl --silent --show-error --output /dev/null --write-out '%{http_code}' --retry 6 --retry-delay 10 --retry-all-errors <address>
   ```

6. Make the page check, which opens the app's page in a real browser. Skip it when
   `software-factory.toml` has the line `check_deployed_page = false`. Run this command with a time
   limit of 10 minutes, since it can download the factory's image first:

   ```bash
   check-page <address>
   ```

   - **0:** the page works.
   - **1:** the page is broken, and the command prints each reason. Run it once more, since a page can
     fail to load on a fluke. The app is broken only when that try exits with 1 too.
   - **Any other status:** it couldn't check the page. When that was the first try, run it once more.
     When that try exits with 1, run it a last time, as above. When any try after the first can't
     check, stop there, and keep its error for the final
     report, and go on. That isn't a broken app.

When the new version isn't up, the address doesn't answer or the page is broken, do "A broken app is
fixed" below.

### A broken app is fixed

Find the cause, and have it fixed, without waiting for the owner. Start from the reasons `check-page`
printed, the log of the workflow run, with `gh run view <databaseId> --repo <owner/name> --log-failed`
for a failed deploy, and what merged since the app last worked. Then do one of these:

- **It's a small change whose cause is clear,** one of a few lines. Make it as "You make the change
  yourself" below says. Add a test that fails without it, when the project's tests can show the
  problem.
- **It's anything else,** such as when you can't find the cause. Open a bug issue, as `github.md`
  says, with what you found and the `agent-created` label. Add it to the list and start it like any
  other.
- **It needs something only the owner can do,** such as a change to a secret or to the server. Keep it
  for the final report, and go on.

After each fix merges, do "The new version is up" again from step 1. When two fixes have merged and
the app is still broken, stop fixing it. Keep what's broken for the final report, with the cause if
you know it, what you tried and the workflow run's `url`.

## The owner has the final report

Once the step above is done, report to the owner:

- each issue that merged, with its PR
- what's new and how the owner can try it, as below
- each start or resume that a run supervisor's summary names as past its turn budget, with its
  issue, the agent and the turns it took
- each issue whose run supervisor's summary says that the implementer's first start used more context
  than the context budget, with the context it used
- each issue that waits on the owner, and why
- each issue that the waiting ones hold
- each blueprint an issue on the list follows, with the PR that retired it, or with what keeps it
  active: each issue that's still open, and each thing the owner has to decide or do first
- each continuation that a run supervisor's summary names, with its issue, what it fixed and why
- each new run that a run supervisor's summary names as made after a fix, with its issue, what the
  fix changed and why, and what the summary gives on why it wasn't a continuation
- when the owner's checkout of the issues' repo couldn't be brought up to date, why
- follow-up work the run supervisors found that no issue covers

"Trying the work" in `github.md` says how the owner tries the work and how they decline to. Leave
what's new and how to try it out of the report when they've declined, or when no issue that merged
meets a functional requirement. Otherwise:

- For a parent issue, say it once every sub-issue is closed. Take what to try from the parent's
  acceptance criteria. When the parent says there's nothing to try yet, give its reason instead.
- For an issue with no parent, work out what to try from the functional requirements in its
  Acceptance criteria and from its PR. Don't ask the owner to answer. When its Why names the
  interactive issue that settled it, take what to try from that issue instead. When this session is
  the one working on that interactive issue, close it as "Trying the work" says.

Give the app's address when the project is deployed. When the app is still broken, say that first:
what's broken, with the cause if you know it, what you tried, what the owner has to do if a fix needs
them, and the workflow run's `url`. When `check-page` couldn't check the page, say that the page wasn't
checked, and why.

## The work is tried and the parent is closed

For an issue with no parent, wait for nothing. When the owner has declined to try its work, and the
work meets a functional requirement, try it yourself, where you can. Post on the issue what you saw,
or why you couldn't try it.

For a parent issue, do the rest of this step once every sub-issue is closed:

1. When the parent has something for the owner to try, wait until they've tried it or declined to.
   Don't remind the owner. When they've declined, try it yourself, where you can, and post on the
   parent what you saw, or why you couldn't try it.
2. See that each fix the owner's feedback asked for has merged, except what they put off.
3. When a blueprint that retires under the parent is still active, do "Each blueprint the list
   finished is retired" again, since the owner trying the work may be what it waited for. When the
   blueprint still can't retire, tell the owner why, and leave the parent open.
4. Check each of the parent's acceptance criteria, and post what you found on the parent, as "A
   parent issue" in `github.md` says. When a criterion isn't met, tell the owner, and leave the parent
   open.
5. Close the parent.

When you find a problem as you try the work yourself, have it fixed as "The owner's feedback is acted
on" says, as if the owner had raised it.

### The owner's feedback is acted on

Sort each thing the owner raises as "The owner's feedback" in `github.md` says, and tell the owner
what you did with it:

- **It goes through the factory.** Open the issue, add it to the list and start it like any other.
  Once it's done, do the later steps again, with a new report.
- **You make the change yourself.** Make it in a worktree of your own, run `make check`, and open the
  PR. Merge it without asking the owner, with the commands and the waits that "The PR is merged" in
  this plugin's `retire-blueprint` skill gives. When something stops the PR, such as a failed check
  or a conflict, fix it, whichever files the fix changes. When you can't, leave the PR open, and tell
  the owner what stopped it. When Claude Code asks the owner about the merge, wait for the answer.
  Once it has merged, do "The new version is up" again. When the owner raised it, tell them what to
  look at.
- **The owner puts it off.** Add it to an open issue that covers it, else open a new issue. Don't add
  that issue to the list.
