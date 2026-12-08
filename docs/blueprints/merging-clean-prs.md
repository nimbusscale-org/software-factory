---
status: active
retired:
issues: []
---

# Merging a run's PR on its own

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans how a run's PR reaches merge with no second look when nothing in it needs one: FR-590-1
and FR-590-2, and the spec changes under "Spec changes the build makes". It also plans the changes
to the run supervisor's prompt, so the run supervisor handles only the PRs that aren't clean.

## Why

Today the run supervisor settles every run's PR before it merges it. It settles each finding to
check, fixes a call on an open point that goes against the specs or the owner's decisions, checks
the other items the PR lists for a bug, and merges. Most runs' PRs need none of that. A PR whose
work the reviewers passed, whose decisions hold, and whose checks pass can merge on its own, and the
run supervisor's work, and the owner's, is then spent only where it's needed.

The implementer's own notes are what catch most problems before merge: the decisions it lists in
the PR's description. So what's left of a second look is a check of those decisions, made once, in
the run.

## What's settled

These hold for every phase.

- **A clean PR.** A run's PR is clean when none of FR-29, FR-119 and FR-120 applies to the run:
  the run has no finding to check, and the implementer neither changed an acceptance test nor
  thinks one is wrong. The decision reviewer has then checked each decision the implementer lists,
  and the fix validator each answer to its important findings. A fix the fix validator doesn't
  accept is already a finding to check (FR-440-6).
- **The merge queue merges a clean PR.** The workflow adds a clean PR to the merge queue (FR-590-1),
  and the run ends. The merge queue tests the PR together with the latest commits of the branch it
  merges into, and merges it when the required checks pass. A merge queue is required for every
  PR into that branch, not only for runs' PRs.
- **What doesn't keep a PR from being clean.** Nits, pre-existing findings, and an agent start
  that went past its turn budget.
- **The checking happens in one place.** The decision reviewer checks the implementer's listed
  decisions in the run. The run supervisor doesn't check them again.
- **A decision that breaks a written rule goes back to the implementer.** A written rule is
  anything the docs, the factory standards or the owner's decisions in an issue settle. This
  includes a behavior that other parts rely on with no spec item behind it, since the factory
  standards give each such behavior a spec item. The implementer then writes the item, with its
  own reason.
- **A new choice that nothing settles stands.** It stays listed in the PR's description (FR-20),
  and nothing about it goes to the owner.
- **Some things merge, and still reach the owner.** A decision the implementer wrote into a spec
  with no reason, because nobody gave one (FR-21), and an acceptance criterion the implementer
  couldn't meet, or couldn't show it met (FR-590-2). The PR merges as part of the issue, not
  closing it, and the issue goes to Needs attention with a comment that lists what's left.
- **V2 retires.** No finding is marked to check because the work writes a rule or a reason that
  nothing settles. Each kind of V2 finding goes where "Retiring V2" says.
- **The implementer may change the comments in an acceptance test, and nothing else in it.**
- **What the run supervisor still does after a run:** it settles a PR that isn't clean, checks the
  pre-existing findings on a clean one, and handles a PR the merge queue removed. "The run
  supervisor after a run" says how.
- **FR-29, FR-119 and FR-120 stay as they are.** The issue still goes to Needs attention when a
  run's PR opens with a finding to check or a problem with an acceptance test. A run can't tell
  whether a run supervisor is there to settle it.

## Spec changes the build makes

These spec items wait for the phase that builds them, since the code and the docs cite the items
they change, and those citations move in the same change as the code. Each new item gets its ID
from the phase's issue.

- **Phase 1** replaces FR-82 with an item whose table has no row for "A choice only the owner can
  make". With V2 gone, no finding label names such a choice.
- **Phase 2** replaces FR-68, so the factory puts an acceptance test file back only when the
  implementer changed a line of it that isn't a comment line, as "Acceptance test comments" says.
  It replaces FR-71, so only a problem in an acceptance test's code is a finding to check, and a
  problem in its comments is a finding like any other. It replaces FR-119 to match FR-68's new
  item, so a change to comment lines alone doesn't send the issue to Needs attention.
- **Phase 3** adds the decision reviewer to the term Reviewer, and adds the term Decision reviewer:
  "The agent that checks the decisions the implementer lists in its work." It replaces FR-61, so the
  decision reviewer reviews in the round only while the implementer lists a decision, as "The
  decision reviewer" says. It adds the requirement that the decision reviewer reports a listed
  decision as a finding only when the decision breaks something the docs, the factory standards or
  the owner's decisions in an issue settle. It adds a requirement for what the decision reviewer
  has access to, next to TR-21, and changes each item that names "the reviewers" but doesn't fit
  the decision reviewer, such as TR-21 itself.
- **Phase 4** replaces FR-16, so a run's PR holds `Part of #<number>` in place of
  `Closes #<number>` when it lists a decision under FR-21 or a criterion under FR-590-2. It
  replaces FR-104 with an item that doesn't apply in that case either. It adds the requirements that, in
  that case, the factory posts a comment on the issue that lists each such decision and criterion,
  and shows on the board that the issue needs the owner. TD-4's list gains FR-590-2.
- **Phase 7** adds the requirement that the init script requires the merge queue for a project's
  default branch, and changes FR-58's Why, which says a PR works whether or not the default branch
  is protected.

## How it works

What the phases build to. Each part names the phase that builds it.

### Retiring V2

Phase 1 builds it.

V2 leaves the review rubric and the doc reviewer's prompt. Each kind of problem it covered is
labeled this way:

- **A reason nobody gave,** or a part of one, for a decision someone else made, such as the owner in
  an issue. It's F9: a Why that misleads a reader who believes it. The implementer cuts the part
  nobody gave. What's left is a decision with no reason, which the implementer lists under FR-21.
- **A change that goes against or past the issue, the owner's decisions or the factory
  standards.** It's F6: something the source settled is missing from the docs, or changed. For
  example, the owner gives each case one rerun, and the change writes "at most once in all".
- **A gap the change fills with a choice of its own.** It isn't a finding. When the choice is a
  rule other parts rely on, and it's written only in code or a docstring, it's F10: a fact whose
  home is a spec is written only somewhere else.

V1 stays, and so does the fact checker's check of it (FR-110).

The implementer's own reason for its own choice isn't a reason nobody gave. When it writes a spec
item for a choice it made, the item's Why gives the implementer's reason.

### Acceptance test comments

Phase 2 builds it.

The implementer may fix a wrong comment in an acceptance test, such as one that names the wrong spec
item. A comment can't weaken a test, so the reason the implementer can't change an acceptance test
doesn't reach its comments.

The workflow lets the implementer's change to an acceptance test file stand only when each line the
change adds, removes or changes is a comment line. A comment line is one that starts, after any
spaces, with the comment marker of the file's language:

| Language | Comment marker | Lines that count as code, though they start with the marker |
|---|---|---|
| Python | `#` | none |
| TypeScript | `//` | `///`, and `// @`, such as `// @ts-ignore` or `// @vitest-environment` |
| Go | `//` | `//go:` and `// +build`, such as `//go:build ignore` |

The lines in the last column change how a test is built or run, so they count as code. Any other
change to the file puts the whole file back, as FR-68 does today. When the check can't tell, such
as for a file in a language the table doesn't list, the file goes back. A comment at the end of a
line of code, and a Python docstring, can't be changed this way.

### The decision reviewer

Phase 3 builds it.

- **What it checks.** Each decision the implementer lists in its result under FR-19 and FR-20. For
  each one, it decides whether the decision breaks a written rule, as "What's settled" says. When
  it does, that's a finding, which goes to the implementer like any other. When it doesn't, the
  decision stands, and the decision reviewer reports nothing about it.
- **What only it checks.** The other reviewers check the work against the docs as text. The
  decision reviewer also checks a listed decision in the code against the specs, and against the
  owner's decisions in the issue and in the other issues it reads. For example, a decision that
  lists only the agent starts after a resume in a PR comment breaks FR-528-3. A decision that
  retires a blueprint breaks an owner's decision, in another issue, to retire it only after a trial
  run.
- **What it sees.** What TR-21 gives a reviewer, and the decisions the implementer lists, with the
  implementer's reasons. TR-21 keeps the author's reasons from the reviewers so an explanation
  doesn't sway them. Checking the implementer's decisions is the decision reviewer's whole task, so
  it sees them as the implementer wrote them.
- **When it starts.** In the run's round, alongside the quality reviewer and the doc reviewer, only
  when the implementer's result lists at least one decision under FR-19 or FR-20. A run has one
  round (FR-458-1), so it starts at most once a run. A decision the implementer adds or changes in
  its answer to the round's findings isn't reviewed, which is the gap FR-458-1 already accepts.
- **What happens to its findings.** They're marked from the review rubric, as every reviewer's are
  (TD-27). The implementer fixes or declines each one (FR-9), and the fix validator checks the
  answer to each important one (FR-440-1).
- **The review rubric's opening.** It names the purpose reviewer, which won't be built. It says
  instead what holds for each of the purpose reviewer's four checks:
  - Acceptance criteria: the implementer lists each criterion it couldn't meet or couldn't show it
    met (FR-590-2).
  - Missing tests: the acceptance tests, the test check script and the test standards cover them.
  - Code against the docs: the decision reviewer checks the implementer's listed decisions, and the
    finding labels cover the rest.
  - Design and standards: the doc reviewer and the decision reviewer check them.

### What's left for the owner

Phase 4 builds it.

- The implementer's result gets a list of each acceptance criterion in the run's issue that it
  couldn't meet, or couldn't show it met, with why. The workflow puts it in the PR's description
  (FR-590-2).
- When the PR lists a decision under FR-21 or a criterion under FR-590-2, the PR's description holds
  `Part of #<number>` in place of `Closes #<number>`. The PR can still be clean, and merge, and the
  issue stays open.
- In that case, the workflow posts one comment on the issue that lists each such decision and
  criterion, and links the PR. It moves the issue to Needs attention. The owner settles them in a
  session, and closes the issue.

### The merge queue

Phases 5, 6 and 7 build it.

- **Software-factory's own repo.** The CI workflow runs its checks on the `merge_group` event as
  well as on `pull_request`, since the merge queue starts its checks with that event. Once that's
  merged, the default branch requires the merge queue. GitHub's free plan for an organization
  allows a repository ruleset that requires the merge queue on a public repo.
- **The workflow adds a clean PR to the merge queue** when the run opens it (FR-590-1).
- **The init script** requires the merge queue for a project's default branch.

### The run supervisor after a run

Phase 8 builds it.

1. **A PR that isn't clean.** The run supervisor settles it as it does today, apart from the
   implementer's calls on open points, which the decision reviewer has checked. It settles each
   finding to check that the run couldn't, such as a fact about an outside tool that needs a real
   run, or a fix the fix validator didn't accept. Once it has settled them, it adds the PR to the
   merge queue. What it can't settle, it hands back as needing the owner.
2. **The pre-existing findings.** When the PR comment lists a pre-existing finding, the run
   supervisor checks each one for a bug, as it does today, right after the run ends. It doesn't
   wait for the merge. It checks the nits for a bug only when it reads the PR for something else,
   as in step 1.
3. **The wait.** It runs a script in the background that asks GitHub about the PR until the PR
   merges or leaves the merge queue, and waits for Claude Code's notice that the script ended. It
   makes no model call while it waits.
4. **A failed check.** When the merge queue removes the PR because a check failed, the script adds
   it to the merge queue once more before it ends, since a check can fail by chance, such as a test
   that calls a model. When the merge queue removes it again, or removes it for any other reason,
   such as a conflict, the script ends.
5. **A PR the merge queue removed.** The run supervisor finds out why, and resolves it as best it
   can, within the limits its prompt already sets, such as at most one rerun in all. When it can't,
   it hands back that the issue needs the owner, and the session that started it moves the issue to
   Needs attention and tells the owner.
6. **A merged PR.** It posts its comments on the later issues the merged work changes, and hands
   back its summary.

## Open points for the planner

- How the decision reviewer's findings are labeled: with the rubric's existing labels, or labels of
  its own.
- Which model and turn budget the decision reviewer gets.
- Whether the review command runs the decision reviewer on a PR made outside a run, from the
  decisions in the PR's description, as FR-47 would have it run every reviewer.
- How the workflow adds a PR to the merge queue, and whether the GitHub access a run has can do it.
- How the waiting script tells that the merge queue removed a PR, and why.
- What the merge queue does on a project whose default branch requires no checks, and what the init
  script does about it.

## Phases

Phases 1, 2, 3, 4 and 5 can be built at the same time. Phases 1 and 3 both change the review rubric,
so the second of them to merge takes the first one's changes in. Phase 6 needs phases 1, 2, 3, 4 and 5: until
the decision reviewer checks the listed decisions, a clean PR would merge with nothing checking
them. Phase 7 needs phase 5. Phase 8 needs phase 6.

### Phase 1. Retire V2

- Take V2 out of the review rubric and the doc reviewer's prompt, and label its kinds of problem as
  "Retiring V2" says.
- Replace FR-82, as "Spec changes the build makes" says.
- Write the role views again.

Done when no prompt or spec names V2, and a doc reviewer's review of a change that writes a Why
nobody gave reports it as F9, for the implementer.

### Phase 2. Let the implementer fix an acceptance test's comments

- Put an acceptance test file back only when the change touches a line that isn't a comment line,
  as "Acceptance test comments" says.
- Replace FR-68, FR-71 and FR-119.
- Tell the implementer it may fix an acceptance test's comments, and nothing else in it.

Done when a run whose implementer fixes a wrong rule comment in an acceptance test keeps the fix,
and a run whose implementer changes an assert in one has the file put back.

### Phase 3. The decision reviewer

- Add the decision reviewer as a role, with its prompt, its result and its place in the round, as
  "The decision reviewer" says.
- Make the spec changes "Spec changes the build makes" gives phase 3.
- Change the review rubric's opening, as "The decision reviewer" says.

Done when a run whose implementer lists a decision that breaks a spec item gets the decision
reviewer's finding, and a run whose implementer lists no decision doesn't start the decision
reviewer.

### Phase 4. What's left for the owner

- Add the implementer's list of criteria it couldn't meet, and the PR's `Part of` line, the comment
  on the issue and Needs attention, as "What's left for the owner" says.
- Make the spec changes "Spec changes the build makes" gives phase 4.

Done when a run whose implementer lists a decision with no reason opens a PR that's part of the
issue, posts the comment on the issue, and moves the issue to Needs attention.

### Phase 5. The checks run in the merge queue

- Run the CI workflow's checks on the `merge_group` event as well.

Done when the CI workflow runs on `merge_group`. Once this merges, the session that sent it through
the factory turns on the merge queue for the default branch, since a run can't change GitHub's
settings.

### Phase 6. The workflow adds a clean PR to the merge queue

- When a run opens a clean PR, add it to the merge queue (FR-590-1).

Done when a run's clean PR merges through the merge queue with nobody acting on it.

### Phase 7. The init script requires the merge queue

- Have the init script require the merge queue for a project's default branch, and make the spec
  changes "Spec changes the build makes" gives phase 7.

Done when the init script, run on a project's repo, leaves its default branch requiring the merge
queue.

### Phase 8. The run supervisor after a run

- Change the run supervisor's prompt, as "The run supervisor after a run" says.
- Add the waiting script.

Done when a run supervisor whose run opens a clean PR makes no model call between the end of the
run and the merge, other than for pre-existing findings.

## Retiring

- The decision reviewer's prompt, the rubric and the run supervisor's prompt hold what this
  blueprint says of them.
- The waiting script's top comment says what it waits for and why it adds a PR back once.
- Every issue in `issues` is closed.
