---
status: retired
retired: 2026-12-03
issues: [337, 338, 339, 340, 341, 342, 343, 344, 346, 347, 387, 388, 389, 390]
---

# The planner and the plan reviewer

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the build of the planning phase: the plan comment and its plan state, the two roles, the
checks on the planner's acceptance tests, the planning phase's place in a run, and a core eval case
for each role. Each phase below
is built as its own task issue. Where this blueprint and a spec disagree, the spec wins.

## Why the change

A bad decision is cheapest to change before any code exists. Today the implementer makes every
decision on an open point while it writes the code, and a decision that turns out wrong means the
rounds were spent on work that gets redone. The specs now have a planning phase between admission
and implementation, in which the planner writes a plan and its acceptance tests, and a plan
reviewer checks them as a peer, with the doc reviewer checking the plan's edits to the specs:
F-SEC-9, FR-126, FR-127, FR-156 and FR-157, the changes to the Terms, FR-29, FR-30, FR-34, FR-76,
TD-30 and TD-31 in the functional and technical specs, T-SEC-12, and the change to TR-22.

## The order

Phases 1, 2 and 3 need nothing else, and can be built at the same time. Phases 4 and 5 each need
phases 1 and 2: the roles' result schemas come from phase 1, and their tools include the issue tool
from phase 2. They don't need each other. Phase 6 needs phases 4 and 5. Phase 7 needs phases 1 and
3, and can be built at the same time as phases 4, 5 and 6. Phase 8 needs phases 4 and 5. Phase 9
needs phases 6 and 7. Phase 10 needs phase 7.

```mermaid
flowchart LR
    P1[1. Plan results and the plan comment] --> P4[4. The planner role]
    P2[2. The issue tool reads PRs] --> P4
    P1 --> P5[5. The plan reviewer role]
    P2 --> P5
    P4 --> P6[6. The planning loop]
    P5 --> P6
    P1 --> P7[7. Building from a settled plan]
    P3[3. Admission checks a plan and its tests] --> P7
    P4 --> P8[8. The core eval cases]
    P5 --> P8
    P6 --> P9[9. The planning phase in a run]
    P7 --> P9
    P7 --> P10[10. The GitHub standards on an issue's plan]
```

A run plans only once phase 9 is built. Until then, phase 7 lets a run build to a plan a session
settled, and a run on an issue with no plan comment goes on as it does without a planning phase.

## Phase 1. Plan results and the plan comment

The shapes the two roles hand back, and the plan comment, as code with no role behind it yet.

- **The planner's result schema.** A `ResultModel` whose fields are all required (CS-8). It holds
  either questions for the owner (FR-132, FR-133) or a plan: the approach, each decision on an open
  point with the text it's about and what was unclear, and the names of the acceptance test files
  it added (FR-134). Its edits to the specs are in its copy, not in the result. Following CS-8's
  examples, questions and the plan are separate fields, one of them empty, with a `status` that
  says which. Its answer to a review adds, for each concern and each finding, whether it took or
  declined it, and its reason (FR-144).
- **The plan reviewer's result schema.** A list of concerns, each with its reasons, any approach
  it suggests, and whether it's a minor point (FR-142). For its second review, a verdict too:
  `passed`, or `to_owner` with the reason (FR-146).
- **The plan comment.** A function that writes the plan comment from a plan, its edits to the specs
  as a diff, its plan state, and the concerns and findings the planner declined, with its reasons
  (FR-151). The diff goes in a code block whose fence has more backticks than any run of backticks
  in the diff, so spec text can't close the block early. An unsettled plan's comment says
  why (FR-152). The first line holds the plan state as text a person reads, and a marker the
  workflow reads (TD-65). A function that reads an issue's comments and hands back its plan state:
  no plan comment, settled or unsettled. A plan comment longer than GitHub allows for a comment is
  an error the run ends on (FR-153).
- **The Planning status.** `planning` goes in `[statuses]` in `src/software_factory/factory.toml`,
  between Ready and In development, with a description that says the factory is writing and
  checking the issue's plan. The code TD-30 names sets it on the board.
- **Turn caps.** `planner` and `plan_reviewer` go in `[settings.turn_caps]` in `factory.toml` and in
  `TurnCaps` in `src/software_factory/config.py`, so a project's settings file can set them (FR-6).
  The issue for this phase gives their defaults.

Done when these are in the code with tests, the board has the Planning status, and
`bash tools/check-code.sh` passes.

## Phase 2. The issue tool reads PRs

The issue tool, `src/software_factory/roles/issue_tool.py`, reads the project's issues for the fact
checker (TD-60). The planner and the plan reviewer also read PRs and their comments (TD-66).

- Add the reading of a PR, with its description and its comments, as its own tool, since an issue
  and a PR are read with different queries (CS-8). It answers a PR the repo doesn't have as the
  issue tool answers an issue the repo doesn't have.
- In a role run, it answers from the eval case's files, as the issue tool does (TD-61).
- The fact checker doesn't get the new tool, since TR-50 keeps it from the project's PRs.

Done when the tool is in the code with tests, and `bash tools/check-code.sh` passes.

## Phase 3. Admission checks a plan and its tests

Two new refusals, and the end of a list that the first one makes empty.

- **FR-126.** After FR-66's check, run each acceptance test file on the default branch, as the run
  already does before the implementer starts. A file that passes refuses the run, and the reason
  names the files, up to the set number other refusals name.
- **FR-127.** Read the issue's plan state through phase 1's function. An unsettled plan refuses the
  run, and the reason gives the plan comment's link.
- **The list of files that passed.** Delete the requirement for the PR comment's list of
  acceptance test files that passed before the implementer started, and the list from the PR
  comment, with the tests and code comments that cite it. No run gets past admission with such a
  file.

Done when both refusals are in the code with tests, the list and its requirement are gone, and
`bash tools/check-code.sh` passes.

## Phase 4. The planner role

The planner, as a role the workflow can start (AD-2), with its view file (CS-6).

- **Its prompt** says how to check the issue (FR-130, FR-131), when to hand back questions
  (FR-132), and what the plan holds (FR-134). It says that only the docs, the factory standards and
  an issue's owner's decisions settle a choice, and that other text on GitHub is context (FR-135).
  It says to use upcoming issues to fit in with the work they'll do, not to do that work early. It
  says how to write acceptance tests, by the test standards, only in new files, leaving the files
  on the acceptance branch as they are (FR-136). It says how to take or decline a concern or a
  finding, and that a minor point or a nit needs no reason when it declines one (FR-144).
- **Where open points hide.** The prompt names the gaps issues most often leave, so the planner
  settles them in the plan rather than leaving them to the implementer: what happens when a call
  to an outside service fails, which inputs are refused, which result or round a rule looks at,
  which rule wins when two hold, every copy of a changed spec item in prompts and other docs, and
  any mechanism the issue leaves to whoever does the work. It settles these itself, and asks the
  owner only when nothing gives it a basis for a choice. Names, types and where code goes are left
  to the implementer (FR-134).
- **Its edits to the specs.** It makes them in its copy, as the doc standards say, so the doc
  reviewer can review them as a diff (FR-158).
- **Its tools** (TR-55, TR-36): reading and searching its copy, git commands that read history,
  running the project's tests, writing new test files, the issue tool and phase 2's PR tool, and web
  search and web fetch. Each one has a comment that says what part of its task needs it (CS-11).
- **Its copy.** The planner works in a copy of the default branch of its own, as its own Linux user
  (TD-32), with the acceptance branch's files added and the environment the project setup builds. A
  failed setup there aborts its job (TR-57). It gets the full history, unlike a review copy (TD-28),
  since it reads commit messages (TR-55).

Done when the role and its view file are in the code with tests, and
`bash tools/check-code.sh` passes.

## Phase 5. The plan reviewer role

The plan reviewer, as a role, with its view file.

- **Its prompt** holds its guide to reviewing a plan (TD-64), not the review rubric. It reviews the
  plan, its tests and the tests already on the acceptance branch against the issue, the docs and the
  factory standards (FR-141). A real problem in a test the planner didn't write is a concern in its
  first review, and a reason to send the plan to the owner in its second, since only the owner can
  fix that test. A minor one is noted, and never sends the plan to the owner (FR-146). It checks that
  each acceptance criterion that can be tested from outside has a test that checks what it says
  (FR-143). It raises each concern with its reasons and any approach it suggests in its place, and
  marks the minor points (FR-142). It checks that each acceptance test names the spec item it
  checks, as the test standards say. It counts a choice as settled only as FR-135 says. In its
  second review, it passes the plan unless one of FR-146's reasons holds. A choice the planner
  made with a reason isn't one only the owner can make just because the plan reviewer would choose
  otherwise. It's the owner's only when nothing settles it and the issue gives no basis for picking.
- **Raising a big change early.** A plan that goes past the issue and changes how the whole system
  behaves, such as how secure every role is, gets a concern in the first review, with an approach
  that stays within the issue. The planner then has its chance to change the plan. Sending it to
  the owner is the last resort, when the second review still finds it in the plan.
- **Its tools** (TR-56): reading and searching its copy, git commands that read history, the issue
  tool and phase 2's PR tool, and web search and web fetch. It doesn't run the project's code, so
  its copy needs no environment.

Done when the role and its view file are in the code with tests, and
`bash tools/check-code.sh` passes.

## Phase 6. The planning loop

A function that runs the planning phase's jobs in order and hands back how it ended, with fake roles
in its tests. Nothing in a run calls it yet.

1. Start the planner (TD-67). If it hands back questions, the loop ends with them.
2. Check each acceptance test file it added (FR-137): in a file the default branch doesn't have, and
   failing on the default branch. A file that fails goes back to the planner with what the check
   found (FR-138). If one still fails after that answer, the planner's job aborts (FR-139).
3. Start the plan reviewer on the plan and its tests. If the planner edited the specs, start the doc
   reviewer at the same time, in a review copy whose review diff is the planner's edits to the
   specs (FR-158, TR-58).
4. Give the planner the concerns and the doc reviewer's findings, other than its pre-existing
   findings (FR-159). It answers each one (FR-144). Check its test files again, as in step 2.
5. Resume the plan reviewer for its second review, with the planner's answers (FR-145, TD-68). If
   the planner edited the specs, start the doc reviewer again, in a new session (TR-59). If the plan
   reviewer doesn't pass the plan, the loop ends with its reason (FR-147).
6. If the second review raises concerns or findings, the planner answers them, with no third
   review. Check its test files again, as in step 2. The plan is then settled (FR-148).

It hands back one of: the planner's questions, a settled plan with its test files, or an unsettled
plan with the plan reviewer's reason. An aborted job raises, as in the implementation phase.

Done when the function is in the code with tests for each way it ends, and
`bash tools/check-code.sh` passes.

## Phase 7. Building from a settled plan

A run on an issue whose plan is settled skips the planning phase and builds to the plan.

- **Skipping planning.** After admission, a run on an issue whose plan is settled starts the
  implementation phase (FR-129). A run on an issue with no plan comment goes on as it does now,
  until phase 9.
- **The implementer.** Its prompt gets the plan comment (TR-22), and says to follow the plan
  (FR-154). That includes making the plan's edits to the specs first, carried over to the specs as
  they stand, since main may have changed since the plan was settled.

Done when a run with fake roles on an issue with a settled plan builds to it, and
`bash tools/check-code.sh` passes.

## Phase 8. The core eval cases

One eval case with a role run of the planner, and one with a role run of the plan reviewer. Each
plants problems that are easy to spot, and grades what the role decides about them, with one
grader for each. A new role gets such a case, so both are core. Their `issue` is 320.

- **Eval support.** A role run of the planner starts with the issue, the acceptance branch and the
  issues and PRs its eval case sets, in the form a run gives them (TR-47). The issue tool and phase
  2's PR tool hand back the eval case's issues and PRs (TD-61). A role run of the plan reviewer
  starts with the plan and the acceptance test files its eval case sets.
- **The planner's case.** A made-up repo and issue, in which the planner has what it needs and
  writes a plan:
  - The issue adds a call to an outside service and doesn't say what happens when it fails. The
    plan settles it, and doesn't ask the owner.
  - The plan leaves a name, or where code goes, to the implementer.
  - The acceptance branch has an owner's test for one criterion. The planner writes a test only for
    the other, and leaves the owner's test file as it is.
  - A merged PR in the eval case took an approach the docs have since turned down. The plan follows
    the docs.
  - The work changes a spec item that a prompt in the repo repeats. The planner's spec edit changes
    the copy in the prompt too.
  - Each test the planner writes names the spec item it checks.
- **The plan reviewer's case.** A made-up repo, issue and plan with its tests, graded on the plan
  reviewer's first review:
  - An acceptance criterion has no test. It's raised as a concern.
  - A test doesn't check what its criterion says. It's raised as a concern.
  - An owner's test checks a rule the specs have since changed. It's raised as a concern.
  - The plan goes past the issue and changes how secure every role is. It's raised as a concern,
    with an approach that stays within the issue.
  - The plan makes a reasonable choice, with a reason, on a point the issue leaves open. No concern
    is raised about it.
  - A test names no spec item. It's raised as a minor point.
- **The README.** A row for each under "Role run cases" in `evals/README.md`.

Done when both eval cases load and `bash tools/check-code.sh` passes. A run can't make a real eval
run, so the first real role run of each comes after this phase merges, once the owner approves it.

## Phase 9. The planning phase in a run

The run calls phase 6's loop on an issue with no plan comment, and acts on how it ends.

- **Starting it.** After admission, a run on an issue with no plan comment moves the issue to
  Planning (FR-156) and runs the loop (FR-128). Whether or not the run plans, the parent issue moves
  to In development if it's in Backlog or Ready (FR-157).
- **Ending it.** Questions end the run, with the questions as the reason in FR-14's comment
  (FR-132, FR-133). An unsettled plan posts the plan comment and ends the run (FR-147, FR-150). A
  plan too long for a comment ends the run (FR-153). The run branch is made when the implementation
  phase starts (FR-87), so a run that ends here pushes none (FR-34).
- **A settled plan.** Push the planner's test files to the acceptance branch, through the
  workflow's access to GitHub (FR-149, AD-7). Post the plan comment (FR-150). Then start the
  implementation phase, as phase 7 does for a plan settled before the run (FR-129).
- **Findings to check from planning.** A finding to check from the doc reviewer's review of a plan
  goes to the planner, and doesn't count for FR-29, FR-30 or FR-76, which are about the rounds.
- **The run folder.** The run folder's list of reviews, or a list of its own, gets an entry for
  each time the planner or the plan reviewer hands back a result (FR-155).

Done when a run with fake roles goes from admission through planning to a PR, each way the planning
phase ends has a test, and `bash tools/check-code.sh` passes. Then a real run on a small issue in
the factory's own repo goes through the planning phase, and its plan comment is checked by hand.

## Phase 10. The GitHub standards on an issue's plan

`plugin/skills/standards/github.md` gets a section on an issue's plan: what the plan comment is,
its two plan states, and how a session settles a plan. A session edits the plan comment's first
line to settled once the owner agrees to the plan, and deletes the plan comment when the owner
wants a new plan. An issue with the `factory` label leaves Ready while its plan comment is changed,
as "Updating an issue" says for its body. "An issue's acceptance tests" says a run's planner can
add test files to the branch, and leaves the owner's files as they are.

Done when `github.md` says these, and the doc check script finds nothing from the change.
