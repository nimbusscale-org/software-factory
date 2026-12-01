# Spec review: plan for the changes

The plan for step 3 of #206: make every change agreed in `decisions.md`, on one branch, in one PR.
`decisions.md` holds what each change is. This plan holds the order and the checks. Where a
conflict (C1 to C8) changed a topic, the conflict wins.

Written 2026-11-30, against `origin/main` at `1ccf05e`. Joe approved it the same day, to be done
by hand in a fresh session, not sent through the factory, since it's too big for one run.

## Where it stands

- 2026-11-30, first session: phases 1 and 2 are done. The worktree is
  in that session's scratchpad,
  on `issue-206-spec-review-fixes`, with phase 2's commit `37a5bee` on top of `origin/main` at
  `1ccf05e`. The branch is pushed to `origin`. If the folder is gone, make a new worktree in your
  own scratchpad from `origin/issue-206-spec-review-fixes`, and run `uv sync` in it. Next: phase 3.
- 2026-11-30, second session: phases 3 and 4 are done, as commits `3804a72` and `11da131` in
  the same worktree. New IDs used so far: FR-77 to FR-98, TR-30 to TR-37, TD-24 to TD-31,
  AD-16 to AD-18, CS-10 and CS-11, and section T-SEC-10. Phases 5 to 7 are done too, as
  `9998a21`, `d936498` and `5d0fe20`. Phase 8: PR #210 is open, the review ran once, and its
  29 findings are fixed (`52c0851`) or declined in a PR comment. Phase 9: #211 and #212 are open
  and on the board, and #206 has its status line. Next: Joe reviews #210.
- Three more conflicts came up and are agreed, as C9, C10 and C11 in `decisions.md`. Each wins
  over the topics and the plan steps it changes. In short:
  - C9: the review command isn't a run and has no phases. Run means a run on an issue. Where the
    plan says to word an item "a run" so it covers the review command, name the review command
    instead, or word it by the job. The review command gets its own items for a setting that isn't
    valid and for a job that aborts. FR-26 stays for runs. The Doc reviewer and Quality reviewer
    terms are C9's, not C4's.
  - C10: an implementer whose result says done with no change aborts its job. One more abort case
    TR in phase 4, step 4.
  - C11: CS-9 becomes a TR, not a TD, in phase 4, step 4. It replaces "CS-9's TD with C8's
    wording, citing the requirement it meets".
- Facts found in the first session: `run-sfe.sh` records FR-44's facts and keeps FR-45's changes
  for the review command as well as for runs. The implementer hands back `status: "stopped"` when
  it can't do a step (TR-29's case). `review.py:139` prints the review command's comment when
  posting it fails, and its comment gives the reason: the review took minutes.

## Start here, in a fresh session

1. Read #206 (`gh issue view 206`) for the background. All the files below are in the shared
   checkout's `scratch/spec-review/`, which git ignores, so they aren't in a worktree.
2. Read this whole plan, then all of `decisions.md`. Read "Conflicts to settle" at its end
   carefully: C1 to C8 change several topics, and each conflict wins over the topic it changes.
3. Use `checked.md` and the files in `findings/` only for background, or for phase 7.
4. Read the specs from the worktree, not the shared checkout, which is on an old branch.
5. Do every phase in order, without stopping between them, except where a phase says to ask Joe.

Facts found while writing the plan, so they needn't be found again:

- The doc check runs as `python3 plugin/skills/standards/check_docs.py docs origin/main`. It
  flags each citation of an ID that no item defines, in every file git tracks, as "cites ..., which
  isn't defined". That's how to find every place a retired ID is still cited.
- `review/review.py` ends a review on `SettingsError` and `ContractError` too, so a review run
  makes some of the same refusals as a run on an issue (`REVIEW_ENDING_ERRORS`).
- `loop/run.py` already treats a failed admission step, such as a failed clone or a GitHub error
  reading the issue, as a refusal (`RunRefusedError`). That matches C1.
- `check-code.sh` asks Joe before each edit to it, so phase 5's change to its CS-7 comment needs his
  OK in the session.
- The acceptance test items (FR-65 to FR-75) aren't built yet, apart from FR-76. Only their spec
  text and the testing-a-run blueprint change.

## Rules for every phase

- Work only in the worktree from phase 1. Never switch the shared checkout's branch.
- Before writing a doc, read `plugin/skills/standards/SKILL.md` and the files it points to for that
  doc. Before a code comment, read `code-comments.md`. Before a test, read `tests.md`. Before the
  PR or an issue, read `github.md`. Read them from the worktree, so phase 2's changes count.
- An item keeps its ID only when its meaning is unchanged (`specs.md`). Before keeping an ID on a
  changed item, grep every place that cites it, and check each still holds under the new text. The
  AD-13 check in C7 is the model.
- New IDs start at FR-77, TR-30, TD-24, AD-16 and CS-10. Retired IDs are never reused.
- Leave `evals/` alone. Its spec files are fixtures, each a copy for one case.
- Commit at the end of each phase, with a message that says what the phase changed.
- Where a decision needs a choice that `decisions.md` doesn't settle, stop and ask Joe. Don't guess
  a Why: leave it out and ask.

## Phase 1. Set up the branch

Fetch `origin`, and make a worktree in your session's scratchpad on a new branch
`issue-206-spec-review-fixes` from `origin/main`. If `origin/main` has moved past `1ccf05e`, check
`git diff 1ccf05e origin/main -- docs plugin` for spec changes that touch this plan, and ask Joe
about any that do. Run `uv sync` in the worktree, then `bash tools/check-code.sh` and the doc check
from "Start here".

Done when: the worktree is on the new branch at `origin/main`'s commit, and both checks pass, so
any later failure is this change's.

## Phase 2. Change the standards

The spec changes follow the new standards, so these come first. Make each change, then run the doc
check.

- `specs.md`: add the GEARS test for a second verb (topic 8). Add the rule for projects whose parts
  follow different rules: the code standards section says which part it covers, and a rule for
  another part's code is a decision about that part (C6).
- `project-docs.md`: widen the "one place in the code" question to a how-to doc for a setting made
  on GitHub by hand (C5). Add that a qualified phrase, such as "a GitHub Actions run", counts as a
  different word (topic 13, part 3). Add that a doc for readers who can't see the specs may restate
  spec items, and names them in a comment at its top (topic 15, part 1).
- `blueprints.md`: describe the `issues` front matter field (topic 15, part 2). Run the doc check
  on a blueprint with the field, and fix `check_docs.py` if it rejects it.
- `github.md`: whoever opens an issue that follows a blueprint adds its number to the blueprint's
  `issues` field (topic 15, part 2). The parent move in a person's session is already there, at
  "Moving an issue's status in a person's session".

Done when: the doc check reports no RULE line in the standards, and each change above is in the
diff.

## Phase 3. Rewrite the functional spec

Make every functional spec change from topics 1 to 4, 6 to 9, 12 to 14, C1 to C4 and C8, in this
order, since later items use the earlier terms.

1. **Terms.** Add Run (its phases, in order), Phase, Job, Abort, Implementation phase (replaces
   Implementation loop), Admission phase, Factory standards, Docs, Blueprint, Issue label, Finding
   label. Move Session and Run branch in from the technical spec. Delete Factory version. Rewrite
   Doc reviewer and Quality reviewer (C4), Round (topic 13), Run folder (no review command clause).
   Rewrite the four mark terms to name each mark and point to the marking FR (topic 4).
2. **F-SEC-2, starting a run.** FR-1 in topic 13's wording. The refusal items say "refuse the run"
   and drop "and say why" (topic 3, C1). Add the item that says how a refusal is told. Delete FR-5,
   and move FR-26 here, with "at least 1" in its example (topic 7, C8). Check in `review/review.py`
   which refusals a review run makes, and word each refusal "a run" or "a run on an issue" to match.
3. **F-SEC-3, how a run goes.** The abort FR, and the turn cap case in place of FR-7 (C2, C3). FR-2 fires when the
   implementation phase starts (C1). The marking FR with topic 4's table, and the two rules moved
   from the rubric: dropping a candidate an earlier round raised, and listing dropped candidates
   with their reasons (first check whether an item already holds the second). FR-32 in C8's
   wording. "The implementation loop shall" becomes "the factory shall" where every run does it.
4. **F-SEC-4, the board and the issue.** FR-11 and the parent FR fire when the implementation phase
   starts (C1, topic 13). FR-13, FR-14 and FR-34 fire "when a run ends after the admission phase
   without opening a PR" (C3). FR-34 says "the run branch". Move FR-43 next to FR-14. Add the FR
   that the issue's comment names the run branch (topic 6). Add TR-16's FR (new run branch, fires
   when the implementation phase starts) and TR-19's FR (delete run branches on GitHub when the
   issue closes) (topic 9, part 3). FR-28 and FR-76 say "the run's PR".
5. **F-SEC-5, the PR.** Add the FR for one comment on the PR. FR-25, FR-30, FR-72, FR-73 and FR-75
   say "the PR's comment shall list" (topic 8). Add the FR that both PR comments name every
   reviewer (topic 6). Move FR-42 here (topic 14). FR-19 in topic 12's wording. FR-9 loses its
   third Why sentence (topic 11).
6. **F-SEC-6, the run folder.** Add the FR that only the owner can read a run folder, and check
   FR-39's gap still reads right (topic 6). Add the factory version FR (topic 13). FR-44's Why in
   topic 10's wording, and "what the run was started with". FR-45's Why cites the new TD.
7. **F-SEC-7, the review command.** Add the FR that its comment names the commit, the factory
   version and the run folder (topic 6). FR-64 stays as how an ended review is told.
8. **F-SEC-8, joining a repo.** FR-51's condition (topic 12). Delete FR-55, add its replacement
   limit FR with FR-55's Why (topic 12). FR-54 names the project contract (topic 7). FR-52 says
   "issue labels". FR-58's new Why (topic 10). FR-60 points to FR-51's gap (topic 13). Add the time
   limit FR (topic 6, C3's "fail"), the init script "says why" FR, and FR-51 and FR-60's "GitHub
   Actions workflows".

Then grep the functional spec for "implementation loop", "refuse to start", "Factory version",
"the command", a bare "label", and "fail" used of a job. Each hit is either intended or fixed.

Done when: each decision for the functional spec has a matching change in the diff, the greps
return only intended hits, and the doc check reports no RULE line in the functional spec, apart
from citations of technical spec items phase 4 hasn't written yet.

## Phase 4. Rewrite the technical spec

Make every technical spec change from topics 1, 2, 5 to 7, 9 to 14, C2, C5 to C8, in this order.

1. **Opening and terms.** The opening says a decision carried out in one place lives there, in the
   code or in a how-to doc (C5). Delete Session and Run branch (moved). Rewrite Role, SFE and
   Workflow (topics 1, 13).
2. **T-SEC-2, architecture decisions.** AD-1's Why, AD-7's text and gap (topics 11, 12). AD-2 and
   AD-3 for runs, phases and jobs: passing a job's output on isn't a job (topics 1, 7, C1). AD-4
   keeps "Python" and loses its history (topics 7, 10). Delete AD-11, and rewrite AD-13 per C7.
   AD-8's Why (topic 9). AD-12, AD-13, AD-14 say "factory standards" (topic 5). Add the plugin
   scripts AD (C6), the organization AD and the one-board AD (topic 13, part 4).
3. **T-SEC-3, code standards.** The opening says they're for the workflow's code (C6). Delete CS-7.
   Add the strict type checking CS (topic 7) and the tool comment CS (topic 10). Cut CS-8's result
   schema sentence (topic 7). CS-9 leaves for T-SEC-4 as a TD. Name the GitHub Actions run, test
   run and "a person reading the PR" (topic 13, part 3).
4. **T-SEC-4, rounds and roles.** Delete TR-2, TR-15, TR-18, TR-24, TR-27 and TR-29, and write one
   TR per abort case, each with a new ID (C2): a role's result, a GitHub
   reply's schema (with the posting exception, `review.py:139`), a git command, setup in the quality
   reviewer's copy, a refused tool call or a command that won't run. Put TR-29's Why with the abort
   FR or its case. TR-6's Why (topic 7). TR-10 and TR-20 without "mark" (topic 13), TR-10's Why
   (topic 11). TR-12 (topic 12). TR-21 and TR-22 say "factory standards", and TR-22 adds FR-70's
   output (topic 5). Add the every-role standards TD (topic 5) and CS-9's TD with C8's wording,
   citing the requirement it meets (ask Joe if none fits). Delete TR-28 (topic 10). Split TD-2
   (topic 7). TD-22's text (topic 7). Make AD-15 a TD (topic 7). TD-12's line (topic 12).
5. **New section, "The working copy and run branch".** Move TR-8, TD-7, TD-8 and TD-9 there
   (topic 14). Rewrite TD-9 for the commit made with no result (topic 6).
6. **T-SEC-5 to T-SEC-9.** TD-4 adds FR-74 (topic 15). Split TD-14, and add the repo labels
   (topics 6, 7), without "owner" (topic 13). TD-20's Why per C8. Take out TD-1, TD-11, TD-13,
   TD-15, TD-16, TD-21 (topic 9, C5) and TD-17 to TD-19 (C5); phase 5 puts each in its new home.
   Add the factory version TDs (topic 13). Add the init script TR for a repo with no commits
   (topic 6). TR-26 drops the review command clause where topic 1's terms cover it.
7. Search both specs for Dust Law, road-trip-agent and any other project's name, and cut each.

Done when: each decision for the technical spec has a matching change in the diff, no other project
is named, and the doc check reports no RULE line in either spec.

## Phase 5. Move decisions into code and docs, and fix the code

Read `code-comments.md` and `tests.md` first. Then:

- Write the comments that take the moved TDs, keeping their Whys: TD-1 and TD-11 on `role_options`
  in `roles/definition.py`; TD-13 in the `Dockerfile`, with topic 10's reason, replacing the
  "(TD-13)" pointer; TD-15 and TD-16 on `WORKFLOW` in `repo_init/files.py`, with topic 10's cut and
  a pointer to the App section; TD-21 in `repo_init/command.py`, split in two, its second part
  with no Why, its first with topic 11's Why.
- Add the App section to `board/manual-settings.md` with TD-17 to TD-19 and their Whys, widen its
  title, and fix its Auto-add line (C5, topic 15).
- Add a comment to each role's tools and permission rules that says what part of its task needs it
  (topic 10's CS).
- Retarget every code comment and test that cites a retired or moved ID: TR-28's comment and four
  tests, the run folder `0o700` test and comment (topic 6), TD-10 and `mypy.ini`'s AD-4 citation
  (topic 7), the AD-13 comment at `definition.py:94` (C7), and `check-code.sh`'s CS-7 comment (C6).
  Find the rest with the doc check's "cites ..., which isn't defined" lines.
- Run `bash tools/check-code.sh`, and the doc check on the whole repo.

Done when: `check-code.sh` passes, and the doc check reports no undefined citation anywhere outside
`evals/`.

## Phase 6. Change the other docs

- `review-rubric.md`: keep the labels and how to apply them, cite the new FRs for the rest, and
  drop what moved to the functional spec (topic 4). Use "finding label".
- `project-contract.md`: the HTML comment at its top lists the items it restates, updated for this
  review (topic 15). Add the time limit FR.
- README: `run-sfe.sh --review` runs every reviewer (topic 15).
- Blueprints: fill in `issues` for each active blueprint (topic 15). Cut `running-on-a-project.md`'s
  "Until phase 2 is built" line and `testing-a-run.md`'s "from 3 to 2" (topic 15). Fix
  `testing-a-run.md`'s refused run and step order (topic 3, C1). Retarget `doc-reviewer.md`'s TR-28.
- Notes: delete each entry that moved into the spec (topic 13, part 4), including line 1422's in
  full, since `github.md` already holds the person's session part.
- Check every use of "run" in the blueprints and code comments for which kind of run it means
  (topic 1).

Done when: the doc check on the whole repo reports no RULE line, and `check-code.sh` passes.

## Phase 7. Write what the run taught about the curator

Add an entry to `factory-spec-notes.md`, near its doc curator text under "Docs the factory writes".
Take the six lessons in `checked.md`, and add what steps 2 and 3 taught: decisions agreed one topic
at a time clashed in 8 places, so the curator needs a whole-list check before it changes anything;
a kept ID needs every citation checked, as C7 showed; and the agents' notes in `findings/`.

Done when: the entry is in the diff, and the doc check passes.

## Phase 8. Open the PR, and review it

Read `github.md`. Push the branch, and open a PR whose description follows it. It cites #206
without `Closes` (Joe's answers, at the end). Then run the review command on the PR, once: `bash tools/run-sfe.sh --review nimbusscale-org/software-factory <PR number>`. Fix every real
finding, push, and reply on the PR for each one declined.

Done when: the PR is open, CI passes, and every finding is fixed or declined with a reason.

## Phase 9. Open the follow-up issues, and update #206

Read `github.md`. Open two task issues, each citing the new FR's ID: deleting run branches on GitHub
when an issue closes (topic 9, part 3), and moving a parent to In development when the
implementation phase starts (topic 13, part 4). Add a status line to #206 that names the PR and the
two issues.

Done when: both issues exist and are on the board, and #206 shows the new status.

## Joe's answers, 2026-11-30

1. The PR doesn't close #206. #206 stays open as the home of the code comment run, and closes after
   that run. So the PR's description cites #206 without `Closes`.
2. Phase 8 runs the review command once on the PR. Joe approved that one run. A second run needs
   his approval again.
