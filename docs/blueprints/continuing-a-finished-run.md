---
status: active
retired:
issues: [752, 753, 754, 755, 756, 757, 758, 759, 760, 761, 762]
---

# Continuing a finished run

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the continuation of a run that opened its PR: the items on a continuation in F-SEC-11,
the ones in T-SEC-15, and the spec changes under "Spec changes the build makes". It also plans how
the run supervisor and the issue orchestrator use a continuation.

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
- **The fix validator is the only role that checks the change** (FR-744-16). A continuation has no
  round (FR-458-1), no comment check and no decision reviewer.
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
3. The factory shows on the board that the issue is being worked on (FR-381-9), and takes the PR out
   of the merge queue (FR-744-9).
4. The workflow makes the working copy again (TD-744-2), or brings a kept one up to date (TR-744-3).
   It then runs the project setup in it (TR-526-1).
5. It takes in the acceptance test files (FR-744-2).
6. The implementer resumes its session with the fix request. The check step and the fix validator
   follow, through the code that handles the answers to the round's findings (FR-744-3).
7. The workflow pushes the run branch and brings the PR up to date (FR-744-15, FR-744-4, FR-744-5,
   FR-744-14, FR-744-6).
8. It removes the run's copies, as when a run opens its PR (TR-524-1).

A run can have more than one continuation. Each one's fix request and its jobs come after the last
one's in the run folder's records.

The parts below say what each step needs beyond the specs.

### The fix request

- **The command.** `tools/run-sfe.sh --resume --fix-request <file> <owner/name> <issue number>` asks
  for a continuation. The file is Markdown. The script refuses a file that's missing, or that holds
  nothing but blank space. It refuses `--fix-request` without `--resume`. The factory checks nothing
  else about the text, and passes all of it on, since no code reads its parts.
- **The record.** Once every check that can refuse the resume has passed, the script adds the fix
  request to `fix-requests.jsonl` in the run folder. Each fix request is one line, with its text and
  the time it was asked for, in UTC. The script writes the line whole, so that a stop never leaves
  half of one. The workflow still gets only `--resume`, and reads the fix requests from that file.
- **Done or not.** A fix request is done once the job list has the finish of the job that brings the
  PR up to date for it. When the SFE never starts, the fix request is recorded and not done, so a
  resume without `--fix-request` carries it on.
- **The one that counts.** Only the newest fix request's jobs are ever carried on (FR-744-12). Its
  text is then its own, after the text of each fix request since the last one that's done
  (FR-744-22). The implementer, the fix validator and the PR's new comment all get the whole of it,
  in order, with a line that says the latest one decides where two disagree. So nobody has to repeat
  an earlier fix request, and a later one can drop a part of it by saying so. Once the newest one is
  done, the ones it took in are done too.
- **Its ID** is `fix-request-` and its place in the file, such as `fix-request-1`. A short form such
  as `F1` would read as a finding label.
- **How it's handled.** The code that has the implementer answer a round's findings, and has the fix
  validator check the answer, treats the fix request as one important finding, with one answer and
  one verdict. It has no file, no line, no finding label and no reviewer. Each place that shows a
  finding leaves those out for it. In `reviews.jsonl`, the fix validator's line names the fix
  request's ID in place of a round number. In `agents.jsonl`, each line names the fix request the
  start or resume was for, or none for the issue's work.

### The job list

- **Three more jobs get a finish.** Without them, a resume would do the step again.
  - Opening the PR, or bringing it up to date. It's one kind of job, since it's the same step of the
    run. Its finish holds the PR's GitHub ID, its number and its URL, and the commit the job pushed.
    It's written after each of the job's requests has been tried, even when one after the PR was
    opened or changed has failed.
  - Making the working copy again. Its finish holds the commit the copy starts from. It also gets a
    start line, though it's no role's job, written before the workflow removes any older copy.
  - Taking in the acceptance test files. Its finish holds the files, the commit of the acceptance
    branch they came from, the run's commit that holds them, and the version each file goes back to
    when it's put back.
- **A job of a continuation names its fix request,** on its start line and its finish line. A job
  that names none is part of the issue's work. Each kind's count starts from 1 again for each fix
  request. So a later fix request finds its own jobs, whatever an earlier one left unfinished
  (TD-527-3).
- **An earlier fix request that isn't done** is run again as far as its jobs have a finish. At its
  first job with none, the workflow goes on to the next fix request. It does the same where that
  earlier continuation ended with an error, such as a check step that failed on its last try.
- **A resume in the middle of a job** goes on as today. A role's session is resumed, and a job of
  the workflow's own code runs again from its start. When there's no finish for making the working
  copy again, the workflow removes what's there and makes the copy from the start, as the admission
  phase does.

### The working copy

- **Whether the run has one** goes by the job list. Take the lines after the last finish of opening
  the PR or bringing it up to date. The run has a whole working copy when the newest line there for
  the job that makes it again, for any fix request, is a finish. A start with no finish after it says
  that the copy is gone or half made, even when an older copy had a finish. With a whole copy, the
  continuation goes on in it, with the changes that aren't on GitHub, since the implementer's session
  holds those changes. Otherwise the workflow makes the copy, for a new fix request and a resumed one
  alike, such as when the last continuation ended before it made one.
- **What it's made from.** The run branch as GitHub has it, with any commit the run didn't make. The
  workflow never rewrites the run branch, and never forces a push. When someone else pushes to it
  while a continuation goes, the push fails and the continuation ends with that reason.
- **Bringing a kept copy up to date** (TR-744-3). At each start or resume of a continuation, the
  workflow fetches the run branch, and merges in what the copy lacks. The merge keeps the copy's
  changes that aren't committed. It counts as failed when it conflicts, or when git refuses it because
  of those changes, and the workflow then leaves the copy as it was. A resume with no new fix request
  then ends with that reason, before the implementer starts. A new fix request has the copy made
  again from GitHub (TD-744-2). The message then tells the implementer that its changes for the
  earlier fix requests are gone.
- **A merge after some jobs have a finish.** Those jobs keep their records, and the check step doesn't
  run again only because of the merge. The PR's own checks on GitHub cover the merged work, as they
  cover any commit someone pushes to the PR.
- **What's worked out at each start or resume,** from the fetched run branch and never from a job's
  record: the PR's last commit on GitHub, the commits the run didn't make since the commit the last
  finish pushed, and the newest commit of the default branch that the run branch holds. This and the
  merge aren't jobs with a finish. They run each time, as the board's move and the project setup do.
- **Commits the run didn't make.** TR-744-2 has the workflow name them by ID and subject line, only
  as they are on the run branch's own line, as `git log --first-parent` gives them. A merge is then
  one entry, however many commits it brought in. The message also lists the files they changed that
  the run's work had changed too, since those are the ones the implementer's session remembers
  wrongly. An empty commit, such as one that starts the PR's checks, changes no file, so the
  implementer isn't told of it.
- **A run branch that holds newer commits of the default branch,** such as from a merge that
  resolved a conflict. Each check has to leave out other people's changes:
  - The doc check and the check of new spec item IDs compare the work with the commit the run started
    from. In a continuation, they compare it with the newest commit of the default branch that the
    run branch holds. That's the same commit when no one merged.
  - The list of changed protected files compares the work with the commit after the acceptance test
    files were taken in. In a continuation, it compares with the same commit of the default branch as
    the two checks above, and leaves out the acceptance test files by path, whichever commit took them
    in. That holds for the check step, for the fix validator's message and for the PR's description.
- **The notice to the implementer** (TR-381-4) says that the copy holds only the run branch's files,
  so anything git ignores is gone, apart from what the project setup makes.

### The acceptance test files

- The workflow compares the acceptance branch with the commit of it that the run last took files
  from. It takes in only what differs (FR-744-2), and commits it before the implementer starts. When
  nothing differs, it makes no commit. An earlier job that took files in counts only when its commit
  is in the working copy, since a copy made again can lack it.
- A run whose issue had no acceptance branch when it started, and has one now, gets that branch's
  files. When the acceptance branch is gone, the run keeps the files it has.
- A file that clashes with the default branch ends the continuation (FR-744-18). The check goes by
  the default branch as GitHub has it when the workflow takes the files in, not by the commit of it
  that the run branch holds. The workflow only reads the newer commits, and takes none of them in.
- The check that each test fails before the work (FR-126) isn't made again, since the work is there.
- **The version a file goes back to** (FR-597-1). When someone else's commit on the run branch
  changed an acceptance test file, such as the owner's fix on the PR, a put-back goes to that commit's
  version, so the run doesn't undo the fix. When the acceptance branch changed the same file since
  the run last took it, the acceptance branch's version wins, and is what a put-back goes to.
- Neither kind of file still counts as put back from before (FR-744-19).

### The answer and its check

- **What the implementer gets.** The fix request, the commits TR-744-2 names, and the acceptance test
  files that changed. The message says that the PR is already open, and that no round follows. The
  implementer fixes each problem in it, or declines the problem with a reason (FR-744-17). As for any
  result, its fields for the PR cover the whole of the run's work, not only this change.
- **An answer that fixes some problems and declines others.** The implementer declines the fix
  request by its ID, and the reason names each problem it declines and why. It fixes the others. The
  fix validator's message then gives that reason, and says that each problem the reason doesn't name
  counts as fixed. The fix validator checks every problem in the fix request, each as a fix or as a
  decline, and accepts the answer only when all of them hold (FR-744-21). Both prompts say that a
  decline can't rest on the issue not asking for the work, since the fix request asks for it.
- **How the implementer fixed it.** Its result gets one more field, which says in a few sentences how
  it fixed each problem in the fix request. It covers the whole continuation, across each try and
  each answer, and is empty in every other job. The PR's new comment gives it, with the reason of any
  decline (FR-744-5). The fix validator doesn't get it, since TR-439-1 has it judge a fix from the
  code.
- **The issue's body** is the one the admission phase recorded, for the implementer and the fix
  validator alike (TD-381-6). So the fix request has to hold anything the fix needs from a later
  change to the issue. An issue that has changed a lot needs a new run.
- **The check step runs in full on the first answer,** even when the answer changed no file. The
  acceptance test files can have changed, or the copy can hold changes from an earlier continuation
  that no check step passed.
- **The changes the fix validator gets** (TR-744-4) are everything since the last commit that the PR
  has on GitHub, in its first check and in its second. That includes what an earlier continuation
  left. They end at the working copy's last commit, with any merge in it (TR-744-3), and not at the
  commit the implementer's job recorded. A diff that ended there would show the commits a later merge
  brought in as undone. The one commit in its validation copy holds the PR's last commit on GitHub
  with the acceptance test files as they were taken in (TD-439-3). So its `git diff HEAD` shows none
  of the acceptance test writer's changes, and is empty only when nothing the implementer did goes on
  the PR (TR-467-1).
- **A protected file.** The fix validator's message lists each protected file those changes touch,
  with the implementer's reason (TR-744-4). Its prompt says when to accept such a change
  (FR-744-13).
- **A decline** goes in the new comment on the PR (FR-744-5), not under the declined findings in the
  PR's description, since it isn't a finding of the round.

### The merge queue

- As a continuation starts, and each time one is resumed, the workflow asks GitHub whether the PR is
  open, is in the merge queue, or is set to be added to it. It then takes the PR out, and turns that
  setting off (FR-744-9). It does this before any job of the continuation. GitHub's GraphQL API has
  the mutations `dequeuePullRequest` and `disablePullRequestAutoMerge` for this. Read their inputs in
  GitHub's reference before using them.
- When a request for this fails, the continuation ends with that reason, since the PR could merge
  without the fix.
- Just before the push, the workflow asks again whether the PR is open (FR-744-20).
- A continuation that ends early leaves the PR out of the merge queue. Someone found a real problem
  in it, and that problem isn't fixed.

### Bringing the PR up to date

- The workflow pushes the run branch first, then changes the PR's description, posts the new comment,
  and does what FR-744-6 gives. It tries each request even when another fails, and reports each one
  that failed, as when a run opens its PR.
- FR-744-6 goes by all the run has: its findings to check, its acceptance test files that are still
  put back, and the implementer's last result. A fix request the fix validator still doesn't accept
  is a finding to check. The comment on the issue (FR-76) gives it by its ID and its text.
- So a PR with a finding to check from the round isn't a clean PR after a continuation either, even
  when the continuation fixed what that finding named. The run supervisor adds it to the merge queue
  itself (FR-657-2).
- The new comment covers the whole continuation, with what happened before a stop in it. It takes the
  starts past their turn budget from the lines of `agents.jsonl` that name the fix request, and the
  files put back from the records of the fix request's jobs. The workflow's memory holds only what
  happened since the last resume.

### A continuation that ends early

- When a continuation ends before its change is on the PR, the issue and the board show it as for a
  run that ended without a PR (FR-744-10). The change stays in the kept working copy, and nothing is
  pushed (FR-744-11). The workflow makes no commit with the fixed message of TD-9, since that commit
  is only for a push.
- `run-end.json` has two more values for `outcome` (FR-429-2). `updated_pr` says the change is on the
  PR. `ended_before_pr_update` says it isn't. Both come with the PR's URL. The second also has the
  reason, and the usage limit's fields when it ended on one, so `--wait-for-reset` works as it does
  today.
- An end after the push counts as `updated_pr`, with each request that failed, as `opened_pr` does
  today.

### The progress comment

- The run's progress comment carries on, with the time of the resume, as for any resume (FR-745-5).
  The implementer's job has a name that says it answers a fix request (FR-745-9).
- The last line says that the run brought its PR up to date, or that the continuation ended before
  its change was on the PR, with the reason's first line. Both link the PR (FR-745-4).

### What `--resume` refuses

- **With a fix request,** the script refuses in the cases F-SEC-11 and T-SEC-15 give for any resume,
  and in these too:
  - The run's PR isn't open, or the run never opened one (FR-744-7).
  - The run's image can't continue a run (FR-744-8). An image that can has the label
    `software-factory.continues-runs`, with the value `true`. The script can be newer than the run's
    image, so it goes by the label and not by its own version.
  - The job list has no finish for opening the PR (TR-744-1).
- **Without one,** the script refuses a run that opened its PR when it has no fix request that isn't
  done (FR-381-13). When it has one, the script resumes the run while the PR is open (FR-744-7).
- **The copies it looks for** (TR-381-5), once the run has opened its PR. It looks for the working
  copy when the job list says the run has a whole one, as "The working copy" says, with a new fix
  request or without one. Without a new fix request, it also looks for the copy of each role's start
  line of the newest fix request with no finish. It looks for no other copy.
- When it can't ask GitHub about the PR, it ends with that reason and changes nothing, as today.

## The run supervisor

- **It continues the run in place of a new run** when its check of a finding to check shows a real
  problem the run's work caused, or when the acceptance test writer has fixed a test after acceptance
  test feedback on a run that opened its PR. One fix request holds everything it found. What it found
  goes in the fix request, not in the issue's Design section, since the run doesn't read the issue
  again.
- **It makes at most one continuation of its own.** That limit is apart from its one rerun
  (FR-654-1).
- **After that, a real problem goes to the owner,** even when it has its rerun left. It leaves the PR
  open, and hands back that the issue needs the owner, with what it found, so that the owner can
  allow another continuation.
- **It makes a new run instead** when the run's approach was wrong, when the issue has changed a lot,
  or when the factory refuses the continuation because the run can't be continued. A new run is still
  its one rerun, and its summary says why it chose one. When it has made its rerun already, the issue
  goes to the owner.
- **Before such a new run,** it does what FR-641-1 and the items beside it have it do today. It checks
  the PR's items for a bug, writes what it found and how it checked in the issue's Design section, has
  the acceptance test writer fix each test that touches, and closes the PR.
- **What it does with a refusal** depends on the reasons:
  - The run can't be continued: its image can't continue a run or is gone, a copy is gone, it used a
    checkout of the factory's repo, or its job list is missing or has no finish for opening the PR. It
    makes a new run.
  - Only a request to GitHub or Docker failed. It asks for the same continuation once more, and goes
    to the owner when that's refused too. A refused continuation doesn't count as its one.
  - Any other reason, such as a PR that's closed or merged, or an SFE that still runs the run. The
    issue goes to the owner.
- **A finding to check that a continuation fixed** counts as settled only when the implementer fixed
  its problem and the fix validator accepted the answer. It then doesn't keep the run supervisor from
  adding the PR to the merge queue, or from merging it (FR-657-2, FR-657-3).
- **A problem the implementer declined** isn't settled by the fix validator's verdict alone, since the
  run supervisor's own check had shown the problem was real. It weighs the implementer's reason. When
  the reason shows that its check was wrong, the finding is settled. Otherwise the issue goes to the
  owner. The same holds for a continuation the owner allowed.
- **It pushes no commit to the run branch while a continuation goes,** since the continuation's push
  would then fail.
- **A continuation that ends early** is handled by its reason:
  - The 5-hour usage limit: it resumes the run. That counts neither as its rerun nor as another
    continuation. Another usage limit goes to the owner (FR-654-3).
  - A fluke: it resumes the run, and that's its one rerun (FR-654-5). When the rerun is already made,
    the issue goes to the owner.
  - Anything else, such as an agent at its turn cap or a check step that failed on its last try: the
    issue goes to the owner. It doesn't split the issue, since the issue's work is already in a PR.
- **With the owner's permission, it makes one more continuation.** The issue orchestrator reserves an
  SFE slot, starts a run supervisor on the issue, and gives it the permission and what to fix. That
  run supervisor has no continuation of its own beyond the one allowed. It writes no acceptance tests
  and starts no new run first. When an acceptance test is what's wrong, it has the acceptance test
  writer fix that test before it continues the run. A refusal, or another real problem, goes back to
  the owner. Each permission covers one continuation.
- **After a machine stop,** a new run supervisor resumes the run (FR-653-2). It tells from
  `fix-requests.jsonl` whether the run was continued before, so it doesn't make a second
  continuation of its own.

## Spec changes the build makes

These items stay as they are until the phase that changes the run supervisor and the issue
orchestrator, since those agents' instructions carry them out today. Each new item gets its ID from
that phase's issue.

- **FR-641-1** and **FR-656-3** have the run supervisor close the PR and make a new run. The items
  that replace them have it continue the run. FR-656-3's reason, that a resumed run doesn't take in a
  fixed test, holds only for a run with no PR.
- **FR-641-2** and **FR-656-2** go by whether the run supervisor has made its rerun. They have to go
  by whether it has made its continuation too.
- **FR-654-4** has every refused resume go to the owner. A refused continuation is handled by its
  reasons, as "The run supervisor" says.
- **FR-655-1** has the run supervisor split the issue at a turn cap. It has to leave out a
  continuation. **FR-655-2** and **FR-655-6** are about a run that ends without a PR, so an item of
  its own says what follows a continuation that ends early.
- **FR-656-6**, **FR-657-8** and **FR-691-5** say which reruns the summary and the final report name.
  They name each continuation too, with what it fixed and why.
- **FR-657-2** and **FR-657-3** count a finding to check as settled when a continuation fixed it, or
  when the implementer's reason for declining it showed that the run supervisor's check was wrong.
- **The term Rerun** no longer covers a try after a finding to check is confirmed, unless it's a new
  run.
- **New items** hold the limit of one continuation, when a new run is made instead and what's done
  before it, that the PR stays open for the owner, what the run supervisor does with a problem the
  implementer declined, and what the issue orchestrator and the run supervisor do with the owner's
  permission.

These files outside the specs restate spec items this change edits, so the phase that builds an
item changes its copies too. Grep for each item's ID to find any other.

- The implementer's prompt and its acceptance test part: TR-22, TR-12, FR-597-1 and FR-744-17.
- The fix validator's prompt: TR-744-4, TR-439-5, TR-439-6, TR-467-1, TD-439-3, FR-744-13 and
  FR-744-21. Its step on looking for nothing else has to let it judge every change it's given for a
  fix request, since some can be from an earlier continuation.
- The decision reviewer's prompt, if it restates FR-648-1.
- The text the workflow writes about a file it put back: FR-597-1.
- The view files of the roles' prompts, which are made again from the prompts.
- `tests.md` in the factory standards: FR-597-1.
- `github.md` in the factory standards, where it says that a run that has taken the tests needs a new
  run to see a fix to them. Phase 6 changes it.
- The run supervisor's and the issue orchestrator's instructions, with the comments at their tops.
- The README, and the comment at the top of `tools/run-sfe.sh`.

## Phases

Phase 2 needs phase 1. Phases 3 and 4 need phase 2, and can be built at the same time. They change
some of the same code, so the second of them to merge takes the first one's changes in. Phase 5 needs
phases 3 and 4. Phase 6 needs phase 5, and an image published with it. Until phase 5 has merged,
nothing writes a fix request outside the tests, so no real run is continued.

### Phase 1. Make room for a fix request

It changes the shape of today's code, and nothing that a run does.

- Make opening the PR a job with a finish, and let a job's lines name a fix request, as "The job
  list" says. Let each line of `agents.jsonl` name one too.
- Have the code that answers findings and checks the answers take any findings, with the commit the
  answer starts from, in place of only a round's.
- Change the README's account of `jobs.jsonl` and `agents.jsonl`.

Done when a run goes as it did before, its job list holds the finish of opening its PR, and a resume
of a run that stopped just after that finish doesn't open a second PR.

### Phase 2. Answer a fix request

- Read `fix-requests.jsonl`, tell which fix request is carried on, make the working copy again, and
  run the project setup in it.
- Have the implementer answer the fix request and the fix validator check the answer, as "The answer
  and its check" says, with the changes to both prompts and the new field in the implementer's
  result.
- Give the notice TR-381-4 calls for in a copy made again.
- Give the progress comment's name for the job (FR-745-9).
- Until phase 4 merges, end a continuation once the answer's last check ends, with nothing pushed.

Done when a finished run whose run folder holds a fix request has its implementer's session resumed
in a copy made again, with the check step and the fix validator after it, and no finished job runs
again. A continuation that stopped at any of these jobs carries on from that job, and a newer fix
request takes in one that isn't done.

### Phase 3. What changed since the run finished

- Take in the acceptance test files, as "The acceptance test files" says.
- Bring a kept copy up to date (TR-744-3), tell the implementer of the commits the run didn't make
  (TR-744-2), and compare the work with the right commit of the default branch, as "The working copy"
  says.

Done when a continuation has a fixed acceptance test and keeps the implementer's comment fixes in the
others, and someone else's fix to an acceptance test on the PR's branch. It's also done only when a
run branch that took in the default branch passes the check step with no change of others counted as
the run's, and when a commit pushed after a continuation ended early doesn't keep the next one from
being pushed.

### Phase 4. Bring the run's PR up to date

The workflow updates the PR it opened, in place of opening one, and does what follows from it on the
board, on the issue and in the merge queue.

- Take the PR out of the merge queue as a continuation starts, as "The merge queue" says.
- Bring the PR up to date, as "Bringing the PR up to date" says, and remove the run's copies.
- End a continuation early, as "A continuation that ends early" says, with the two values of
  `outcome`.
- Give the progress comment's last line (FR-745-4).

Done when a continuation leaves its change, its description and its comment on the same PR, with the
board, the issue and the merge queue as FR-744-6 gives, and when one that ends early leaves the run
branch on GitHub as it was, says why on the issue, and can be resumed.

### Phase 5. A fix request with `--resume`

- `tools/run-sfe.sh --resume` takes `--fix-request`, records it for the workflow, and refuses only in
  the cases F-SEC-11 and T-SEC-15 give, as "The fix request" and "What `--resume` refuses" say.
- Give the image the label `software-factory.continues-runs`. It comes in this phase, so that only an
  image that can do all of a continuation has it.
- Say in the README and in the script's top comment how to continue a run, and add
  `fix-requests.jsonl`, the new outcomes and the new job kinds to the README's list of what the run
  folder holds.

Done when the script starts a continuation of a finished run, resumes one that stopped partway
without a fix request, and refuses in each case with every reason that holds and no change made.

### Phase 6. The run supervisor and the issue orchestrator

Their instructions follow "The run supervisor" above, with the spec changes.

Done when the instructions say what to do for each case there, and each item under "Spec changes the
build makes" and each of its copies says the same.

## Trying it for real

Once every phase has merged and an image with them is published, the session that runs the build
continues a real finished run: one whose PR is still open, with a small fix request. The run has to
have started from that image or a later one (FR-744-8). The session checks that no finished job ran
again, that the same PR has the change, its new description and the new comment, and that a
continuation stopped partway is resumed.

## Retiring

The issue that retires the blueprint does so once "Trying it for real" is done. By then, each fact
under "How a continuation goes" that no spec item holds is in its home, moved there by the phase that
builds it:

- a comment on the code that carries it out, such as why the check step runs on an answer that
  changed no file, or why the fix validator gets every change since the PR's last commit on GitHub;
- the README, for the options of `tools/run-sfe.sh` and the files in the run folder;
- the run supervisor's instructions, for how it writes a fix request.
