---
status: retired
retired: 2026-11-29
---

# The doc reviewer

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the build of the doc reviewer, and the changes that let a round run more than one
reviewer. It also plans TR-31 for the implementer and the quality reviewer, since phase 3 builds it
for the doc reviewer. Each phase below is built as its own task issue. Where this blueprint and a
spec disagree, the spec wins.

## Why the change

Today the implementer checks its own doc changes with `reviewing.md`, and no separate agent checks
them. The quality reviewer checks only whether the code works. The specs now name two reviewers,
the quality reviewer and the doc reviewer, and give the rules they share: FR-600-1, FR-62, FR-63,
FR-596-1, TD-27, CS-8, TR-36, TR-21, TD-601-1, TD-22 and TD-23.

The decisions whose home is the code or the standards are in
`docs/blueprints/factory-spec-notes.md`, under three headings: "Reviewers in a round", "The review
rubric" and "The doc reviewer". Each phase below names the entries it builds. When a phase writes
an entry into its home, it deletes the entry from the notes in the same change.

## The order

Phases 1, 2 and 4 can be built in any order. Phase 3 needs phase 1, since the doc reviewer's prompt
names labels the rubric defines. It also needs phase 2, since TR-36 lets the doc reviewer run the
doc check script but not the pipeline the history check for comments uses today. Phase 5 needs
phases 3 and 4. Phase 6 needs none of the others.

```mermaid
flowchart LR
    P1[1. The shared rubric] --> P3[3. The doc reviewer role]
    P2[2. The history check for comments] --> P3
    P3 --> P5[5. Both reviewers in a round]
    P4[4. One shape for findings] --> P5
    P6[6. Every role stops when the factory fails it]
```

## Phase 1. The shared rubric

Turn `plugin/skills/standards/review-rubric.md` into the rubric every reviewer labels its findings
with (TD-27). Write into it every entry under "The review rubric" in the notes, and the entry "The
doc reviewer checks code comments. The quality reviewer doesn't look at the doc standards" under
"Reviewers in a round".

- **The opening** says the rubric is for every reviewer, and each reviewer's prompt names the
  labels it looks for. It says `reviewing.md` holds the steps for checking a doc change, and the
  rubric says how each finding from those steps is labeled and marked. It drops the line that no
  label covers the docs or code comments, and says the quality reviewer doesn't look at the doc
  standards.
- **The table** gains V2 after V1, F6 to F10 after F5, and N6 and N7 after N5.
- **D1** becomes "the claim is false", for a doc as well as the code, with the proof for a doc that
  the notes' entry on D1 gives.
- **A section for the doc labels** gives the rule for each one, and the bar between a fix label and
  a note label for a doc. It says doc labels have no NF labels, since normal use is about the app.
- **"From a label to a mark"** gives V2 the mark of a finding to check, as V1 has. A doc note then
  reaches the implementer the way a code nit does (FR-23), with no other change.
- **The line about dropping a candidate an earlier round raised** says each reviewer's prompt does
  this, not only the quality reviewer's.

Then:

- **The quality reviewer's prompt,** `src/software_factory/prompts/quality-reviewer.md`, names its
  labels in step 1: V1, D1, F1, F2, F3, F4, F5, NF1, NF2, NF3, NF4, N1, N3, N4 and N5. It says to
  use only those. Rewrite `quality-reviewer.view.md` with `uv run write-role-views`.
- **The standards' `SKILL.md`** says `review-rubric.md` is the rubric every reviewer labels its
  findings with, and each reviewer's prompt points to it.

Done when the rubric holds each label in the notes' entries, the quality reviewer's prompt names
its labels, the notes no longer hold the entries this phase wrote, and `bash tools/check-code.sh`
passes.

## Phase 2. The history check for comments

Move the history check for code comments into the doc check script,
`plugin/skills/standards/check_docs.py`, as the notes' entry under "The doc reviewer" says.

- **What it checks:** each comment line the change added, in each file that isn't Markdown, as the
  `git diff` and `awk` pipeline in "Checking comments" in `code-comments.md` does today. A comment
  line is one that starts with `//`, `#`, `*` or `/*`, after any spaces. It looks for the same
  words and patterns the pipeline's `grep` does.
- **What it prints:** a `SIGNAL` line for each one, with the file and the line number in the file
  as it stands, such as `SIGNAL src/app.py:12 may be history in a comment: no longer`. The pipeline
  prints no line number, and the doc reviewer needs one for its findings.
- **What it leaves out:** each path the ignore list in the project's settings file matches, as the
  script's other checks do.

Then:

- **`code-comments.md`:** "Checking comments" drops the pipeline. Its first checklist line becomes
  "Run the doc check script", and the text says the script lists history in the comment lines the
  change added. The text after the pipeline, that each line is only a signal, stays.
- **`reviewing.md`:** "Run the script" adds the check to its list of what the script checks.
- **The script's docstring** says the history check covers comment lines in source files, as well
  as the specs.

AD-16 holds: the script still runs on Python 3.10 with only the standard library.

Done when the script, run on a branch that adds a comment holding `no longer` to a Python file,
prints a `SIGNAL` line for it with its line number, and prints nothing for that line on a branch
that adds it to a line of code that isn't a comment.

## Phase 3. The doc reviewer role

Add the doc reviewer as a role, built like the quality reviewer in
`src/software_factory/roles/quality_reviewer.py`. Write into it seven entries under "The doc
reviewer" in the notes: what it checks in a blueprint, V1 for an item it can't check from the repo,
its tools and shell, its result, when it stops, its effort and its turn cap. Phase 2 builds the
entry on the history check, and phases 4 and 5 build the rest.

### Its prompt

`src/software_factory/prompts/doc-reviewer.md`, the factory's own, started from `reviewing.md`. It
names the review target the same way the quality reviewer's prompt does, since its review copy is
built the same way (TD-28, TD-29). It has these steps:

1. **Read the standards.** Load the `software-factory:standards` skill. Read `reviewing.md`,
   `code-comments.md` and `review-rubric.md` in full, and each file their checks point to, such as
   `specs.md` and `changing-items.md`. These are the factory's standards, and they win over any the
   project has, as the quality reviewer's prompt says.
2. **Get the diff,** with `git diff HEAD`, and run the doc check script with
   `python3 /factory/plugin/skills/standards/check_docs.py docs HEAD`. It answers `"stopped"` when
   it can't get the diff or the script fails to run, which meets TR-31.
3. **Do the checks** in `reviewing.md`, and in "Checking comments" in `code-comments.md`, on the
   review diff. It leaves out every check of whether the code does what the docs say, such as
   grepping the docs for the names of the code the change touched. That's the purpose reviewer's
   check. What each kind of doc gets:
   - **A spec, and code comments:** every check.
   - **An active blueprint:** only F10 and F8, as the notes' entry on blueprints says.
   - **A blueprint whose `status` the change sets to `retired`:** a check that each fact new code
     could break is in the technical spec.
4. **Find the source.** For "Nothing was dropped" and "Nothing was added that the source didn't
   settle", the task is the issue's body in the message, and the source is that body and the docs
   already there. When the change has no task issue, it does what `reviewing.md` says for a review
   with no task. When an item's source is outside the repo, it raises V1 for the item, as the
   notes' entry on V1 says.
5. **Drop what an earlier round raised,** as step 4 of the quality reviewer's prompt says for its
   own earlier findings.
6. **Label and mark each finding** with the rubric. Its labels are V1, V2, D1, F6, F7, F8, F9, F10,
   N6 and N7. It uses only those.
7. **Hand back its result,** with the lists and fields the notes' entry on its result gives.

### Its result schema

`DocReviewerResult`, a Pydantic model whose fields are all required (CS-8). It holds `status`,
`reason`, `findings`, `to_check`, `questions` and `dropped`, as the notes' entry gives them. Each
item in `to_check` and `questions` gets the mark of a finding to check. Each item in `dropped` has
the fields of the quality reviewer's `DroppedCandidate`, and the model can be shared. Each SIGNAL
line from the doc check script that the doc reviewer decides isn't a problem is a dropped
candidate.

### Its role definition

- **Model:** Opus (AD-8), with the effort the notes' entry on its effort gives.
- **Tools:** Read, Grep, Glob and Bash. No tool that edits.
- **Permission rules:** the shell runs only `Bash(git diff:*)` and
  `Bash(python3 /factory/plugin/skills/standards/check_docs.py:*)` (TR-36). Today a role's allowed
  tools are its tools, so `RoleDefinition` needs a field for its allowed rules apart from its
  tools. The quality reviewer's allowed rules stay as they are.
- **Turn cap:** `doc_reviewer` in `[settings.turn_caps]` in `src/software_factory/factory.toml`,
  with a default of 100, and a field in `TurnCaps` in `src/software_factory/config.py`. A project's
  settings file can set it (FR-528-2).
- **Its view file,** `src/software_factory/roles/doc-reviewer.view.md`, written by
  `uv run write-role-views` from an entry in `role_views()` (CS-6). The view shows its allowed rules
  apart from its tools.

Done when the role, its prompt, its view file and its turn cap setting are in the code, the test
that each view file matches the code passes, a project's settings file can set the doc reviewer's
turn cap, and `bash tools/check-code.sh` passes. The workflow doesn't start the role yet.

## Phase 4. One shape for findings

The workflow turns each reviewer's findings into one shape of its own, as the notes' entry under
"The doc reviewer" says. Today `NumberedFinding` in `src/software_factory/github/pull_request.py`
holds the quality reviewer's `Finding`. It holds the shared shape in its place.

- **The shape** holds the reviewer the finding came from, its file, line, label and mark, and the
  text that the implementer, the reviewer's later rounds and the PR's comment need. For a finding
  from the doc reviewer, that text includes the suggested rewrite and why it fixes the problem,
  since `reviewing.md` sends both back to whoever made the change. For a finding to check, it
  includes what the owner checks.
- **Each reviewer's result** turns into the shape in one function of its own. The quality
  reviewer's comes first in this phase, and the doc reviewer's in phase 5.
- **What the implementer gets:** `findings_message` in `src/software_factory/loop/messages.py`
  names no reviewer, as the notes' last entry under "The doc reviewer" says. Its opening line says
  the reviewers reviewed the change, not the quality reviewer.
- **The PR's comment:** each line of both lists in `findings_comment` names the reviewer the
  finding came from (FR-62). This covers a run's comment and the review command's.
- **The run folder:** a file of its own, next to the agent list, gets one line for each review.
  The line holds the round, the reviewer, what the reviewer handed back, and the ID the workflow
  gave each finding in it (FR-63). The review command writes the same file, with round 1.

Done when a run with the quality reviewer alone gives the implementer the same text it does today,
apart from the opening line, the PR's comment names the quality reviewer on each finding, the run
folder's file holds each review with its IDs, and `bash tools/check-code.sh` passes.

## Phase 5. Both reviewers in a round

Have the workflow run every reviewer in each round (FR-600-1) and in the review command (FR-600-2).
Write into the code the notes' two entries under "The doc reviewer" on the numbering and on
running the reviewers at the same time.

In each round, in `src/software_factory/loop/rounds.py`:

1. **Build the review diff** as today (TR-3).
2. **Start the reviewers at the same time** (TD-22), each in a review copy of its own (TD-23). The
   workflow runs `make setup` in the quality reviewer's review copy before it starts it (TR-526-1).
   The doc reviewer's review copy has no project setup.
3. **Give each reviewer only its own earlier findings** (TR-21), each marked when it was declined
   or not given to the implementer. `Kept` keeps each finding's reviewer, so `reviewer_message` can
   pick them.
4. **Stop the others when one ends the run.** When a reviewer's result ends the run (TR-30, FR-81),
   or FR-645-1 ends it, the workflow stops the other reviewers in the round. A comment where the
   workflow starts them says why, from the notes' entry. The agent list holds an entry for each
   reviewer it stopped, which says the workflow stopped it (FR-46).
5. **Number the findings** across the round, the quality reviewer's first, then the doc reviewer's
   (TD-601-1). Within the doc reviewer's, its `findings` come first, then its `to_check`, then its
   `questions`. A comment on
   `numbered()` gives the order and its reason, from the notes' entry.
6. **Decide whether the round is the last,** with every reviewer's findings taken together.

The round runs a list of reviewers, so another reviewer, such as the purpose reviewer, joins the
list without a change to the steps.

In the review command, in `src/software_factory/review/review.py`:

- **Run every reviewer** on the PR's review diff, at the same time, each in its own review copy, as
  a round does. When FR-645-1 ends the review command, it stops the doc reviewer first.
- **Number, print and post** across both reviewers' findings (FR-48, FR-49). The comment's opening
  line and the message for no important finding name the reviewers, not the quality reviewer.

Then delete from the notes each entry under "The doc reviewer" that's still there.

Done when a run on an issue whose work changes a spec opens a PR whose comment shows the doc
reviewer's findings, or that it found none. The run folder's file holds both reviewers' reviews for
each round, and `bash tools/check-code.sh` passes.

## Phase 6. Every role stops when the factory fails it

Have the implementer and the quality reviewer carry out TR-31, as phase 3 has the doc reviewer do.

- **The implementer's result** gains `status` and `reason`, as the quality reviewer's result has
  them. `status` is `"done"` or `"stopped"`. When it's `"stopped"`, `reason` says which step it
  couldn't do and what failed, such as the refused tool call or what the command printed. The
  implementer's `ends_run` ends the run on a `"stopped"` result, in the first answer and in every
  round's answer. The run then ends as TR-30's does: the run's work goes on a branch (FR-34), and
  the issue moves to Needs attention with the reason (FR-13, FR-14).
- **The implementer's prompt,** `src/software_factory/prompts/implementer.md`, says to stop in
  each case TR-31 names, such as `make check` not running at all. It says a check that runs and
  fails because of the work, such as a failing test, isn't a reason to stop, since fixing it is
  part of the work.
- **The quality reviewer's prompt** widens its `"stopped"` from a diff it can't get to every case
  TR-31 names, such as a command it runs to settle a candidate that fails to run. A test that runs
  and fails because of the change stays a candidate.
- **Each view file** is written again with `uv run write-role-views` (CS-6).
- **The review command** already ends without a review on a reviewer's `"stopped"` result, since
  it ends on every `RoleFailedError`. A test shows it for TR-31 and FR-64.

Done when a run whose implementer hands back `"stopped"` ends with the issue in Needs attention and
its comment giving the reason, the same for the quality reviewer, the review command ends and says
why when a reviewer hands back `"stopped"`, and `bash tools/check-code.sh` passes.

## Retiring this blueprint

The phase that lands last retires this blueprint, as `blueprints.md` says.

## Outside this blueprint

- **The quality reviewer's skip of a round that changes only docs.** The notes have it run only
  when the round changes code, but FR-600-1 has the quality reviewer and the doc reviewer each review in every round, and the spec
  wins. Whether a prompt or a skill file counts as code for the skip is also open. Both wait on the
  purpose reviewer (#141), which settles which reviewer runs when.
- **Checking the doc reviewer before trusting it** waits on #175, which settles how the factory
  evaluates its agents.
- **Tuning the doc reviewer's turn cap** is #174's, with every role's.
- **What checks the dropped candidates in real runs** is #177's.
