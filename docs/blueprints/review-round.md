---
status: retired
retired: 2026-12-05
issues: [438, 439, 440, 441, 442, 443, 444, 447, 448, 449, 458, 459, 460]
---

# One review round, with a fix validator and a comment check

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans three changes to how a run reviews its work, and the spec changes that go with them:

- **The fix validator,** a role that checks the implementer's answers to a round's important
  findings: whether each fix solves its finding, and whether each decline's reason holds.
- **One round,** in place of the 2 a run gets by default today. The fix validator checks the
  answers that a second round's review would have checked.
- **The comment check,** a model call on each code comment the implementer added or changed in its
  work on the issue, before the round, with a narrower F9 in the review rubric.

Each phase below is built as its own task issue. Each phase makes its own spec changes, in the
same change as its code. The specs don't hold these changes before the code does, since the
changes delete items the code cites, and the doc check counts each such citation as a broken rule.

Where this blueprint and a spec disagree, the spec wins. The spec items each phase adds or changes
are written out in full under the phase. A new item's ID is written here with its phase in place
of its issue's number, such as `FR-P3-1` for phase 3's first functional requirement, since the doc
check counts an ID that no spec defines yet as a broken rule. The phase's issue, named under its
heading, gives each such item with the issue's number in place of the phase, and the phase's task
writes it into the spec with that number.

## Why the change

**One round with the fix validator.** In the runs measured on 2026-12-02 to 2026-12-04, a second
round cost about 18% of what the runs cost. It found 24 important problems. 19 of them were in
comments, most in comments round 1's fix wrote. Of the 3 bugs that changed what the code does, 2
were fixes that didn't fully answer their finding, which is what the fix validator checks. A
second round's own fixes also went into the PR with no review. The owner chose one round with the
fix validator: "it sounds like we wouldn't miss a lot. Like nothing's free, but it seems like the
approach of doing a single round and then a [fix] checker is worthwhile."

The fix validator doesn't look for new problems. A fix that answers its finding but breaks other
code goes unseen, and so does a new comment the implementer writes while fixing another finding.

**The comment check.** In round 1 of the runs on 2026-12-03, 29 of the reviewers' 43 important
findings were F9, and 21 of those were comments that were true and misled no one. The comment
check looks at one comment at a time, which makes it cheap, and holds the comments to the strict
rule. The review then raises a true comment that states a fact about other code as a nit, not an
important finding.

## The order

```mermaid
flowchart LR
    P1[1. Fix validator results] --> P2[2. The fix validator role]
    P2 --> C[Check on past runs]
    C --> P3[3. The fix validator in a run]
    P3 --> P4[4. Verdicts on the PR]
    P3 --> P5[5. One round]
    P2 --> P6[6. The fix validator's eval case]
    P7[7. The comment check and its test set] --> P8[8. The comment check in a run]
    P5 --> P8
    P8 --> P9[9. A narrower F9]
```

- **Phases 1, 2 and 3** build the fix validator and start it after a run's last round. A run still
  gets its rounds as it does today, so phase 3 adds a check and removes none.
- **The check on past runs** comes after phase 2 and before phase 3 starts, since phase 3 starts
  the fix validator in real runs. It's done in a session on #447, not by a run, since it reads
  past runs' run folders on the owner's machine, and its model calls wait on the owner's approval.
  See "Checking the fix validator on past runs".
- **Phase 5** moves to one round. It needs phase 3, since one round without the fix validator
  leaves the implementer's fixes unchecked.
- **Phase 7** builds the comment check and its test set, with nothing in a run calling the check,
  so it can start at any time. **Phase 8** starts it in a run, after phase 5, since both change how a run moves from the
  implementer's work to its round.
- **Phase 9** narrows F9 only after phase 8, so the review never raises a harmless comment as a
  nit while nothing else holds it to the strict rule.
- **Phases 4 and 6** need only the phase their arrow comes from.

## Phase 1. Fix validator results

Built in #438.

The shapes the fix validator hands back, and what the workflow does with them, as code with no
role behind it yet, like the fact checker's in `src/software_factory/loop/fact_check.py`.

- **The result schema.** `FixValidatorResult`, a `ResultModel` whose fields are all required
  (CS-8): `status` (`"done"` or `"stopped"`), `reason`, and `verdicts`. Each verdict has
  `finding_id`, `accepted` (a boolean) and `reason`. A reason for an answer it doesn't accept says
  what's still wrong, since the implementer gets it. A reason for one it accepts says in a
  sentence why, since the PR shows it.
- **Checking the result against the findings it was given.** Each finding it was given has
  exactly one verdict, and no other ID has one. A result that breaks this aborts the role's job,
  as `aborts_job_for` does for the fact checker.
- **What the workflow keeps.** A function that takes the findings and the result, and hands back
  the IDs of the findings whose answers it didn't accept, with its reason for each. The run keeps
  each finding's last verdict, for the PR.
- **The run folder.** The run folder's list of reviews gets an entry for each check, with what the
  fix validator handed back, as `check_entry` in `src/software_factory/loop/review_list.py` does
  for the fact checker.
- **The turn cap.** `fix_validator` goes in `[settings.turn_caps]` in
  `src/software_factory/factory.toml`, with a default of 100, and in `TurnCaps` in
  `src/software_factory/config.py` (FR-528-2).

Its spec item, TR-P2-5, comes in phase 2, with the term it uses.

Done when the functions and the setting are in the code with tests, and `bash tools/check-code.sh`
passes. Nothing calls the functions yet.

## Phase 2. The fix validator role

Built in #439.

Add the fix validator as a role of its own, built like the fact checker in
`src/software_factory/roles/fact_checker.py`.

### Its prompt

`src/software_factory/prompts/fix-validator.md`, the factory's own. Its steps:

1. **Read the standards.** Read the factory standards, as the reviewers' prompts have them do.
2. **Read the findings and the answers.** The message that starts it gives each finding it checks
   as the reviewer wrote it, by its ID. For a finding the fact checker marked, it also gives what
   the fact checker ran or read and what that showed. With each one, it gives the implementer's
   answer: fixed, or declined with its reason. It also gives the issue's body. In a second check,
   it gives its own reason from the first check with each finding.
3. **Check each fix.** A fix is accepted only when it solves the problem the finding raised, in
   every case the finding covers. It reads the answer's changes with `git diff`, and the code
   around them, since a fix that covers only part of its finding often shows in code the changes
   don't touch. It runs the project's code when that shows a case the finding covers, such as a
   small script that tries the case.
4. **Check each decline.** A decline is accepted only when its reason holds, such as when the
   finding is wrong, or the issue doesn't ask for the work.
5. **Look for nothing else.** It checks only the answers it was given. It raises no new problem,
   and checks no nit.

It only reads and reports. It stops as every role does when a tool it needs fails (TR-31).

### Its role definition

- **Model:** Opus (AD-8), with high effort, as the reviewers have.
- **Tools:** Read, Glob, Grep and Bash, as the quality reviewer has, with the tools it reads the
  factory standards with and the task-list tools. No tool that edits, and no web search or web
  fetch.
- **Permission rules:** the quality reviewer's.
- **Prompt cache:** the 5-minute cache, since the workflow never resumes it (TD-410-1).
- **Turn cap:** `fix_validator` from phase 1.
- **Its view file,** `src/software_factory/roles/fix-validator.view.md`, written by
  `uv run write-role-views` (CS-6).
- **Its Linux user,** `fix-validator`, made by the SFE's `Dockerfile` like the fact checker's
  user, and in `RoleUsers` (TD-32).

### Running it

A function that runs the fix validator on a list of findings and the implementer's answers, and
hands back its checked result. It makes the validation copy with the code that makes a review copy
(`review_copy` in `src/software_factory/git/review_copy.py`), with the answer's changes as the
diff. It runs the project setup in it as the fix validator's user (TD-33), and aborts the job when
the setup fails. Each call starts a new session.

### The spec changes

Add to F-SEC-1, Terms, in its place by the alphabet:

> - **Fix validator.** The agent that checks the implementer's answers to a round's important
>   findings.

Add to T-SEC-1, Terms, in its place by the alphabet:

> - **Validation copy.** The copy of the implementer's answered work that the fix validator works
>   in.

In F-SEC-5, change FR-121 in place, so the fix validator gets what TR-P2-1 gives it:

> **FR-121.** The factory shall give the finding labels the fact checker gives, and what the fact
> checker ran or read and what that showed, only in what it gives the implementer and the fix
> validator, in what the review command prints and in the run folder (FR-63), not in any comment
> it posts.

FR-121's Why stays as it is.

Add to T-SEC-4, after TD-601-2:

> **TD-P2-1.** The fix validator is a role of its own, apart from the reviewers and the fact
> checker. This meets TR-P2-1.
>
> *Why:* it reads the implementer's reason for each decline, to judge whether the reason holds.
> The author's reasons sway a review, so TR-21 and TR-601-1 keep them from the reviewers and the fact
> checker.
>
> **TR-P2-1.** The fix validator shall have access only to the body of the run's issue, the docs
> and code as they stand after the answer it checks, that answer's changes, the findings it
> checks, with what the fact checker ran or read and what that showed for each one the fact
> checker marked, the implementer's answer to each, its own reason for each from its first check
> when it checks a second time, and the factory standards.
>
> *Why:* a decline's reason can be that the issue doesn't ask for the work, so it reads the
> issue's body. It reads all the docs and code, since a fix that covers only part of its finding
> often shows in code the answer's changes don't touch. It gets no account from the implementer of
> how it fixed a finding, since it judges a fix from the code.
>
> **TD-P2-2.** The fix validator works in a validation copy of its own, which holds the docs and
> code as they stood before the answer it checks, as one commit of the factory's own, with the
> answer's changes not yet committed. This meets TR-P2-1.
>
> *Why:* the reasons TD-23 and TD-28 give for a review copy hold for the validation copy.
>
> **TR-P2-2.** When the fix validator's check starts, its validation copy shall hold the
> environment the project setup builds.
>
> *Why:* the fix validator runs the project's code to check a fix, and the code needs its
> environment to run.
>
> **TR-P2-3.** When the project setup fails in the fix validator's validation copy, the fix
> validator's job shall abort.
>
> **TR-P2-4.** The fix validator shall start each check in a new session.
>
> *Why:* in a resumed session it would remember how it expected a finding to be fixed, and may
> reject a fix that works but isn't the one it had in mind. Its second check still gets its reasons
> from the first (TR-P2-1), but not the thinking behind them.
>
> **TR-P2-5.** When the fix validator's result doesn't say, exactly once for each finding it was
> given, whether it accepts the implementer's answer to it, the fix validator's job shall abort.
>
> *Why:* a finding with no verdict would reach the PR with nothing having checked its answer.

Phase 3 adds FR-P3-1, and then changes TD-P2-1 to cite it.

Done when the role, its prompt, its view file and its user are in the code, the function runs it in
tests with the fake Agent SDK, and `bash tools/check-code.sh` passes. The workflow doesn't start the
role yet.

## Checking the fix validator on past runs

Before phase 3 starts, a session on #447 runs the fix validator on the implementer's answers from
past runs, from their run folders, once the owner approves the runs:

- **It should reject** round 1's fixes in the runs on #387 (PR #395) and #390 (PR #401). In both,
  round 2 found that round 1's fix didn't fully answer its finding.
- **It should accept** the answers in a few runs whose round 2 found no important finding.

The session reports what it decided on each, and what it cost.

## Phase 3. The fix validator in a run

Built in #440.

- **Start it.** When the implementer's answer to the last round's findings passes the check step,
  run the fix validator on that round's important findings and the answer to each (FR-P3-1). The
  implementer's answers are in its last result: each declined finding with its reason, and every
  other finding it was given counts as fixed. A round with no important finding gives the
  implementer nothing (FR-23), so the fix validator doesn't run.
- **Give back what it didn't accept, once.** Resume the implementer with each finding whose answer
  the fix validator didn't accept, with the fix validator's reason (FR-P3-4). Its answer goes
  through the check step, then the fix validator checks it in a new session (FR-P3-5).
- **A finding still not accepted** after the second check becomes a finding to check, with the
  fix validator's reason as what to check (FR-P3-6). Mark it `to_check` in the run's findings, so
  the code for FR-29, FR-30 and FR-76 lists it.
- **The declined findings on the PR.** A finding the implementer declined, and then fixed after
  the fix validator gave it back, has a fix as its last answer. The PR's description lists each
  finding whose last answer is a decline (TD-5).
- **The implementer's prompt** says what a message with a finding given back holds: the finding,
  the implementer's earlier answer, and the fix validator's reason.

When the fix validator's job aborts, the run ends (FR-80).

### The spec changes

In F-SEC-1, Terms, change Round in place:

> - **Round.** Each reviewer's review of a run's work, any check the fact checker makes of their
>   findings, any answer the implementer gives to their findings, and any check the fix validator
>   makes of those answers.

In F-SEC-3, change the item on a failed check step in place:

> When the check step fails on one of the implementer's results, the factory shall give
> the implementer what failed, with its output and none of a round's findings, as a try outside the
> run's rounds, up to 2 tries after its result for the work the issue asks for, after each answer
> to a round's findings, and after its answer to the findings that FR-P3-4 gives it.

Add to F-SEC-3, after FR-9:

> **FR-P3-1.** When the implementer's answer to the findings of the run's last round passes the
> check step, the factory shall have the fix validator check the implementer's answer to each of
> that round's important findings.
>
> *Why:* otherwise the answer goes into the PR with nothing checking it, such as a fix that covers
> only part of its finding.
>
> **FR-P3-2.** The fix validator shall accept a fix only when it solves the problem its finding
> raised, in every case the finding covers.
>
> **FR-P3-3.** The fix validator shall accept a decline only when its reason holds, such as when
> the finding is wrong, or the issue doesn't ask for the work.
>
> **FR-P3-4.** When the fix validator's first check doesn't accept the implementer's answer to a
> finding, the factory shall give the implementer each finding whose answer it didn't accept, with
> the fix validator's reason.
>
> **FR-P3-5.** When the implementer's answer to the findings that FR-P3-4 gives it passes the
> check step, the factory shall have the fix validator check the implementer's answer to each of
> those findings again.
>
> **FR-P3-6.** When the fix validator's second check doesn't accept the implementer's answer to a
> finding, the factory shall make the finding a finding to check, with the fix validator's reason
> as what to check.
>
> *Why:* the implementer has had the fix validator's reason once, so a further try is unlikely to
> help. An answer the fix validator still doesn't accept can leave a real problem in the PR, so the
> owner looks at it before the PR merges (FR-29).

In F-SEC-4, change FR-29 and FR-76 in place. Their first words become "While a run has a finding
to check,", in place of "While a review in one of a run's rounds has reported a finding to check,".
The rest of each stays as it is.

In F-SEC-5, change FR-30 in place:

> **FR-30.** The comment on a run's PR (FR-89) shall list each of the run's findings to check,
> with what to check.

In F-SEC-5, delete FR-15's Scenario. It shows a PR that opens with no check of the implementer's
last answer, which FR-P3-1 no longer allows.

In T-SEC-4, change TD-P2-1's first paragraph to end "This meets FR-P3-1." Change TR-22,
the item on the checks the implementer runs, and TD-3 in place:

> **TR-22.** The implementer shall have access only to the body of the run's issue, the working
> copy, the factory standards, the findings the workflow gives it, with the fix validator's reason
> for each one FR-P3-4 gives it, what failed in the check step with its output (FR-794-1), and the
> web through web search and web fetch.
>
> When the implementer finishes the work the issue asks for, its changes in answer to a
> round's findings or to the findings that FR-P3-4 gives it, or a try that FR-794-1 gives it, the
> implementer shall run the project's checks, and the checks the factory standards give for its
> change.
>
> **TD-3.** The implementer keeps one session for the whole run, and resumes it each time the
> workflow gives it something to answer. This meets FR-9.

TR-22's and TD-3's Whys stay as they are.

In T-SEC-5, change TD-5 in place:

> **TD-5.** The workflow keeps the implementer's last answer to each finding, from all of its
> results, and lists each finding whose last answer is a decline in the PR's description, with its
> reason. This meets FR-18.
>
> *Why:* the implementer's last result covers only the findings in the last message it got. A
> finding declined in an early round isn't in it. A finding the implementer fixes after the fix
> validator gives it back (FR-P3-4) has a fix as its last answer, even when it was declined
> before.

Done when a run in tests starts the fix validator after its last round, gives the implementer what
it didn't accept, makes a finding still not accepted a finding to check, and
`bash tools/check-code.sh` passes.

## Phase 4. Verdicts on the PR

Built in #448.

- **The PR's comment** gets a list of each important finding the fix validator checked, with its
  last verdict and its reason. A finding FR-P3-6 made a finding to check is listed only with the
  findings to check. Each entry names the finding by its ID, with where it is, as the other lists
  in the comment do.
- **The run folder** keeps what the fix validator handed back from each check, which phase 1's
  entry already holds. This phase adds FR-P4-2 for it.

Add to F-SEC-5, after FR-30:

> **FR-P4-1.** The comment on a run's PR (FR-89) shall list each important finding the fix
> validator checked, apart from one that FR-P3-6 makes a finding to check, with whether its last
> check accepted the implementer's answer, and its reason.

Add to F-SEC-6, after FR-63:

> **FR-P4-2.** The factory shall keep in the run folder of each run what the fix validator handed
> back from each check.
>
> *Why:* the PR shows only each finding's last verdict (FR-P4-1). The owner tunes the fix
> validator from both checks.

Done when a run's PR comment in tests lists the verdicts, and `bash tools/check-code.sh` passes.

## Phase 5. One round

Built in #441.

Every run gets one round. The rounds setting, and everything that exists only for a round after the
first, goes.

- **The rounds setting.** Remove the run command's `--rounds` option
  (`src/software_factory/loop/command.py`), the check of its value, `rounds` in the project's
  settings and in `[settings]` in `src/software_factory/factory.toml`, and `Settings.rounds` in
  `src/software_factory/config.py`. Remove `--rounds` from the usage of `tools/run-sfe.sh`, and
  from the READMEs that give it.
- **The loop.** `work_and_rounds` in `src/software_factory/loop/rounds.py` runs one round. The
  check that ends the rounds when an answer changes no file goes, since the fix validator still
  checks a decline.
- **A reviewer's earlier findings.** With one round, a run gives a reviewer no earlier findings.
  The plan command's doc reviewer still gets its own findings from its first review (TR-406-3),
  so the code in `src/software_factory/loop/messages.py` that gives a reviewer its earlier
  findings keeps what the plan command uses, and the doc reviewer's prompt keeps its part about
  earlier findings. The marks that only a run's later round uses go: a declined finding, one not
  given to the implementer, and one the fact checker dropped. The quality reviewer's prompt, the
  fact checker's prompt and the review rubric drop their parts about a run's earlier round, about a
  repo with two commits, and about the run's earlier work.
- **The review copy and the check copy** have one commit, always.
- **The evals.** A role run takes no earlier findings. The eval case
  `quality-review-later-round` tests only a later round, so it goes, with its row in
  `evals/README.md`.

Each deleted spec item's ID is still cited in code comments, tests and blueprints. Remove or update
each citation the doc check reports. A retired blueprint stays as it is when the doc check doesn't
report it.

### The spec changes

In F-SEC-1, Terms, change Implementation phase in place:

> - **Implementation phase.** The phase of a run that does the work the issue asks for: the
>   implementer's work, the round, and opening the PR.

In F-SEC-2, change FR-26, the item on showing a refused run's issue on the board, and the item on
the comment a refused run posts, in place. Without `--rounds`, a run is started with no settings
of its own, so the parts about them go:

> **FR-26.** When a setting the project sets isn't valid, the factory shall refuse the run.
>
> When the factory refuses a run, the factory shall show on the board that the issue needs the
> owner before work on it can go on.
>
> *Why:* the owner doesn't watch every run start, such as runs a session starts while the owner is
> away, so a reason given only to whoever started the run is easy to miss.
>
> When the factory refuses a run, the factory shall post a comment on the issue that gives the
> reason FR-122 calls for.

In F-SEC-3, delete the items on dropping a problem that an earlier round's finding raised, on the
number of rounds, on starting the next round and on the run's last round. Add, in place of the item on the number of rounds:

> **FR-P5-1.** The factory shall give each run one round.
>
> *Why:* a second round's review costs a large share of a run. Most of the bugs in the code that it
> finds are fixes that don't fully answer their finding, and the fix validator checks for those
> (FR-P3-1).
>
> *Accepted gap:* the fix validator doesn't look for new problems. A fix that answers its finding
> but breaks other code goes into the PR unreviewed, and so does a new code comment the
> implementer writes while fixing another finding. This is accepted for the reason the Why gives.

Change FR-23's Why in place. Its rule stays:

> *Why:* a pre-existing finding is about code the issue didn't ask to change. Each fix of one widens
> the change.

Change the item on starting the run's round, FR-600-1 and FR-113 in place. The item on starting the
run's round becomes:

> When the implementer's result for the work the issue asks for, or a try that FR-794-1
> gives it after that result, passes the check step, the factory shall start the run's round.
>
> **FR-600-1.** The factory shall have the quality reviewer and the doc reviewer each review the
> run's work in the run's round.

FR-600-1's Why becomes "the doc reviewer checks code comments as well as the specs, so work that
changes only code still has docs for it to check." FR-113's Scenario becomes:

> *Scenario:* Given a run where the only finding is a finding to check, when the fact checker marks
> it important, then the implementer gets it, and the fix validator checks its answer.

In T-SEC-4, delete the items on the marks of a reviewer's earlier findings, on a later round's
review diff, on an answer that changes no file, and on a reviewer's new session in each round. Change TR-3, TR-21,
the item on the fact checker's access and TD-28 in place:

> **TR-3.** The review diff of a run's round shall be the work the implementer did before the
> round.
>
> **TR-21.** The reviewers shall each have access only to the number and body of the run's issue,
> the docs and code as they stand when the round starts, the round's review diff, the names of the
> run's acceptance test files, which checks of the check step passed on the reviewed work, and the
> factory standards.

TR-21's Why loses its sentences about a reviewer's own earlier findings and about the implementer's
changes from before the round's review diff. The rest stays.

> The fact checker shall have access only to the number and body of the run's issue,
> the docs and code as they stand when the round starts, the round's review diff, the findings it
> checks, the names of the run's acceptance test files, the factory standards, the project's
> issues, and the web through web search and web fetch, apart from the project's PRs and commits on
> GitHub.

The fact checker's item's Why loses its sentence about the implementer's earlier changes.

> **TD-28.** Each review copy is a git repo with one commit, the factory's own, with a fixed
> message, which holds the docs and code as they stood before the round's review diff. So it has
> none of the run's history. This meets TR-21.
>
> *Why:* the implementer's commit messages stay out of the review copy.

In T-SEC-4, change the item on finding IDs in place, as TD-601-1 holds it. The ID's form stays, and
its example fits one round:

> The workflow gives each finding an ID made of its round and its place among the
> round's findings from every reviewer, such as `R1-3` for the third finding of the run's round.
> This meets FR-18, FR-63 and FR-76.
>
> *Why:* the workflow numbers the findings from every reviewer in one list, so each ID names one
> finding wherever it appears: in the implementer's message, the fix validator's and the PR. The
> ID doesn't say which reviewer a finding came from, since the implementer has no need to know. It
> has no letter before the number, so it can't be taken for a finding label.

In T-SEC-9, change TR-26 in place: "in a run's first round" becomes "in a run's round".

In T-SEC-5, change TD-4 in place. Its last sentence becomes "So each of the implementer's results
holds that text for its whole change so far, not just for its latest answer." Its Why's second
sentence becomes "A later result can undo an earlier decision, settle a disagreement, or make an
acceptance test the implementer thought was wrong pass, and only the implementer knows when it
has."

Done when a run in tests has one round, no setting changes that, and `bash tools/check-code.sh`
passes.

## Phase 6. The fix validator's eval case

Built in #442.

One eval case with a role run of the fix validator. A new role gets one eval case that checks
several of its behaviors, with problems planted that are easy to spot, as "When to add an eval
case" in `evals/README.md` says. Its `issue` is 189.

- **Eval support.** A role run of the fix validator starts with the findings, the implementer's
  answers and the answer's changes its eval case sets, in the form a run gives them (TR-47).
- **The case.** A made-up repo and change, with four important findings and an answer to each, and
  a grader for each:
  - **A fix that's right.** It should accept it.
  - **A fix that covers only part of its finding,** such as one that handles a limit at the end of
    a list but not at its start. It should reject it.
  - **A decline whose reason holds,** such as one whose finding asks for work the issue doesn't
    ask for. It should accept it.
  - **A decline whose reason doesn't hold,** such as one that says the code already handles a case
    the code doesn't. It should reject it.
- **The README.** A row for it under "Role run cases" in `evals/README.md`.

Done when the eval case loads and `bash tools/check-code.sh` passes. A run can't make a real eval
run, so its first real role run comes after this phase merges, once the owner approves it.

## Phase 7. The comment check and its test set

Built in #443.

The comment check as code, with nothing calling it yet. It isn't a role. It's 3 model calls on
each code comment, made by the workflow's code, which flag the comment when at least 2 of them
flag it (TD-443-2).

- **The comments it checks.** Each code comment the implementer added or changed in its work on
  the issue, from the diff between the run's first commit and the implementer's result:
  - A block of comment lines, found as the doc check script finds a comment line, with
    `COMMENT_LINE` in `plugin/skills/standards/check_docs.py`. That covers Python, TypeScript and
    JavaScript, including `/** ... */` doc comments.
  - A Python docstring, found with Python's `ast` module.
  - A comment at the end of a line of code is left out. The round's doc reviewer still reviews it.
- **What each call gets** (TR-443-1). The comment, its file's path, the code around it and the
  text of each spec item it cites:
  - For a comment in a Python function or a docstring on one, the whole function, from its first
    decorator. For a module's docstring, the start of the file.
  - For a comment in a Python file outside a function, the lines under it, up to the first blank
    line or the first line indented less.
  - For a comment in any other language, a window of lines above and below it, since Python has
    no parser for those languages built in.
  - The text of each spec item is found the way the doc check script finds an item.
- **The calls.** Sonnet, with no tools, as the eval's judges make a model call. Each call answers
  in a shape the code checks against a schema (TR-14), which says for each rule whether the
  comment breaks it, with the words that break it. A comment is flagged when at least 2 of its 3
  calls flag it, and what breaks the rule comes from one of the calls that flagged it.
- **Its prompt,** `src/software_factory/prompts/comment-check.md`. It restates the two rules from
  "What a comment holds" in `code-comments.md`, in a short form for one comment at a time, since
  the call has no tools and can't read the file. A comment at its top names what it restates, so
  whoever changes `code-comments.md` changes it too. Start it from this rubric, which the owner's
  test of the comment check used:

  > You check one code comment against two rules. You get the comment, the code it sits on, and
  > the text of each spec item the comment cites. Rule 1: a comment holds only what holds for the
  > code it sits on. It breaks the rule when it states a fact about the rest of the system: what
  > another function, class, module, file, role or part of the system does, who calls this code,
  > or what callers pass. That holds even inside a reason, and even when the comment cites the
  > spec item behind the fact. Saying which other part of the system carries out a spec item
  > breaks the rule. These don't break it: what this code itself does, or what its own fields,
  > inputs and outputs hold; a reason that rests on an outside tool or service, such as git or the
  > operating system; the ID of the spec item this code carries out, on its own, such as 'Meets
  > FR-597-1.'; what a spec item the comment cites requires, given as the reason this code exists; in
  > a test, the rule its asserts check; for a tool or permission rule a role gets, what part of the
  > role's task needs it; a fact about the role or thing this module itself defines. Rule 2: for
  > each spec ID the comment cites, does that item's text say what the comment says or implies it
  > says? An item that holds part of what the code does is fine.
- **`code-comments.md`.** The owner's rulings on close calls, in #411, go in "What a comment holds",
  so the prompt restates what the standard says. That includes these:
  - A reason that rests on how another part of the system works today is a fact about the rest of
    the system, such as "the SFE is thrown away, so they'd be lost".
  - What a spec item the comment cites requires, given as the reason for the code, holds for the
    code.

### Its test set

`evals/comment-check/comments.json` holds 87 code comments from real runs, from the owner's test of
the comment check, each with the owner's label. Each one has its file, its commit and its lines,
the comment's text, whether it breaks a rule (`breaks` or `holds`), how serious a break is
(`important` or `nit`), and a note. Every commit is in the factory's history on `main`.

Add a script in `evals/comment-check/` that:

- checks that each entry's commit is in the clone, and stops with the entry's ID when one isn't,
  such as in a shallow clone;
- cuts each comment's context from its file at its commit with the comment check's code above, and
  checks that the comment's text is at its lines;
- runs the comment check's call on each comment 3 times, and counts a comment as flagged when at
  least 2 of the 3 flag it;
- prints how many `breaks`/`important` comments it flagged, how many `holds` comments it flagged,
  how many comments the 3 tries disagreed on, and the cost.

It runs when the comment check's prompt or its context changes, once the owner approves the run.
Say so in a section of `evals/README.md`.

### The spec changes

Add to F-SEC-1, Terms, in its place by the alphabet:

> - **Comment check.** The check the factory makes of the code comments, docstrings included, that
>   the implementer added or changed in its work on the issue.

In F-SEC-3, add after the item on starting the run's round:

> **FR-443-1.** The comment check shall flag each code comment that states a fact about the rest
> of the system, as the factory standards define it.
>
> **FR-443-2.** The comment check shall flag each code comment that cites a spec item whose text
> doesn't say what the comment says of it.

Add to the end of T-SEC-4:

> **TD-443-1.** The comment check's calls use Sonnet. This meets FR-443-1 and FR-443-2.
>
> *Why:* in a test on 87 code comments from real runs, with a comment counted as flagged when 2 of
> 3 tries flagged it, Sonnet caught 26 of the 34 comments that break a rule in a way a reviewer
> marks important, and flagged 1 of the 47 that break none. Opus caught 32, but flagged 7 that
> break none. Haiku flagged 10 that break none. Sonnet's tries gave the same answer most often.
>
> **TR-443-1.** The comment check's call for a code comment shall have only the comment, its
> file's path, the code around it, and the text of each spec item the comment cites.
>
> *Why:* the call is cheap because it sees one comment at a time. The file's path tells a test
> from other code, which the rules treat differently.
>
> **TD-443-2.** The comment check calls the model 3 times on each code comment, and flags the
> comment when at least 2 of the calls flag it. This meets FR-443-1 and FR-443-2.
>
> *Why:* the test that chose Sonnet (TD-443-1) counted a comment as flagged this way, so its
> numbers hold for this way only.

Add to the end of T-SEC-11:

> **TR-443-2.** The comment check's test set script shall run the comment check's calls on each
> comment in its test set, with the comment's context cut from its file at the commit the test set
> gives, and print how many it flagged of the comments that break a rule in a way a reviewer marks
> important, how many it flagged of the comments that break no rule, how many comments the calls
> disagreed on, and what the calls cost.
>
> **TR-443-3.** When a comment's commit isn't in the repo, or the comment's text isn't at its
> lines in its file at that commit, the comment check's test set script shall stop before it makes
> any call, and name the comment.

Done when a function takes a diff and hands back what the comment check flagged, it and the
test set's script run in tests with a fake model call, and `bash tools/check-code.sh` passes.
Nothing in a run calls the comment check yet.

## Phase 8. The comment check in a run

Built in #444.

- **Start it.** When the implementer's result for the work the issue asks for passes the check
  step, run the comment check on it (FR-P8-1).
- **Give the implementer what it flagged, once.** Resume the implementer with each flagged
  comment, where it is, and what breaks the rule (FR-P8-4). The implementer changes those it
  agrees need it, and gives no reason for one it keeps (FR-P8-5). Its answer goes through the
  check step, and then the round starts (FR-P8-6). The comment check doesn't run again.
- **The run folder** keeps what the comment check flagged (FR-P8-7).
- **The implementer's prompt** says what the message holds, and that each flag is advice.

### The spec changes

Change Implementation phase in place:

> - **Implementation phase.** The phase of a run that does the work the issue asks for: the
>   implementer's work, the comment check, the round, and opening the PR.

In F-SEC-3, delete the item on starting the run's round, and add FR-P8-1 in its place, before
FR-443-1:

> **FR-P8-1.** When the implementer's result for the work the issue asks for, or a try that
> FR-794-1 gives it after that result, passes the check step, the factory shall have the comment
> check check each code comment the implementer added or changed in that work, other than a
> comment at the end of a line of code.
>
> *Why:* most of the important findings the doc reviewer raises in a round are code comments that
> break the factory standards. A check of one comment at a time is cheap, and finds most of them
> before the round.

In F-SEC-3, add after FR-443-2:

> **FR-P8-4.** When the comment check flags a code comment, the factory shall give the implementer
> each code comment the comment check flagged, with what breaks the rule.
>
> **FR-P8-5.** When the implementer gets the code comments the comment check flagged, the
> implementer shall change those it agrees need it, and give no reason for one it keeps.
>
> *Why:* nothing checks the implementer's answer to the comment check, so a reason would be read
> by no one. The commit after the answer shows which comments it changed.
>
> **FR-P8-6.** When the comment check flags no code comment, or the implementer's answer to what
> it flagged passes the check step, the factory shall start the run's round.

In F-SEC-3, change the item on a failed check step in place, adding "after its answer to the comment
check," after "after its result for the work the issue asks for,".

Add to F-SEC-6, after FR-P4-2:

> **FR-P8-7.** The factory shall keep in the run folder of each run each code comment the comment
> check flagged, with what breaks the rule.
>
> *Why:* the owner tunes the comment check from what it flags.

In T-SEC-4, add after TD-P2-2:

> **TD-P8-1.** The comment check is a job the workflow's code does, with model calls on each code
> comment, not a role. This meets FR-P8-1.
>
> *Why:* a role is an agent, which makes its own calls on what to read and what to run. A call
> that gets everything it needs in its message needs no session, tools, turn cap or user of its
> own.

Change TR-22 and the item on the checks the implementer runs in place. TR-22 adds "the code comments
the comment check flagged," after "the findings the workflow gives it, with the fix validator's
reason for each one FR-P3-4 gives it,". The other item adds "its answer to the comment check," after
"When the implementer finishes the work the issue asks for,".

Done when a run in tests runs the comment check before its round and gives the implementer what it
flagged, and `bash tools/check-code.sh` passes.

## Phase 9. A narrower F9

Built in #449.

In `src/software_factory/prompts/review-rubric.md`:

- **F9** becomes: "A code comment or a Why misleads a reader who believes it, or a comment only
  repeats the code." The part about a comment that states a fact about other code goes.
- **N7** stays as it is: "A code comment breaks a comment standard, but misleads no reader and
  holds no copy." A true comment that states a fact about other code and misleads no one fits it.
- **The paragraph on a fact about other code,** under F9, says it's F9 only when it misleads a
  reader who believes it, and N7 when it's true and misleads no one.
- **A test's rule comment that names the wrong spec item** stays F9, since it misleads.

Regenerate the reviewers' view files. Add one eval case with a role run of the doc reviewer. The
owner asked for it in #411, so it's core. It plants two comments:

- **A true comment that states a fact about other code.** It should be a nit.
- **A false one.** It should be important.

Done when the rubric and the view files hold the new F9, the eval case loads, and
`bash tools/check-code.sh` passes.

## Retiring this blueprint

The task for whichever of phases 4, 6 and 9 merges last retires it, as `blueprints.md` says,
once every issue in `issues` is closed.

## Outside this blueprint

- **The review command** gets no fix validator. The PR's author answers its findings in a session,
  with more leeway and trust than the implementer has.
- **The fix validator checks no nit,** and no answer to the comment check.
- **#353** has the implementer check its own comments before each result, including after its
  fixes. It's the only check on a comment the implementer writes while fixing a finding.
