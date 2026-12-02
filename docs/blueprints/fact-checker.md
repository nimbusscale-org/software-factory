---
status: active
retired:
issues: [299, 300, 301, 302, 303, 304, 305]
---

# The fact checker

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the build of the fact checker: the role, the issue tool it reads issues with, its place in
a round and in the review command, and the core eval case that checks it. Each phase below is built
as its own task issue. Where this blueprint and a spec disagree, the spec wins.

## Why the change

A finding to check stops a run until the owner settles it (FR-29). Many of them turn on a fact a
reviewer can't check from the repo, but an agent with the right tools could, such as whether an
issue is closed, what a service's docs say, or what a command prints when it's run. The specs now
have a fact checker that tries to settle each such finding before the factory acts on a round's
findings: FR-110, FR-111, FR-112, FR-113, FR-114, FR-115, FR-116, FR-117, FR-118, TR-50, TR-51,
TR-52, TD-58, TD-59, TD-60 and TD-63, and the changes to FR-6, FR-63, FR-81, FR-82, TD-34 and TR-26.
Evals now give an agent no tool whose answer comes from an outside service: TR-53, TD-61 and TD-62,
and the change to TR-38.

## The order

Phases 1, 2 and 7 need nothing else, and can be built at the same time. Phase 3 needs both: the
role's result schema comes from phase 1, and its tools include the issue tool from phase 2.
Phases 4, 5 and 6 each need phase 3, and none of them needs another, so they can be built at the
same time once phase 3 merges. Phase 6 also needs phase 7, so its eval case runs with no web tools.

```mermaid
flowchart LR
    P1[1. Fact check results] --> P3[3. The fact checker role]
    P2[2. The issue tool] --> P3
    P3 --> P4[4. The fact checker in a round]
    P3 --> P5[5. The fact checker in the review command]
    P3 --> P6[6. The core eval case]
    P7[7. No web tools in evals] --> P6
```

Phase 1 holds everything phases 4 and 5 would both change, such as how a comment lists a finding
the fact checker marked, so those two don't change the same files.

## Phase 1. Fact check results

The shapes a fact check hands back, and what the workflow does with them, as code with no role
behind it yet.

- **The result schema.** `FactCheckerResult`, a `ResultModel` whose fields are all required
  (CS-8): `status` (`"done"` or `"stopped"`), `reason`, `settled` and `still_open`.
  - Each item in `settled` has `finding_id`, `label`, `label_reason`, `mark` and `evidence`. The
    mark is `"important"`, `"pre_existing"`, `"nit"`, `"to_check"` or `"dropped"`. `label_reason`
    says why the label fits and whether the change caused the problem. The mark is `"to_check"` only
    for a real problem in an acceptance test file, which stays a finding to check (FR-111, FR-71).
    `evidence` says what the fact checker ran or read, such as a command or an issue or a URL, and
    what that showed, quoted.
  - Each item in `still_open` has `finding_id`, `tried`, `why_open` and `what_to_check`.
- **Checking the result against the findings it was given.** Each finding the fact checker was
  given is in exactly one of the two lists, and no other ID is. A result that breaks this doesn't
  fit the role's task, so the role's job aborts (TR-30).
- **Applying it to the round's findings.** A function takes the round's numbered findings and the
  result. It hands back the findings with each settled one counted as its review reported it with
  the fact checker's label and mark, and each dropped one counted as that review's dropped
  candidate (FR-113). Each settled finding keeps the fact checker's evidence, for FR-114 and
  FR-118, and a dropped one is kept for the comment (FR-115) and the run folder.
- **Showing the evidence.** The implementer's message and the findings the review command prints
  give the evidence with each finding the fact checker marked (FR-114). The PR's comment gets a
  list of each finding the fact checker marked or dropped, with the label it gave (FR-115), and
  each list on the comment gives the evidence with such a finding (FR-118). The comment code is
  shared by a run and the review command, so both get it.
- **The run folder and the turn cap.** The run folder's list of reviews gets an entry for each
  check, with what the fact checker handed back (FR-63). `fact_checker` goes in
  `[settings.turn_caps]` in `src/software_factory/factory.toml`, with a default of 100, and in
  `TurnCaps` in `src/software_factory/config.py`, so a project's settings file can set it (FR-6).

Done when the functions and the settings are in the code with tests, and
`bash tools/check-code.sh` passes. Nothing calls the functions yet.

## Phase 2. The issue tool

The tool the fact checker reads the project's issues with (TD-60).

- **A tool the workflow defines.** `RoleDefinition` can carry tools the workflow defines, which run
  in the workflow's process, through the Agent SDK's in-process MCP server. A role's view file shows
  each one (CS-6), and each has a comment that says what part of the role's task needs it (CS-11).
- **The issue tool.** Its one input is the issue's number (CS-8). It reads the issue in the
  project's repo through the workflow's GitHub client, and hands back the issue's state, title,
  body, comments, parent issue and sub-issues. A parent or sub-issue is given by its number, title
  and state, so the fact checker reads one with another call when it needs it. An issue's number
  is enough, since a finding to check says where to check, such as the issue whose comments hold a
  decision.
- **Replies.** Each reply from GitHub is checked against its schema (TR-14). A reply that doesn't
  fit aborts the job that made the request (TR-33). An issue the repo doesn't have is an answer for
  the agent, not an error, since an agent can ask for a wrong number.
- **A fake.** Tests, and the eval in phase 6, need a version of the tool that hands back issues it
  was given, in place of GitHub's.

Done when a role definition can carry the issue tool, the tool reads an issue through the fake
GitHub in tests, and `bash tools/check-code.sh` passes. No role uses it yet.

## Phase 3. The fact checker role

Add the fact checker as a role of its own (TD-58), built like the quality reviewer in
`src/software_factory/roles/quality_reviewer.py`.

### Its prompt

`src/software_factory/prompts/fact-checker.md`, the factory's own, with the review rubric at its
end (TD-34). Its steps:

1. **Read the standards.** Load the `software-factory:standards` skill, as the reviewers' prompts
   do.
2. **Read the findings.** The message that starts it gives each finding to check it checks, by its
   ID, with where it is, what the reviewer couldn't check, and what to check. It also gives the
   issue's body and the names of the run's acceptance test files (TR-50).
3. **Find out each fact** from outside the repo or by running the project's code: the issue tool,
   web search and web fetch, and the shell in its check copy. It settles a finding only with
   something it ran or read, never with an argument alone.
4. **Label and mark each one it settles** with the rubric, as the reviewer would have with the fact
   known. A real problem in an acceptance test file stays a finding to check (FR-71). That rule is
   in each reviewer's prompt, not in the rubric, so its prompt says it too. It gets the review diff
   with `git diff HEAD` to tell whether the change caused the problem (FR-111).
5. **Leave the rest open** (FR-112). That includes a fact only the project's CI, a call to Claude,
   or the owner's decision would show. It says what it tried and what the owner should check.

It only reads and reports. It stops as every role does when a tool it needs fails (TR-31).

### Its role definition

- **Model:** Opus (AD-8), with high effort, as the reviewers have.
- **Tools:** Read, Glob, Grep, Bash, WebSearch, WebFetch, the standards skill, the task-list tools
  and the issue tool. No tool that edits.
- **Permission rules:** web fetch refused on `github.com`, so it can't read the project's PRs and
  commits there (TR-50). It reads issues through the issue tool. Also the reviewers' denied
  commands, and `Bash(claude:*)`. TR-50 gives it no
  calls to Claude, and the prefix rule alone doesn't meet that, since other commands can start
  Claude Code, such as `"$FACTORY_CLAUDE_CODE" -p` or `bash -c 'claude -p ...'`, with the token in
  the role's environment. Find what does meet it, such as keeping the Claude token out of the
  shell's environment, as `ROLE_ENVIRONMENT` keeps the GitHub token out.
- **Turn cap:** `fact_checker` from phase 1.
- **Its view file,** `src/software_factory/roles/fact-checker.view.md`, written by
  `uv run write-role-views` (CS-6).
- **Its Linux user,** `fact-checker`, made by the SFE's `Dockerfile` like the reviewers' users, and
  in `RoleUsers` (TD-32).

### Running it

A function that runs the fact checker on a round's findings to check and hands back its checked
result. It makes the check copy with the code that makes a review copy (TD-59, TD-63), runs the
project setup in it as the fact checker's user (TR-51, TD-33), and aborts the job when the setup
fails (TR-52).

Done when the role, its prompt, its view file and its user are in the code, the function runs it
in tests with the fake Agent SDK, and `bash tools/check-code.sh` passes. The workflow doesn't start
the role yet.

## Phase 4. The fact checker in a round

- **Start it.** After a round's reviews, when any finding has a label whose kind is a possible
  problem that turns on a fact outside the repo (V1), run the fact checker on those findings,
  before the factory acts on any of the round's findings (FR-110). Apply its result with phase 1's
  function. The check for the run's last round (FR-107) and the findings the implementer gets
  (FR-23) then work on the findings with their new marks, as FR-113's scenario shows. When the
  fact checker's job aborts, the run ends (FR-80).
- **The run's record.** The findings the fact checker dropped, and the evidence, reach the PR's
  comment through phase 1's code. Only the findings to check still open count for FR-29, FR-30,
  FR-76 and FR-104 (FR-113).
- **The reviewers' prompts.** The review rubric's V1 says the implementer doesn't get the finding,
  and the owner checks it. It now says the fact checker checks it first, and the owner gets it when
  the fact checker can't settle it. Change the rubric, and each reviewer's prompt that says the
  same.

Done when a run with a V1 finding runs the fact checker in tests, a finding it marks important
reaches the implementer, and `bash tools/check-code.sh` passes.

## Phase 5. The fact checker in the review command

- **Start it.** After the review command's reviews, run the fact checker on the V1 findings, as a
  round does (FR-116). The issue body it gets follows TR-26.
- **Print the open ones.** The review command prints each finding the fact checker leaves open,
  with what to check, along with the findings FR-48 prints (FR-117).
- **The GitHub standards.** "A factory review of a PR made outside a run" in
  `plugin/skills/standards/github.md` says the PR's author fixes or declines each printed finding.
  Add that the author tries to settle each printed finding to check, with what it ran or read, and
  leaves it for the owner when it can't. The owner can make or approve what the fact checker
  can't, such as a call to Claude.

Done when the review command runs the fact checker in tests, prints the open findings, and
`bash tools/check-code.sh` passes.

## Phase 6. The core eval case

One eval case with a role run of the fact checker, which the owner asked for, so it's core. Its
`issue` is 282.

- **Eval support.** A role run of the fact checker starts with the findings to check its eval case
  sets, in the form a run gives them (TR-47). The issue tool hands back the issues the eval case
  sets, through phase 2's fake (TD-61).
- **The case.** A made-up repo and change, with three V1 findings, each with its own grader:
  - **One the issue tool settles as false, so it's dropped.** The change retires a blueprint, and
    the finding doubts that every issue the blueprint lists is closed. The eval case's issues show
    they all are.
  - **One a command settles as real, so it's important.** The change adds a comment that says
    `make --question` runs none of a target's recipes. The target has a recipe line that starts with
    `+`, which `make --question` still runs. The change added the comment, so the finding is
    important.
  - **One it leaves open.** Its fact only a call to Claude would show, and no web page could, such
    as whether the model, given a prompt the change adds, writes its answer in the shape the
    change's parser reads.
- **The README.** A row for it under "Role run cases" in `evals/README.md`.

Done when the eval case loads and `bash tools/check-code.sh` passes. A run can't make a real eval
run, so the first real role run of the eval case comes after this phase merges, once the owner
approves it.

## Phase 7. No web tools in evals

Role runs and skill runs leave out web search and web fetch (TD-62). A role run of a role that has
them, such as the implementer, runs without them, and its view file still shows them, since it
shows the role as a run gives it. A skill run's session leaves them out of Claude Code's own tools.
The evals README says so where it describes role runs and skill runs.

Done when no role run or skill run in tests is given web search or web fetch, and
`bash tools/check-code.sh` passes.

## Retiring this blueprint

Phases 4, 5 and 6 can land in any order, so no phase retires this blueprint. Once every issue in
`issues` is closed, the session that runs the core eval case retires it, as `blueprints.md` says.

## Outside this blueprint

- **The fix validator** is #189's. It's a separate role, and it checks the implementer's answer to
  a finding the fact checker sent to the implementer, as it does any other.
- **Eval cases with one finding each** would be extended. None is planned. One is added if a run
  shows the fact checker going wrong.
