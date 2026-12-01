# Verified: topics 1 to 7

Agent `v1-topics-1-7`. Every claim was checked against `snapshot/` (main `008f3b7`). I skipped the
code claims that `checked.md` already lists as checked.

## 1. The review command is left out of many rules written for a run

- `a2#1`: **holds**. `tools/run-sfe.sh` makes the run folder, `run.json`, the factory changes and the
  transcripts mount for `--review` too. `review/command.py` hands the runner the agent list.
  `test_review_runs_the_review_command` checks the review's folder name under `# FR-39`.
- `a3#9`: **holds**. AD-12 says only "Each run happens in its own SFE". `run-sfe.sh` starts the
  review command with the same `docker run --rm`.
- `a4#3`: **holds**. TR-2 and TR-18 say only "end the run". `REVIEW_ENDING_ERRORS` holds
  `RoleFailedError` and `GitError`.
- `a5#2`: **partly holds**. Most of the review command's GitHub replies do end it, through
  `REVIEW_ENDING_ERRORS` at `review.py:121`. The reply to posting the comment doesn't:
  `except GitHubError as error: return replace(review, comment_error=str(error))` (`review.py:139`).
  The review is then printed with the comment. So the suggested TR-15 ("end ... the review
  command's review, that asked for the reply") would contradict the code for that one reply.
- `a7#1`: **holds**. Each quoted item names only a run. The code ends the review command on each
  error class it lists. The review command also uses the project's turn caps (`settings.turn_caps`
  in `review_clone`). It has the same caveat on TR-15 as `a5#2`.

Verdict note: agree it's real. When TR-15 is rewritten in TR-29's shape, it has to leave out the
reply to the review command's own comment, which keeps the review.

## 2. TR-24 and TR-27 are one rule

- `a4#8`: **holds**. Both items say what the finding quotes. Only `quality_review` runs
  `make setup`, and `doc_review` says "No project setup in its review copy". The citations it names
  are at `loop/reviewers.py:63` and `review/test_review.py:285`.
- `a5#5`: **holds**. Same facts. Its citation list is right, apart from the comment being at
  `run.py:45-46`. It also finds `doc-reviewer.md:232`. Its example change ("letting the doc
  reviewer's review go on") is odd, since the doc reviewer runs no setup, but the claim stands.
- `a7#2`: **holds**. `reviewers.py:63` says "Meets TR-23, and TR-24 and TR-27 through the error it
  raises".

## 3. Nothing says when a run "starts", or what a refused run does

- `a1#1`: **holds**. `RunRefusedError` says "the issue and its board are as they were".
  `testing-a-run.md` says "Run refused, issue to Needs attention" (line 125) and "The issue goes to
  Needs attention, as for any run that ends without a PR" (line 194). `running-on-a-project.md`
  says "What the board shows for a refused run is outside this blueprint".

## 4. The terms for the marks don't match the rubric

- `a6#2`: **holds**. The rubric says the change caused a problem when it "makes an older problem
  worse or exposes it again", and a note it caused is a nit. So "Nit" as defined leaves that case
  out. The rubric drops a note about an older problem, but the "Pre-existing finding" term covers
  it.
- `a7#4`: **holds**. Same facts. The rubric points back to FR-27 ("the mark FR-27 asks for"), and
  FR-27 only lists the marks. So no FR holds the marking rule.

## 5. What the roles may read is out of step with what they get

- `a4#1`: **holds**. TR-22's list has no item for the acceptance test output that FR-70 gives the
  implementer. No blueprint plans a TR-22 change. The testing-a-run blueprint's spec changes don't
  name TR-22.
- `a4#2`: **holds**. The "Doc standards" term says "rules a project's docs are written and checked
  by". The prompts send the reviewers to `review-rubric.md`, and the implementer and quality
  reviewer to `tests.md`.
- `a6#1`: **holds**. The view file allows `Skill(software-factory:standards)`. The other names are
  where it says: "the factory's standards" (Factory plugin, AD-14), "standards" (AD-12's and AD-13's
  Whys), and "the GitHub standards" (FR-55's Why).

## 6. Behavior the owner sees, written only in the code or outside the specs

- `a1#4`: **holds**. The 10 minutes is in `project-contract.md`, in `running-on-a-project.md`
  phase 2 and in `TIME_LIMIT_SECONDS`. FR-36 and FR-37 say only "fails".
- `a7#14`: **holds**. Same facts as `a1#4`.
- `a2#2`: **partly holds**. The code and test claims are true. `test_only_the_owner_can_open_the_run_folder`
  checks `0o700` under `# FR-39`, and FR-39's text says only where the folder goes. But the rule it
  cites is about "a plain paragraph", and an accepted gap is a labeled line. The gap's sentence
  also reads as the reason the folder isn't put on GitHub: "the factory doesn't put it anywhere
  others could read it." It doesn't clearly say "only the owner can read the folder".
- `a1#8`: **holds**. Checked by hand in `checked.md`. FR-14 and FR-34 don't say the comment names
  the branch.
- `a2#7`: **holds**. The comment names the commit (`reviewed this PR at \`{head}\``), the factory
  version and the run folder (`transcripts_line`). FR-49 names only what FR-25 and FR-30 list.
- `a2#8`: **holds**. `review_comment`'s docstring gives the reason as quoted. The retired
  `doc-reviewer.md` makes "or that it found none" part of its done condition. No FR holds it.
- `a7#15`: **holds**. The README says "It refuses a repo with no commits, since its PR needs a
  branch to go into". `base_branch` in `repo_init/github.py` raises `InitError` for it.
- `a3#11`: **holds**. `check_docs.py` says "Python 3.10 or newer. It uses nothing outside Python's
  standard library". `doc-reviewer.md:102` says "CS-7 holds: the script still runs on Python 3.10
  with only the standard library", and CS-7 says no such thing.
- `a5#1`: **holds**. Checked by hand in `checked.md`. TD-9's text covers no commit without a
  result.
- `a5#3`: **holds**. Checked by hand in `checked.md`. TD-14 names labels only as an input.

Verdict notes:

- `a5#1`, `a5#3` and `a3#11` aren't behavior the owner sees. `a5#1` and `a5#3` need a rewrite of
  TD-9 and TD-14 (F7), not a new item. `a3#11` is a missing code standard. They fit this topic's
  "only in the code" half, not its heading or its "Each needs a new item".
- `a2#2` isn't F10, since the fact is in the spec, in FR-39's gap. The real problem is a test and
  a comment citing FR-39 for a rule FR-39's text doesn't hold (F7). Whether a rule in an accepted
  gap counts is the standards gap `checked.md` lists in its lessons.

## 7. Items that state two facts, or two items that state one

- `a3#2`: **holds**. AD-4 has the same shape as the standard's "TypeScript, with React for the UI".
  TD-10 cites "strict type checking (AD-4)", and `mypy.ini` says `# Meets AD-4.`
- `a3#4`: **holds**. AD-11's line names the rubric, and its Why argues for labels with rules, which
  is AD-15's subject. Its Why's last sentence is a second choice (one review process for every
  project).
- `a7#5`: **holds**. Same overlap, plus the second choice in AD-11's line (own prompt, not the stock
  review).
- `a3#1`: **holds**. AD-2 says "the workflow's code picks the next step", and AD-3 opens "The
  workflow starts every role". The citation is at `implementation-loop.md:17`. It's a close call,
  as the finding itself says.
- `a4#4`: **holds**. TD-22's line says no reviewer uses another's result, which TR-21's list
  already rules out. The parallel run is only in the Why. `reviewers.py` and `doc-reviewer.md:211`
  both read TD-22 as "at the same time".
- `a7#7`: **holds**. Same facts as `a4#4`.
- `a4#9`: **holds**. `review_copy.py` says "The base commit is only there so the review diff shows
  as changes not yet committed". TD-2's Why explains only the no-history choice.
- `a5#4`: **holds**. TD-14's Why gives one reason for own code (no Terraform or Pulumi resources),
  and another for the file and check mode.
- `a5#7`: **partly holds**. The two-choices part holds, and choice (b) has no reason. The clash
  between "used very sparingly" and "never" is weak. The Why's "it's used very sparingly" is about
  force pushing in general. The line's "so the init script never force pushes" is about the init
  script, and it is clear.
- `a1#3`: **holds**. `rounds: int = Field(ge=1)` under `# Meets FR-5`, and `project_settings`
  refuses it as a `SettingsError`, which is FR-26's path. Only the project half of FR-5 overlaps.
  The command's half is checked apart in `run_settings`.
- `a2#3`: **holds**. FR-54 lists FR-35, FR-36 and FR-37. The missing FR-65 is planned, as
  `checked.md` says.
- `a7#3`: **holds**. Same as `a2#3`. Its side remark about TD-14 doesn't fit, since a TD has to cite
  by ID the requirements it meets.
- `a4#7`: **holds**, and it is weak as marked. `roles/run.py` says "Starts the role in a new
  session (TR-6)", and `loop/test_run.py:90` names TR-6. The overlap depends on reading TR-21 as
  covering a session's context.
- `a3#12`: **holds**, and it is weak as marked. CS-8 says "since the role hands back its result
  through a tool call". That restates TD-1's method without citing it.
- `a1#7`: **partly holds**. FR-28 and FR-29 do state one condition, turned around. But GEARS needs
  each branch to carry its own While. The example the finding leans on (FR-72 and FR-73) is about a
  list of triggers, not two branches.

Verdict notes:

- The merge of `a3#4` into the AD-11/AD-15 line hides a separate problem. AD-11's Why also makes a
  second choice: "The prompt and its rubric work for any project, so the factory keeps one review
  process, not one tuned to each project." Its reason only restates the choice. `a7#5` would keep
  that sentence, and `a3#4` would split it out and ask Joe for the reason. It needs its own line,
  maybe in topic 11, since only Joe can give the reason.
- The TD-21 line should drop the "very sparingly" versus "never" clash, or mark it weak.
