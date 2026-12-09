---
status: retired
retired: 2026-12-08
issues: [594, 595, 596, 597, 598, 599, 600, 601, 602, 603, 604, 605, 606, 607, 608, 623]
---

# Merging a run's PR on its own

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans how a run's PR reaches merge with no second look when nothing in it needs one: FR-590-1
and FR-590-2, and the spec changes under "Spec changes the build makes". It also plans the changes
to the run supervisor's prompt, so the run supervisor settles only the PRs that aren't clean.

## Why

The run supervisor settles every run's PR before it merges it. It settles each finding to check,
fixes a call on an open point that goes against the specs or the owner's decisions, checks the
other items the PR lists for a bug, and merges. Most runs' PRs need none of that. A PR whose work
the reviewers passed, whose decisions hold, and whose checks pass can merge on its own. The run
supervisor's work, and the owner's, is then spent only where it's needed.

The implementer's own notes are what catch most problems before merge: the decisions it lists in
the PR's description. So what's left of a second look is a check of those decisions, made once, in
the run.

## What's settled

These hold for every phase.

- **A clean PR.** A run's PR is clean when none of FR-29, FR-597-2 and FR-120 applies to the run.
  That is, the run has no finding to check, the factory put back no acceptance test file, and the
  implementer thinks no acceptance test is wrong. By then the decision reviewer has checked each
  decision the implementer lists after its answer to the round, and the fix validator has checked
  each answer to an important finding. A fix the fix validator doesn't accept is already a finding
  to check (FR-440-6). Whether the PR's checks pass against the latest commits of the branch it
  merges into is the merge queue's part.
- **The merge queue merges a clean PR.** When the run opens a clean PR, the workflow has GitHub add
  it to the merge queue once its required checks pass (FR-590-1), and the run ends. The merge queue
  tests the PR with the latest commits of the branch it merges into, and merges it when the
  required checks pass. That branch requires the merge queue for every PR, not only for runs' PRs.
  On a project whose default branch doesn't require the merge queue, such as a private repo, the
  run supervisor merges a clean PR itself once its checks pass, as it does today, with nothing to
  settle first.
- **What doesn't keep a PR from being clean.** Nits, pre-existing findings, and an agent start
  that went past its turn budget.
- **The checking happens in one place.** The decision reviewer checks the implementer's listed
  decisions in the run. The run supervisor doesn't check them again.
- **A decision that breaks a written rule goes back to the implementer.** A written rule is
  anything the docs, the factory standards or the owner's decisions in an issue settle. This
  includes a behavior that other parts rely on with no spec item behind it, since the factory
  standards give each such behavior a spec item. The implementer then writes the item, with its
  own reason.
- **A new choice that nothing written settles stands.** It stays listed in the PR's description
  (FR-20), and nothing about it goes to the owner. It gets a spec item when other parts rely on it,
  as the last point says.
- **Some things merge, and still reach the owner.** These are a decision the implementer wrote into
  a spec with no reason, because nobody gave one (FR-21), and an acceptance criterion the
  implementer couldn't meet, or couldn't show it met (FR-590-2). The PR merges as part of the issue,
  without closing it, and the issue goes to Needs attention with a comment that lists what's left.
- **V2 retires.** No finding is marked to check because the work writes a rule or a reason that
  nothing settles. Each kind of V2 finding goes where "Retiring V2" says.
- **The implementer may change the comments in an acceptance test, and nothing else in it.**
- **What the run supervisor still does after a run.** It settles a PR that isn't clean, checks
  each pre-existing finding on a PR for a bug, waits for the merge, and handles a PR that doesn't
  merge. "The run supervisor after a run" says how.
- **Findings to check and acceptance test problems still send the issue to Needs attention:**
  FR-29, FR-120 and FR-597-2. A run can't tell whether a run supervisor is
  there to settle them.

## Spec changes the build makes

The specs already hold this blueprint's new requirements and decisions that change no existing item:
FR-590-1, FR-590-2, FR-590-3, FR-590-4, FR-590-5, FR-590-6, FR-590-7, FR-590-8, FR-590-9, FR-590-10,
FR-590-11, FR-590-12, TR-648-1, TR-590-2 and TD-590-1, and the terms Checks workflow and Decision
reviewer. The changes below wait for the phase that builds them, since each replaces or changes an
item the code and the docs cite, or one that a new item would otherwise contradict. Those citations
move in the same change as the code. Each new item gets its ID from the phase's issue. Each replaced
item's old ID is then flagged by the doc check wherever it's still cited, such as in the Terms, in
another item's Why or in a code comment. Each of those places cites the new item.

- **Phase 1** writes FR-596-1 in place of the item it replaces. Its table has no row for "A choice
  only the owner can make". With V2 gone, no finding label names such a choice.
- **Phase 2**'s changes to which acceptance test files the factory puts back, and to what it lists
  and shows on the board for them, are in the specs: FR-597-1, FR-597-2, FR-597-3 and FR-597-4,
  the term Comment line, and TR-35 citing FR-597-1. Phase 2 also writes FR-598-1 in place of the
  item it replaces, so only a problem in an acceptance test's code is a finding to check, and a
  problem in one of its comments is marked like any other problem.
- **Phase 3** adds the decision reviewer to the term Reviewer, and takes it out of the term Finding,
  which then names it through Reviewer. So the rules for every reviewer, such as FR-596-1, FR-84,
  FR-90, TD-23 and TD-27, cover it too. Then each item that has every reviewer do what the decision
  reviewer does only sometimes, or gives other access, names the quality reviewer and the doc
  reviewer in place of the reviewers. FR-600-1 and FR-600-2 replace the items that had every
  reviewer review in the run's round and in the review command, since without the change their
  meaning would grow to the decision reviewer, whose review FR-590-3 and FR-590-6 cover. TR-21 and
  TR-26 change in place, which keeps their meaning, since TR-648-1 and TR-590-2 cover the decision
  reviewer's access. TD-22 cites FR-600-1, and TD-26 and TD-32 cite TR-648-1.
- **Phase 4**'s changes are in the specs: FR-603-1, FR-603-2 and FR-603-3, with TD-4's list holding
  FR-590-2, and TD-30 and TD-31 citing FR-603-3. When FR-76 also applies, the issue gets both its
  comment and FR-590-5's.

FR-58's Why stays as it is: a private repo's default branch has no protection, so a PR is still the
one way that works on any repo.

## How it works

What the phases build to. Each part names the phase that builds it.

### Retiring V2

Phase 1 builds it.

V2 leaves the review rubric and the doc reviewer's prompt, with the doc reviewer's result's list of
V2 findings. Each kind of problem it covered is labeled this way:

- **A reason nobody gave,** or a part of one, for a decision someone else made, such as the owner in
  an issue. It's F9: a Why that misleads a reader who believes it. The implementer cuts the part
  nobody gave. What's left is a decision with no reason, which the implementer lists under FR-21.
  F9 also takes the other case V2 covered: a reason with a part left out that nothing gives. Its
  rewrite narrows the Why or the comment to the part it covers.
- **A change that goes against or past the issue, the owner's decisions or the factory
  standards.** It's F6: something the source settled is missing from the docs, or changed. For
  example, the owner gives each case one rerun, and the change writes "at most once in all".
- **A gap the change fills with a choice of its own,** such as a number the source never gives. It
  isn't a finding. When the choice is a rule other parts rely on, and it's written only in code or
  a docstring, it's F10: a fact whose home is a spec is written only somewhere else.

V1 stays, and so does the fact checker's check of it (FR-601-1).

The implementer's own reason for its own choice isn't a reason nobody gave. When it writes a spec
item for a choice it made, the item's Why gives the implementer's reason. The implementer's prompt
says this, in place of telling it to leave a spec silent on a point it chose. When other parts rely
on its choice, it writes the spec item, and it still lists the choice under FR-20.

The doc standards change to match. Today they say that a part of a rule the source leaves open goes
in no doc until someone settles it, and every reviewer checks that nothing was added that the source
didn't settle. In a run, the implementer settles each open point itself, and lists its call under
FR-20, where the decision reviewer checks it. So the standards count a call made that way as
settled, and a spec item for it, with the implementer's reason, isn't a guess. A reviewer of such
work doesn't raise a rule only because the source leaves it open, as "Retiring V2" says, since the
doc reviewer can't see the implementer's list (TR-21) to tell a listed call from one that isn't.
Vague wording carried over from the source is still a problem, since a builder can't tell what it
means (F7). So the eval case that checks the doc reviewer flags a vague "every public item that
fits it" stays as it is.

### Acceptance test comments

Phase 2 builds it.

The implementer may fix a wrong comment in an acceptance test, such as a rule comment that names the
wrong spec item. A comment can't weaken a test, so the reason the implementer can't change an
acceptance test doesn't reach its comments.

After each of the implementer's results, the workflow compares each acceptance test file with the
run's first commit (FR-67), as it does to put files back today. It lets the file stand only when
each line the comparison adds, removes or changes is a comment line, in each version of the file
that has the line. Otherwise it puts the whole file back as the run's first commit has it, the
comment fixes included.

A comment line is a line that holds a comment and nothing else. After any spaces, it starts with the
comment marker of the file's language, and it isn't inside a string, such as a Python triple-quoted
string, a TypeScript template literal or a Go raw string. The file's language comes from its name.

| Language | Files | Comment marker | Lines that count as code, though they start with the marker |
|---|---|---|---|
| Python | `.py` | `#` | none |
| TypeScript | `.ts`, `.tsx` | `//` | `///`, and `// @`, such as `// @ts-ignore` or `// @vitest-environment` |
| Go | `.go` | `//` | `//go:` and `// +build`, such as `//go:build ignore` |

The lines in the last column change how a test is built or run, so they count as code. A blank
line isn't a comment line.

When the check can't tell, the file goes back. That covers a file in a language the table doesn't
list, a file the check can't read, a line it can't place inside or outside a string, and a file the
implementer deleted, renamed or changed the mode of. Python's own tokenizer tells a comment from a
line in a string. For TypeScript and Go, the check tells them apart itself, or the file goes back.
A comment at the end of a line of code, and a Python docstring, can't be changed this way, since
neither is a comment line.

The edit guard applies the same check to each of the implementer's edits to an acceptance test
file. It lets an edit through when each line it changes is a comment line, and refuses any other,
with a reason that says only the comment lines of an acceptance test can change. So the implementer
learns at once, instead of finding its edit gone. The shell can still change a file, so the check
after each result stays.

The implementer's prompt says it may fix a comment in an acceptance test, and change nothing else
in it. Each other prompt that says the implementer can't change an acceptance test, or that only the
owner can fix one, says the same. Each one lists FR-597-1 or FR-598-1 in the comment at its top, or
names the rule in a comment, such as the acceptance test writer's.

### The decision reviewer

Phase 3 builds it.

- **What it checks.** Each disagreement the implementer lists in its result under FR-19, and each
  decision it lists under FR-20. In
  the review command, it's each decision the PR's description lists under "Decisions on open
  points", the section the GitHub standards give a PR made in a person's session. For each
  decision, it decides whether the decision breaks a written rule, as "What's settled" says. When
  it does, that's a finding (FR-590-4), marked and handled like any other reviewer's. When it
  doesn't, the decision stands, and the decision reviewer reports nothing about it.
- **How it judges.** It checks the decision in the code and the docs against the specs, the
  factory standards, and the owner's decisions in the run's issue and in the project's other
  issues, such as the run's parent issue or an issue the run's issue names. The quality reviewer
  doesn't judge the code against the docs, and the doc reviewer checks the docs against the doc
  standards, so neither makes this check. For example, a decision that lists only the agent starts
  after a resume in a PR's comment breaks FR-528-3. A decision that retires a blueprint breaks an
  owner's decision, in another issue, to retire it only after a trial run. A disagreement between
  a doc and the code that the implementer left as it was (FR-19) is code that breaks what the doc
  settles, so it's a finding, and its mark says whose it is, as the next point says.
- **Its finding labels.** It labels its findings from the review rubric, as every reviewer does
  (TD-27). The rubric gains a fix label for its main finding: a decision listed with the work breaks
  a rule the docs, the factory standards or the owner's decisions settle. The decision reviewer also
  looks for F10, for a listed decision that makes a rule other parts rely on and is written only
  outside the specs. It looks for V1 when the answer turns on a fact outside the repo, which the
  fact checker then checks (FR-601-1), and D1 drops a false claim. It marks each finding from FR-596-1's
  table, as every reviewer does. A decision under FR-20 is the work's own, so a fix label marks its
  finding important. A disagreement under FR-19 is important when the work added it, made it worse
  or changed either side of it. It's pre-existing when it was there before and the work left both
  sides as they were. The implementer then doesn't get it (FR-23), and the run supervisor checks it
  for a bug after the run, as it does each pre-existing finding. The decision reviewer has no note
  label, since a decision that breaks no written rule isn't a finding.
- **What it sees.** What TR-648-1 gives it, and in the review command what TR-590-2 gives it. It
  reads the project's issues through the issue tool (TD-590-1). Its shell is limited to set
  commands, such as `git diff`, as the doc reviewer's is. It reads the code, and runs none of it,
  since a fact that needs a run is V1.
- **When it starts.** After the run's round, once the implementer has answered the round's
  findings, as FR-590-3 says. That's when the fix validator makes its first check (FR-440-1), and
  the two run at the same time. When the round gives the implementer nothing to answer, it starts
  as soon as the round ends. A run has one round (FR-458-1), so it starts at most once a run, and
  only when the implementer's last result lists at least one disagreement or decision. It reviews
  the list after the answer because the answer often adds a decision: in 22 of the 38 runs since a
  run has had one round, it added one. A decision the implementer adds or changes in its answer to
  the decision reviewer's own findings isn't reviewed, as FR-590-3's accepted gap says. In the
  review command, it starts as FR-590-6 says. It doesn't start otherwise, and the comments then
  don't name it among the reviewers that reviewed the work (FR-90).
- **What happens to its findings.** They're marked from the review rubric, as every reviewer's are.
  The implementer gets each important one together with the answers the fix validator didn't
  accept, in its one more answer (FR-590-11, FR-440-4), and fixes or declines it (FR-9). The fix
  validator checks each such answer, and a fix it doesn't accept becomes a finding to check, which
  the run supervisor settles (FR-590-12). There's no second round.
- **The role.** It uses Opus (AD-8), at high effort (AD-518-1). Its default turn budget in the
  factory's settings is the one every other role has. It works in a review copy of its own
  (TD-23), and hands back its findings and its dropped candidates as the other reviewers do (FR-84).
  The workflow starts it once a run, so it uses the 5-minute prompt cache (TD-410-1). It has a view
  file, as every role does (CS-6).
- **The review rubric's opening.** It names the purpose reviewer, which won't be built. It says
  instead what holds for each of the purpose reviewer's four checks:
  - Acceptance criteria: the implementer lists each criterion it couldn't meet or couldn't show it
    met (FR-590-2).
  - Missing tests: no reviewer checks for one. The acceptance tests, the test check script and the
    test standards cover them.
  - Code against the docs: the decision reviewer checks the decisions listed with the work, and
    the other finding labels cover the rest, such as F11 for a code comment that disagrees with its
    code, and F9 for a test's rule comment that names the wrong spec item.
  - Design and standards: the decision reviewer checks the listed decisions against them, and the
    doc reviewer checks the docs against the doc standards.

### Where the purpose reviewer is named

Phase 3 builds it.

The spec notes and the testing blueprint already say what holds in place of the purpose reviewer.
The review rubric's opening changes as "The decision reviewer" says. The factory's overview page,
`docs/factory-overview.html`, lists the purpose reviewer as a design still open, and says what
holds instead once it's built again from the default branch. A retired blueprint, a research doc
and an eval case's files stay as they are, since each is frozen.

### What's left for the owner

Phase 4 builds it.

- The implementer's result gets a list of each acceptance criterion in the run's issue that it
  couldn't meet, or couldn't show it met, with why. It covers the implementer's whole change so far,
  as TD-4 has each of the description's lists do. The workflow puts it in the PR's description
  (FR-590-2).
- When the PR lists a decision under FR-21 or a criterion under FR-590-2, the PR's description holds
  `Part of #<number>` in place of `Closes #<number>`. The PR can still be clean, and merge, and the
  issue stays open.
- In that case, when the run opens its PR, the workflow posts one comment on the issue that lists
  each such decision and criterion, and links the PR (FR-590-5). It moves the issue to Needs
  attention. The
  owner settles them in a session, and closes the issue.

### The merge queue

Phases 5, 6 and 7 build it.

- **The factory's own repo.** The CI workflow runs its checks on the `merge_group` event as well as
  on `pull_request`, since the merge queue starts its checks with that event. The default branch
  then requires the merge queue, with these settings, and GitHub's defaults for the rest:
  - The merge queue merges with a merge commit, as the run supervisor's `gh pr merge --merge` does.
    So the first parent of the commit the CI's jobs check is the branch the PR merges into. The doc
    check job, and the claude-tests job's check of whether the change can affect a run, diff
    against that parent.
  - It merges only PRs that pass their required checks, so a PR whose check fails is removed rather
    than merged with the PRs after it.
  - Its required checks are the CI workflow's jobs.
  - Its status check timeout is longer than the CI's slowest job takes, as the CI's recent runs
    show, with room to spare. GitHub removes a PR whose checks don't report within the timeout, so a
    timeout shorter than a job would remove every PR.

  The CI's jobs run on both events. GitHub adds a PR to the merge queue only once its required
  checks have passed on the PR, so each required job runs there. In the merge queue, the
  claude-tests job passes without running the tests that call Claude or the container tests, as it
  does today for a change that can't affect a run. It still reports there, since the merge queue
  removes a PR whose required check never reports. The other jobs run in full, so the merge queue
  tests the PR with the latest commits through the unit tests and the doc check.

  The tests that call Claude run once for each PR, on the PR. Each run takes 3 to 4 minutes and can
  fail by chance, when Haiku doesn't call the structured output tool, so a second run in the merge
  queue would slow each merge and add a chance to fail. A run's check step doesn't run these tests
  (FR-162, CS-540-1), so the PR is where they must run. What this leaves out is two PRs that each
  pass these tests alone and fail them together on the default branch. Both would have to change how
  roles start, at about the same time. The next PR's run of these tests then fails, and the run
  supervisor sees it.

  GitHub's free plan for an organization allows a merge queue on a public repo (AD-17). A person
  sets this by hand, from the how-to doc of the factory's GitHub settings, which gains a section for
  it, with the reason for each setting.
- **The workflow's request** (FR-590-1). The workflow asks GitHub whether the default branch
  requires the merge queue, and makes no request when it doesn't. GitHub adds a PR to the merge
  queue only once its required checks have passed, and a run's PR has just opened. So the workflow
  asks the way `gh pr merge` does on a branch that requires the merge queue. It adds the PR at once
  when GitHub can queue it, and otherwise turns on auto-merge, so GitHub adds the PR once its
  required checks pass. GitHub refuses auto-merge on a repo whose "Allow auto-merge" setting is off,
  even on a branch that requires the merge queue, with "Auto merge is not allowed for this
  repository". So the init script turns the setting on (FR-623-1). When GitHub refuses the
  request, it's handled as any request after the PR opens that fails: the run ends with the reason
  (FR-160), and the run supervisor handles it.
- **The init script** (phase 7). It adds the checks workflow (FR-590-7) and has the default branch
  require the merge queue (FR-590-8), and turns on the repo's "Allow auto-merge" setting (FR-623-1).
  It requires the merge queue only once the checks workflow is on the default
branch, so on a repo where it adds the checks workflow through a PR (FR-58), its next run after that
PR merges sets the rule. The init script owns the checks workflow's path and the checks
  job's name, and the ruleset requires the checks job. The project contract
  gives `make check` as the project's checks, so every project has a check to require. On a new
  repo, the `Makefile` the init script adds has targets that do nothing (FR-102), so the checks
  workflow passes until the project gives it its checks. A project changes the checks workflow to
  fit its own setup, such as a tool `make setup` needs, so the init script leaves one that's
  already at its path as it is (FR-56), when it runs the job on both `pull_request` and
  `merge_group`. When it doesn't, the init script tells the owner what it lacks (FR-590-9), and
  leaves the default branch's rules as they are, since the merge queue would remove every PR whose
  required check never reports. Its check mode lists the same (FR-57). The ruleset has the merge
  queue settings the factory's own repo has, apart from the timeout, which is GitHub's default,
  since the init script can't know how long a project's checks take.
- **A repo with no merge queue.** On GitHub Free, a private repo can have neither a merge queue nor
  rules on its default branch, so the init script warns the owner (FR-590-10). On such a repo, and
  on any other whose default branch doesn't require the merge queue, the workflow makes no request
  (FR-590-1), and the run supervisor merges a clean PR itself once its checks pass, as "The run
  supervisor after a run" says. The project repos that the init script set up before phase 7 are
  such repos until it runs on them again.

### The waiting script

Phase 8 builds it.

The run supervisor starts the waiting script in the background, from the factory's checkout, once
the PR is in the merge queue or set to join it, or, on a branch that doesn't require the merge
queue, once the PR is ready to merge when its checks pass. The script asks GitHub about the PR every
so often, with no model call, until one of these holds, then ends and says which:

- **The PR merged.**
- **Every check on the PR passed, on a branch that doesn't require the merge queue.**
- **The PR closed without merging.**
- **The PR conflicts with the branch it merges into.**
- **A check failed, after the one more try below.**
- **The merge queue removed the PR for any other reason, or one the script can't place.** It says
  the reason GitHub gives, if any.

A failed check gets one more try, with no model call, since a check can fail by chance, such as a
test that calls a model. When the merge queue removes the PR for a failed check, the script adds the
PR to the merge queue again. When a check fails on the PR before it joins the merge queue, or on a
branch that doesn't require the merge queue, the script runs the failed check again. Each start of
the script makes this try at most once. When the check fails again, the script ends. The script
doesn't bring the PR's branch up to date with the branch it merges into, since the merge queue
already tests each PR with that branch's latest commits.

The script counts a removal as one for a failed check only when GitHub shows it: the PR doesn't
conflict, its head commit is the one it was queued with, and GitHub's reason for the removal is a
failed or timed-out check. GitHub doesn't document its reasons as a fixed list. So phase 8 takes the
reason text GitHub gives for a real removal for a failed check, and keeps it in a test's saved
response, which stands in for GitHub (CS-4).

The script has no time limit of its own. In the merge queue, the queue's own timeout removes a PR
whose checks don't report. Before it, the run supervisor's empty commit is what starts checks that
didn't start.

A request to GitHub that fails is sent again, up to the limit TR-607-4 sets. At the limit, the
script ends with the error, so a request GitHub refuses every time doesn't keep the run supervisor
waiting forever.

### The run supervisor after a run

Phase 8 builds it.

When the run opened its PR, the run supervisor does these, in order:

1. **A PR that isn't clean.** When FR-29, FR-597-2 or FR-120 applied to the run, it settles the PR
   as it does today, with two changes. It doesn't check or fix the implementer's calls on open
   points, since the decision reviewer has checked them. The findings to check it settles are the
   ones the run couldn't: a fact about an outside tool that needs a real run, such as building the
   SFE's image, and a fix the fix validator didn't accept (FR-440-6). Since it reads the PR anyway,
   it checks the PR's nits and findings to check for a bug, as "A bug the run left on its PR" says
   today. Once it has settled the PR, on a branch that requires the merge queue, it adds the PR to
   the merge queue as "Merging the PR" says. On any other branch, it doesn't merge yet: step 5
   merges once the checks pass. Either way it goes on with step 3. What it can't settle, it hands
   back as `needs the owner`, and the PR waits.
2. **The pre-existing findings.** It checks each pre-existing finding the PR's comment lists for a
   bug, as it does today, and opens a bug issue only for a real bug that no issue covers. It does
   this right after the run ends, and the PR doesn't wait for it. On a clean PR, it doesn't check
   the nits. It no longer checks the implementer's calls on open points for a bug, so no new bug
   issue gets the `from-open-point` issue label.
3. **Checks that didn't start.** When no check has started on the PR, it pushes an empty commit to
   start them, as it does today.
4. **The wait.** It starts the waiting script, and waits for Claude Code's notice that the script
   ended. It makes no model call while it waits. When the script ends, it goes on with whichever of
   the steps below fits how the script ended.
5. **The checks passed, with no merge queue.** When the script says every check on the PR passed,
   on a branch that doesn't require the merge queue, it merges the PR as "Merging the PR" says, and
   goes on as step 6 says once the merge is done.
6. **The PR merged.** It posts its comments on the later issues the merged work changes, and hands
   back its summary, with `merged` as the outcome. When the PR is part of its issue, the summary
   says that the issue waits on the owner for what the issue's comment lists.
7. **The PR didn't merge.** It finds out why, and resolves it as best it can, within the limits its
   prompt already sets, such as at most one rerun in all. Once it has resolved it, it adds the PR to
   the merge queue as step 1 says, where the branch requires one, and goes on with step 3. When it
   can't resolve it, it hands back `needs the owner`, with what it found.
8. **The script ended with an error.** It finds out why the script failed, such as a gh login that
   has expired. When it can resolve the cause, within the limits its prompt already sets, it starts
   the wait again, as step 4 says. When it can't, it hands back `needs the owner`, with what it
   found.

"Merging the PR" says which command fits the branch. On a branch that requires the merge queue, it's
`gh pr merge <number> --repo <owner/name>`, with no merge method, since the merge queue's own
setting decides it. There `gh pr merge` adds the PR to the merge queue at once when its required
checks have passed, and otherwise turns on auto-merge. On any other branch, it's the command the
prompt gives today, with `--merge`. The waiting script's command gets no allow rule in the Claude
Code settings, since the auto mode classifier blocks a merge no human approved, but not a command
that only watches the PR.

The issue orchestrator, on a `needs the owner` summary, also moves the issue to Needs attention on
the board when it isn't there already. A summary of `merged` for a PR that's part of its issue
starts the issues it unblocks, as any merged summary does, since the work is on the default branch.
The run supervisor's and the issue orchestrator's descriptions say the run supervisor sees the PR
through to merge, in place of saying it merges every PR.

## Phases

Phases 1, 2, 3, 4 and 5 can be built at the same time. Several of them change the same items or
files, such as FR-596-1, FR-603-2 and the review rubric, so the second of them to merge takes the first
one's changes in. Phase 6 needs phases 1, 2, 3, 4 and 5. Until the decision reviewer checks the
listed decisions, a clean PR would merge with nothing checking them. Until a PR with a missing
reason is part of its issue, the PR's merge would close the issue, and the reason would never reach
the owner. Phase 7 needs phase 5. Phase 8 needs phase 6.

Once phase 5 merges, the session that sent it through the factory turns on the merge queue for the
factory's default branch, since a run can't change GitHub's settings. Until phase 8 merges, the run
supervisor's merge command then adds a PR to the merge queue, and the PR merges once the queue's
checks pass.

Each phase that changes a role's prompt writes that role's view file again (CS-6).

### Phase 1. Retire V2

- Take V2 out of the review rubric, the doc reviewer's prompt and its result, and label its kinds
  of problem as "Retiring V2" says.
- Change the implementer's prompt and the doc standards, as "Retiring V2" says.
- Write FR-596-1, as "Spec changes the build makes" says.

Done when no spec and no role's prompt, the review rubric included, names V2, and a doc reviewer's
review of a change that writes a Why nobody gave reports it as F9, for the implementer.

### Phase 2. Let the implementer fix an acceptance test's comments

- Put an acceptance test file back only when the change touches a line that isn't a comment line,
  and have the edit guard refuse only such an edit, as "Acceptance test comments" says.
- Tell the implementer it may fix an acceptance test's comments, and nothing else in it, and change
  the other prompts "Acceptance test comments" names.
- Change the testing blueprint's sentence that says the implementer can't change an acceptance
  test.
- Make the spec changes "Spec changes the build makes" gives phase 2.

Done when a run whose implementer fixes a wrong rule comment in an acceptance test keeps the fix,
and a run whose implementer changes an assert in one has the file put back.

### Phase 3. The decision reviewer

- Add the decision reviewer as a role, with its prompt, its result and its place after the round and
  in the review command, as "The decision reviewer" says.
- Add its fix label to the review rubric, and change the rubric's opening, as "The decision
  reviewer" says.
- Build the overview page again, as "Where the purpose reviewer is named" says.
- Make the spec changes "Spec changes the build makes" gives phase 3.

Done when a run whose implementer lists a decision that breaks a spec item gets the decision
reviewer's finding, and a run whose implementer lists no decision doesn't start the decision
reviewer.

### Phase 4. What's left for the owner

- Add the implementer's list of criteria it couldn't meet, and the PR's `Part of` line, the comment
  on the issue and Needs attention, as "What's left for the owner" says.
- Make the spec changes "Spec changes the build makes" gives phase 4.

Done when a run whose implementer lists a decision with no reason, or a criterion it couldn't meet,
opens a PR that's part of the issue, posts the comment on the issue, and moves the issue to Needs
attention.

### Phase 5. The checks run in the merge queue

- Run the CI workflow's checks on the `merge_group` event as well, with the claude-tests job
  passing there without running its tests, as "The merge queue" says.
- Add the merge queue's settings to the how-to doc of the factory's GitHub settings, as "The merge
  queue" says.

Done when the CI workflow runs on `merge_group`, and the how-to doc holds the merge queue's
settings.

### Phase 6. The workflow adds a clean PR to the merge queue

- When a run opens a clean PR, have GitHub add it to the merge queue where the default branch
  requires it, as "The merge queue" says (FR-590-1).

Done when a run's clean PR merges through the merge queue with nobody acting on it, and a run on a
repo whose default branch doesn't require the merge queue makes no request.

### Phase 7. The init script requires the merge queue

- Have the init script add the checks workflow, require the merge queue, turn on "Allow
  auto-merge", tell the owner what an existing checks workflow lacks, and warn on a private repo, as
  FR-590-7, FR-590-8, FR-623-1, FR-590-9 and FR-590-10 and "The merge queue" say.

Done when the init script, run on a project's public repo, leaves its default branch requiring the
merge queue and the checks workflow's job, and the repo allowing auto-merge. Once phase 7 merges,
the session that sent it through the factory runs the init script again on each public project repo it set up before, so their runs'
PRs merge through the merge queue too.

### Phase 8. The run supervisor after a run

- Add the waiting script, as "The waiting script" says.
- Change the run supervisor's prompt and the issue orchestrator's skill, as "The run supervisor
  after a run" says.

Done when a run supervisor whose run opens a clean PR makes no model call between the end of the
run and the merge, other than for pre-existing findings.

## Retiring

- The decision reviewer's prompt, the review rubric, the run supervisor's prompt and the issue
  orchestrator's skill hold what this blueprint says of them.
- The check of an acceptance test file's comment lines holds the table of languages, markers and
  lines that count as code, with a comment that says why those lines count as code.
- The workflow's request to GitHub has a comment that says why it turns on auto-merge rather than
  adding the PR to the merge queue at once.
- The CI workflow has a comment that says why it runs on `merge_group`, and why the claude-tests
  job doesn't run its tests there.
- The waiting script's top comment says what it waits for, why it gives a failed check one more
  try, and why it doesn't sort removals by GitHub's reason text alone.
- The how-to doc of the factory's GitHub settings holds the merge queue's settings, with their
  reasons.
- Every issue in `issues` is closed.
- The doc is archived, frozen, with `status: retired` and the date in `retired`.
