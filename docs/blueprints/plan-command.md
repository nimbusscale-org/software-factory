---
status: retired
retired: 2026-12-06
issues: [416, 417, 418, 419, 420, 421, 422, 423, 424, 425, 500, 501, 502]
---

# The plan command

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the build of the plan command, which has the planner finish a draft blueprint in a PR,
with the plan reviewer and the doc reviewer checking it (F-SEC-10, T-SEC-14). Each phase below is
built as its own task issue. Where this blueprint and a spec disagree, the spec wins.

## Why the change

A run no longer plans an issue, so the planner and the plan reviewer are gone from the code. A
blueprint is planned once instead (FR-406-1). A session talks the design through with the owner
and opens a PR with a draft blueprint. The plan command then has the planner finish it.

Much of the code comes back from git. The commit before the planning phase was taken out of a run
is `87655d9^1`. It holds the planner and the plan reviewer roles, their prompts, the planning loop
in `src/software_factory/loop/planning.py` and the modules it uses, the PR tool, and the eval
support for the two roles. Each phase below says what to bring back and what changes. What a run
needed only for an issue's plan stays out: the plan comment and its plan state, the acceptance test
files the planner wrote and the checks on them, and the Planning status on the board.

## The order

Phase 1 needs nothing else. Phases 2 and 3 each need phase 1, and the work that gives each role
the life of its prompt cache. They don't need each other. Phase 4 needs phases 2 and 3. Phase 5
needs phase 4. Phase 6 needs phase 4, since a role run gives a role its messages in the form the
loop writes them, and can be built at the same time as phase 5.

```mermaid
flowchart LR
    P1[1. The PR tool and the roles' setup] --> P2[2. The planner role]
    P1 --> P3[3. The plan reviewer role]
    P2 --> P4[4. The planning loop]
    P3 --> P4
    P4 --> P5[5. The plan command]
    P4 --> P6[6. The core eval cases]
```

## Phase 1. The PR tool and the roles' setup

What both roles need before either can run.

- **The PR tool.** Bring back `src/software_factory/roles/pull_request_tool.py`, its fake,
  `src/software_factory/github/pull_request_details.py`, the PR handlers in the fake GitHub, and
  their tests. It meets the PR half of TD-406-2. The fact checker still doesn't get it, since
  TR-601-1 keeps it from the project's PRs.
- **Linux users.** The `planner` and `plan-reviewer` users go back in the `Dockerfile` and in
  `src/software_factory/role_users.py` (TD-32).
- **Turn caps.** `planner` and `plan_reviewer` go back in `[settings.turn_caps]` in
  `src/software_factory/factory.toml` and in `TurnCaps` in `src/software_factory/config.py`, so a
  project's settings file can set them. The issue for this phase gives their defaults.

Done when these are in the code with tests, and `bash tools/check-code.sh` passes.

## Phase 2. The planner role

The planner, as a role the workflow can start (AD-2), with its view file (CS-6). Bring back
`src/software_factory/roles/planner.py` and `src/software_factory/prompts/planner.md`, then change
them from planning an issue to finishing a blueprint.

- **Its first message.** The number and body of the issue the PR closes or is part of, and the
  path of the blueprint the PR changes. Its copy is the PR's head branch (TR-406-1).
- **Its result schema.** A `status` that says whether the result holds questions for the owner
  (FR-406-6) or the blueprint as finished. Whatever its status, the result holds each decision on
  an open point as it stands, with the text it's about and what was unclear (FR-406-4,
  FR-406-33). Its edits are in its copy, not in the result. Its answer to a review adds, for each
  finding, whether it took or declined it, and its reason (FR-406-12).
- **Its prompt.** It finishes the one blueprint and changes only that blueprint and the specs
  (FR-406-3, FR-406-4, FR-406-28, FR-406-29). It counts a choice as settled only where FR-406-5
  says. It writes no acceptance tests, and no code. The old prompt's parts on acceptance tests,
  the plan comment and an issue's quoted spec items go.
- **Its tools.** The issue tool and the PR tool (TD-406-2), web search and web fetch.
- **Its prompt cache.** The 1-hour cache, since the workflow resumes it for each answer
  (TD-406-3).

Done when the role runs in a test with its fake tools, its view file is current, and
`bash tools/check-code.sh` passes.

## Phase 3. The plan reviewer role

The plan reviewer, as a role the workflow can start, with its view file. Bring back
`src/software_factory/roles/plan_reviewer.py` and `src/software_factory/prompts/plan-reviewer.md`,
then change them from reviewing an issue's plan to reviewing a blueprint.

- **Its first message.** The number and body of the issue the PR closes or is part of, the
  blueprint's path, and the PR's changes as a diff (TR-406-2). Its copy is the PR's head branch
  with the planner's changes.
- **Its result schema.** A list of findings, each with its reasons, any approach it suggests, and a
  mark: `important` or `nit` (FR-406-10, FR-406-30). For its second review, a verdict too: `passed`,
  or `to_owner` with the reason (FR-406-14).
- **Its prompt.** Its own guide to reviewing a plan, not the review rubric (TD-406-1). The old
  prompt's "minor point" becomes a nit. Its checks on acceptance tests go.
- **Its tools.** The issue tool and the PR tool (TD-406-2), web search and web fetch.
- **Its prompt cache.** The 1-hour cache, since the workflow resumes it for its second review
  (TD-406-4).

Done when the role runs in a test with its fake tools, its view file is current, and
`bash tools/check-code.sh` passes.

## Phase 4. The planning loop

The jobs from the planner's first start to a ready blueprint, or to the reason it isn't ready.
Bring back `src/software_factory/loop/planning.py` with the modules it uses for copies, messages
and the doc reviewer's reviews, without the planner's test files.

- **The order.** The planner works in its copy (FR-406-1). When it hands back questions, the loop
  ends (FR-406-6). Otherwise the plan reviewer and the doc reviewer review the PR's changes
  (FR-406-8, FR-406-9), and FR-406-11 decides whether the planner gets their findings. FR-406-13,
  FR-406-14, FR-406-15, FR-406-16 and FR-406-17 decide the second review and when the blueprint
  is ready.
- **Sessions.** The planner keeps one session (TD-406-3). The plan reviewer resumes its session
  for its second review (TD-406-4). The doc reviewer starts a new one each time (TR-406-4).
- **The doc reviewer's review diff** is the PR's changes since its head branch branched off its
  base branch, with the planner's changes (TR-406-3).
- **What it hands back.** Ready, or the reason it ends: the planner's questions, or the plan
  reviewer's reasons. Either way, with the planner's decisions, each finding it declined with its
  reason, and each finding it didn't get, for the comment.
- **The run folder.** A line for each result the planner, the plan reviewer and the doc reviewer
  hand back (FR-406-27).

Done when the loop runs in tests with fake roles for each way it can end, and
`bash tools/check-code.sh` passes.

## Phase 5. The plan command

The command the owner, or a session, starts, built like the review command in
`src/software_factory/review/`.

- **Starting it.** `bash tools/run-sfe.sh --plan <owner/name> <PR number>`, as `--review` starts
  the review command. It has a run folder (FR-406-26).
- **The PR.** It reads the PR, and ends without planning when the PR changes no blueprint or more
  than one (FR-406-2), or when a setting the project sets isn't valid (FR-406-31). It finds the
  PR's issue as TD-406-5 says.
- **The end.** The workflow commits the planner's changes and pushes them to the PR's head branch
  (FR-406-32, AD-7). It posts the comment that FR-406-18 calls for, which FR-406-19, FR-406-20,
  FR-406-21, FR-406-22, FR-406-33 and FR-406-34 describe, or prints it when it can't (FR-406-23),
  and says how it ended (FR-406-25). A job that aborts ends it (FR-406-24).
- **The GitHub standards.** A section in `plugin/skills/standards/github.md`, next to the one on
  the review command, that says how a session starts the plan command on a draft blueprint's PR,
  and what to do with its questions or reasons: answer them in the PR's issue, then run it again.

Done when the command runs in tests against the fake GitHub for each way it can end, `github.md`
has the section, and `bash tools/check-code.sh` passes.

## Phase 6. The core eval cases

A core eval case for each role, so a change to either one's prompt can be checked. Bring back the
eval support for the two roles, `src/software_factory/evals/planning_role.py` and the parts of
`case.py`, `eval_run.py`, `role_inputs.py` and `repo.py` that load them, and the two roles' parts
of `evals/README.md`. Then rework the cases.

- **`planner-core`.** A PR with a draft blueprint that leaves points open. Like the old case, it
  checks that the planner settles what the docs settle, follows the docs over a merged PR that the
  docs have since ruled out, and leaves names in the code to the implementer. It also checks that
  it changes only the blueprint and the specs.
- **`plan-reviewer-core`.** A finished blueprint with problems planted in it, such as a change
  past the issue and a choice only the owner can make. It checks that the plan reviewer marks each
  finding as important or a nit, and leaves alone a reasonable choice the planner made with a
  reason.

Each case plants problems that are easy to spot, with a grader for each, as "When to add an eval
case" in `evals/README.md` asks of a role's case. The issue for this phase lists the behaviors each
case checks.

Done when both cases load and pass their own tests, and `bash tools/check-code.sh` passes.

## Retiring

Once every phase is built, follow "Retiring" in the blueprint standard. The items this blueprint
plans are already in the specs, so retiring it is mostly a check that the code meets them.
