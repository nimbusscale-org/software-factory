---
status: active
retired:
issues: []
---

# Continuing a finished run

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the continuation of a run that opened its PR: the items on a continuation in F-SEC-11,
TD-744-1, TD-744-2, and the spec changes under "Spec changes the build makes". It also plans how the
run supervisor and the issue orchestrator use a continuation.

## Why

When the run supervisor finds one real problem in a finished run's PR, it closes the PR and reruns
the issue with a new run (FR-641-1, FR-656-3). The new run does the whole issue again for what's
often a change of a few lines. It costs about as much as the first run, and it can lose something
the first run's reviews had fixed. In the first run, an answer to the round's findings and the fix
validator's check of it cost a small part of that.

## What's settled

These hold for every phase.

- **A continuation is a resume.** The factory can already carry a run on after the usage limit, a
  machine stop or a fluke. A continuation is one more reason to do the same thing, so it goes through
  the same code (TD-744-1). There's no second command, no second way into the workflow and no copy of
  the code that carries a run on.
- **The code that's there changes to fit.** Where today's code assumes that a run opens its PR once,
  or that nothing follows the round's answers, change that code so it holds for every resume. Don't
  add a branch beside it for a continuation.
- **The same run carries on.** It keeps its run folder, its run branch (FR-381-3), its PR, its image
  (FR-381-8) and the implementer's session (TD-3).
- **The fix validator is the only role that checks the change.** A continuation has no round
  (FR-458-1), no comment check and no decision reviewer.
- **The run doesn't take in newer commits of the default branch.** The merge queue tests the PR with
  them. A PR that conflicts is handled as FR-657-4 has it today.
- **The factory doesn't count continuations.** The limit of one is the run supervisor's own rule, so
  the owner can allow more.
- **Only on the machine the run ran on,** as for any resume.

## How a continuation goes

A finished run's job list holds a finish for every job. So when the workflow runs its code again from
the start (TD-381-6), each job hands back its record, and nothing is left to do. A continuation adds
a fix request to the run's records, and the work it asks for is then the first job with no finish.

1. Someone asks for a resume, and gives a fix request with it. The fix request says what's wrong, how
   it was found, and what has to be true once it's fixed.
2. The factory records the fix request in the run folder. A continuation that stops partway is then
   resumed as any run is, with no need to give the fix request again.
3. The workflow makes the working copy again (TD-744-2), and runs the project setup in it (TR-526-1).
4. It takes in the acceptance test files (FR-744-2).
5. The implementer resumes its session with the fix request. The check step and the fix validator
   follow, through the code that handles the answers to the round's findings (FR-744-3).
6. The workflow pushes the run branch and brings the PR up to date (FR-744-4, FR-744-5, FR-744-6).
7. It removes the run's copies, as when a run opens its PR.

A run can have more than one continuation. Each one's fix request and its jobs come after the last
one's in the run folder's records.

## The run supervisor

- **It continues the run in place of a new run** when its check of a finding to check shows a real
  problem the run's work caused, or when the acceptance test writer has fixed a test after acceptance
  test feedback on a run that opened its PR. One fix request holds everything it found.
- **It makes at most one continuation of its own.** That limit is apart from its one rerun
  (FR-654-1).
- **After that, a real problem goes to the owner.** It leaves the PR open, and hands back that the
  issue needs the owner, with what it found, so that the owner can allow another continuation.
- **It makes a new run instead** when the run's approach was wrong, when the issue has changed a lot,
  or when the factory refuses the continuation. A new run is still its one rerun, and its summary
  says why it chose one.
- **With the owner's permission, it makes one more continuation.** The issue orchestrator starts a run
  supervisor on the issue, and gives it the permission and what to fix. That run supervisor writes no
  acceptance tests and starts no new run first. Each permission covers one continuation.

## Spec changes the build makes

These items stay as they are until the phase that changes the run supervisor and the issue
orchestrator, since those agents' instructions carry them out today. Each new item gets its ID from
that phase's issue.

- **FR-641-1** and **FR-656-3** have the run supervisor close the PR and make a new run. The items
  that replace them have it continue the run.
- **FR-641-2** and **FR-656-2** go by whether the run supervisor has made its rerun. They have to go
  by whether it has made its continuation too.
- **FR-654-4** has every refused resume go to the owner. A refused continuation becomes a new run,
  while the run supervisor has its rerun left.
- **FR-656-6**, **FR-657-8** and **FR-691-5** say which reruns the summary and the final report name.
  They name each continuation too, with what it fixed and why.
- **The term Rerun** no longer covers a try after a finding to check is confirmed, unless it's a new
  run.
- **New items** hold the limit of one continuation, when a new run is made instead, that the PR stays
  open for the owner, and what the issue orchestrator and the run supervisor do with the owner's
  permission.

## Phases

### Phase 1. Carry on a finished run with a fix request

The workflow records the fix request, makes the working copy again, takes in the acceptance test
files, and has the implementer answer the fix request and the fix validator check the answer.

### Phase 2. Bring the run's PR up to date

The workflow updates the PR it opened, in place of opening one, and does what follows from it on the
board, on the issue and in the merge queue.

### Phase 3. A fix request with `--resume`

`tools/run-sfe.sh --resume` takes a fix request, passes it to the workflow, and refuses only in the
cases F-SEC-11 and T-SEC-15 give.

### Phase 4. The run supervisor and the issue orchestrator

Their instructions follow "The run supervisor" above, with the spec changes.

## Trying it for real

Once every phase has merged and an image with them is published, the session that runs the build
continues a real finished run: one whose PR is still open, with a small fix request. It checks that
no finished job ran again, that the same PR has the change, its new description and the new comment,
and that a continuation stopped partway is resumed.

## Open points for the planner

- **What of today's resume code changes, and in which phase,** so that every resume goes through it.
  That includes whether a phase that only reshapes that code comes first, and which phases can be
  built at the same time.
- **How a fix request is given and recorded.** Its shape, how `tools/run-sfe.sh` takes it, and how a
  resumed run tells a fix request that's done from one that isn't.
- **A run that a version of the factory from before this build made.** Its image can't take a fix
  request (FR-381-8), while the script that asks for the continuation can be newer.
- **A continuation that ends without finishing.** Which of FR-13, FR-14 and FR-34 hold when the PR is
  already open, whether unfinished changes go on its branch, and what the record of how the run ended
  holds (FR-429-2).
- **A PR that could merge while a continuation goes,** such as one already in the merge queue.
- **Whether the implementer and the fix validator get the issue as it was when the run started,** or
  as it is now. The run supervisor and the owner can change the issue in between.
- **A fix that changes a protected file, or adds a decision,** with no decision reviewer to check it.
- **An agent that reaches its turn cap or goes past its turn budget in a continuation.** FR-655-1 has
  the run supervisor split the issue, which doesn't fit work that's already in a PR.
- **What the progress comment says about a continuation** (FR-745-4, FR-745-5, FR-745-9).
- **A PR branch with commits the run didn't make,** such as an empty commit the run supervisor pushed
  to start its checks.
