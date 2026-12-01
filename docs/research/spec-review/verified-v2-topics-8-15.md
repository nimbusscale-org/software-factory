# Verified: topics 8 to 15, and Dropped

Agent `v2-topics-8-15`. Checked against `snapshot/` at `008f3b7`. A ref that shows up in two topics
is checked once, at its first topic.

## 8. When is a second verb a second behavior?

- `a1#2`: **holds**. FR-5, FR-26, FR-35, FR-36, FR-37, FR-38 and FR-65 end "refuse to start the
  run, and say why", and FR-66 ends "and say which file". The code does print the reason as the
  command's exit message (`sys.exit` in `loop/command.py`, lines 85 to 86).
- `a2#9`: **holds**. FR-25, FR-30, FR-72, FR-73 and FR-75 each "post a comment on the PR". The code
  builds one comment holding both FR-25's and FR-30's lists (`findings_comment` in
  `github/pull_request.py`). Steps 3, 4 and 8 of testing-a-run say "the PR's comment", singular.
- `a2#10`: **holds**. FR-57 says "list each part of the repo it would set up, and change nothing".

Verdict changes:

- The topic says "Eight refusals say 'refuse to start the run, and say why'". Seven do. FR-66 says
  "and say which file".
- It says "Two agents raised this in their notes too". Only a2's notes do (line 278). a1 raised it
  as a finding, not in its notes.
- a1#2 has a second point that the topic hides. No item says where the reason goes. The code prints
  it on the command's output. That's a question for Joe of its own, whatever the answer on verbs.

## 9. Items that are the wrong kind, or belong somewhere other than the spec

- `a3#3`: **holds**. AD-11 says "started from road-trip-agent's reviewer". Choosing the quality
  reviewer's prompt is about one role. The rubric line it cites ("If running code in the review
  copy would settle it, the reviewer runs it") is in `review-rubric.md` line 74.
- `a3#8`: **holds**. AD-8's Why is "the implementation loop is made to work before it's made
  cheaper". AD-8 cites no requirement, so it can't be a TD that meets one.
- `a7#6`: **holds**. AD-8, AD-11 and AD-15 are as quoted. Whether AD-15 touches "most of the
  system" is a judgment call, and a3#3 is unsure of it too.
- `a3#10`: **holds**. CS-7 is "No other code standard applies to the scripts in the factory
  plugin". Its Why is only about the Python version. `reviewing.md` lines 198 to 201 do say "A
  decision that only leaves something out of another decision is a problem too."
- `a7#8`: **holds**. T-SEC-3 opens "How all code is written". The CS-9 and CS-7 claims match a3#10
  and a3#13.
- `a3#13`: **holds**. `worked-examples.md` line 90 sorts the same rule as "TD-2. Each agent gets
  only the tools it uses."
- `a5#8`: **holds**. Every init PR goes through `init_repo` in `repo_init/command.py`. It picks the
  branch at lines 68 to 72, then commits and pushes. A comment there already cites TD-21 ("Never
  with --force").
- `a5#9`: **holds**. The one `WORKFLOW` text in `repo_init/files.py` runs `actions/add-to-project`
  and makes its token from `SFE_BOARD_APP_CLIENT_ID` and `SFE_BOARD_APP_PRIVATE_KEY`.
- `a5#11`: **holds**. `Dockerfile` line 21 installs Node 24 and Python 3.14, with a comment citing
  TD-13.
- `a5#13`: **holds**. `role_options` in `roles/definition.py` builds every role's schema from
  `result_model.model_json_schema()`, with the comment "Meets TD-1 and TD-11."
- `a7#9`: **partly holds**. TD-1, TD-11 and TD-13 are as it says. TR-28 isn't a decision, so the
  one-place test doesn't apply to it. That test is in question 8 of "Which doc a fact goes in",
  which is only for decisions. TR-28 reads "The doc reviewer shall run no command but the doc check
  script and `git diff`", a requirement. The finding is unsure of TR-28 itself.
- `a5#14`: **partly holds**. TR-22 doesn't give the implementer the issue's number in so many words.
  But it does give "the working copy", and the run branch is named
  `factory/issue-{issue_number}-...` (`git/working_copy.py` line 42). So the implementer could find
  the number. Passing it in was also an option. TD-6 may be a real choice after all.
- `a7#10`: **holds**. TR-16's and TR-19's Whys are about branches the owner may still need on
  GitHub. `running-on-a-project.md` line 99 does say "Nothing in an SFE outlasts the run, branches
  included."
- `a4#6`: **holds**. TR-8 removes the working copy (`git/working_copy.py`, `shutil.rmtree` under
  "Meets TR-8"). `running-on-a-project.md` lines 96 to 97 say "whatever starts runs deletes the
  branches, not the SFE". No code cites TR-19 yet.

Verdict changes:

- Take TR-28 out of the line on decisions carried out in one place, or mark that part **weak**.
  It's a requirement, so the one-place test doesn't send it to a comment.
- Mark the TD-6 line (a5#14) **weak**. Its premise, that nothing gives the implementer the issue
  number, misses the run branch's name.

## 10. History and plans in a Why

- `a3#2`: **holds** for the Why part. AD-4's Why says "Static typing was what drew the owner to
  TypeScript".
- `a3#8`, `a3#3`: checked under topic 9.
- `a6#17`: **holds**. AD-11 names road-trip-agent and TD-13 names Dust Law. Neither is a term.
- `a5#12`: **holds**. TD-13's Why says "lets the factory be used on both sooner" and "The factory
  will later let each project build its own SFE image".
- `a5#10`: **holds**. TD-16's Why ends "and the issue lands in Backlog". The Backlog status comes
  from a board setting, "Item added to project ... set the status to Backlog"
  (`board/manual-settings.md` line 42).
- `a2#12`: **holds**. FR-44's Why says "a run that ends early names its factory version nowhere
  else". That's only true while FR-14's and FR-43's comment leaves the version out.
- `a4#11`: **holds**. TR-28's Why says they're "the only commands its checks need", which is a fact
  about `reviewing.md` today.
- `a2#13`: **holds**. FR-58's Why names `main`. The code opens the PR into the default branch,
  whatever its name (`base_branch` in `repo_init/github.py`, which reads `default_branch_ref`).

## 11. Whys with a part missing

- `a3#5`: **holds**. AD-1's Why only argues against shell commands around `claude -p`.
- `a3#7`: **holds**. AD-7's gap says only "accepted while the owner starts each run by hand".
  `running-on-a-project.md` line 276 does say "AD-7's accepted gap is deleted".
- `a5#15`: **holds**. TD-20's Why covers only the issue types: "the issue types belong to the
  organization that owns the board".
- `a5#7`: **holds**. TD-21's Why says force pushing is "used very sparingly", but the line says
  "never force pushes". Nothing gives a reason for adding commits to the open PR.
- `a4#10`: **holds**. TR-10's Why explains the mark, not "with no reason". TR-21's Why does say the
  author's reasons sway a review.
- `a1#9`: **holds**. The third sentence of FR-9's Why is guidance. The implementer's prompt holds
  it at "Answering findings", step 2: "weigh its case against your reasons".

Verdict changes:

- The topic says "Each needs a reason only Joe can give". That's wrong for two of the six. TR-10's
  reason is already in TR-21's Why, as the line itself says. FR-9's fix is to cut a sentence, so it
  needs no reason either. Both fit better under topic 10, or as plain fixes.

## 12. Wording that could be built two ways

- `a3#6`: **holds**. Roles get an empty `GH_TOKEN`, and `gh` and `git push` are denied
  (`DENIED_COMMANDS` in `roles/definition.py`). The implementer still has `Bash` and `WebFetch`
  (`roles/implementer.py`).
- `a2#6`: **holds**. The implementer's result schema asks for "Each place where a doc and the code
  say different things and your change leaves both as they are", which is narrower than FR-19.
- `a2#4`: **holds**. The init script prints "They take effect once it's merged"
  (`repo_init/command.py` line 184). `clone_on_init_branch` counts the open PR's files as set up
  for FR-56.
- `a4#12`: **partly holds**. FR-63 and FR-76 do ask for a finding's ID. But FR-18 needs the IDs
  too. TD-12's own Why names "the PR's list of declined findings", and `declined_lines` matches each
  declined finding by its ID. So the fix adds FR-63 and FR-76, and keeps FR-18.
- `a2#11`: **holds**. FR-55 is "The init script shall add no issue to the board", a bare ban.
- `a4#5`: **holds**. TR-12 says only "check its own change". The implementer's prompt says what that
  is: "Run `make check` ... and do the checks its docs ask for".

Verdict changes:

- The **weak** on TR-12 (a4#5) rests on "`reviewing.md` defines it". That's only half true.
  `reviewing.md` covers checking a change to docs, or to code a doc describes. Running the project
  checks with `make check` is only in the implementer's prompt. I'd call it real.
- The TD-12 line says FR-63 and FR-76 "are the ones that need a finding's ID". It should say FR-18
  needs them as well, so the fix adds the two citations and keeps FR-18.

## 13. Names and terms

- `a6#3`: **holds**. TD-14 says "the issue types of the board's owner", and TD-20 says "its owner's
  issue types". TD-20's Why says the organization owns the board.
- `a6#4`: **holds**. The term says "named for the commit of the factory's repo it's built from",
  and FR-45's Why leans on it.
- `a6#5`: **holds**. The Role term says "that the workflow starts", and AD-3 says "The workflow
  starts every role".
- `a6#6`: **holds**. The SFE term says "It holds the factory, and the copies of the project's repo".
  The finding is unsure itself, and the **weak** fits.
- `a6#7`: **holds**. FR-46 uses "the tokens its session had used". "Session" is defined only in
  T-SEC-1.
- `a6#8`: **holds**. FR-34 says "a branch on GitHub", and FR-38's Why says "its copy of the repo".
- `a6#9`: **holds**. All five uses are there as quoted: CS-4 "one run to the next", TD-16 "on each
  run", TD-17 "the organization's projects", FR-51 "a private repo's workflows", and CS-6 "a
  reviewer can read".
- `a6#10`: **holds**. FR-1 says "the implementation loop's command", and FR-5 and FR-44 say "the
  command" alone.
- `a6#11`: **holds**. FR-52 and TD-14 use "labels" for issue labels. AD-15 and TD-12 use it for
  finding labels.
- `a6#12`: **holds**. TR-10 says "mark each declined finding as declined", and TR-20 says "mark
  each finding ... as not given".
- `a6#13`: **holds**. The term says "One review of a run's work", while TR-23 says "the quality
  reviewer's review".
- `a6#14`: **holds**. FR-28 and FR-76 both say "the issue's PR".
- `a6#15`: **holds**. None of spec, blueprint or docs is a term. `review-rubric.md` line 22 says
  "Code comments are part of the docs", which FR-20 doesn't say.
- `a6#16`: **holds**. No spec item uses "dropped candidate". `DroppedCandidate` is in
  `roles/quality_reviewer.py` and `roles/doc_reviewer.py`. AD-11's and TR-23's Whys use "candidate"
  alone.
- `a6#17`: checked under topic 10.
- `a5#6`: **holds**. GitHub Free is in TD-15's Why, TD-19's Why, FR-51's gap and FR-60.
- `a2#5`: **holds**. FR-60 repeats the cause in FR-51's gap almost word for word.
- `a7#18`: **holds**. The notes hold the organization choice and the one-board choice at lines 1343
  and 1355, and the parent's move to In development at line 1422. No spec item holds them. No code
  in `github/board.py` or `loop/run.py` moves a parent.

## 14. Section layout

- `a7#11`: **holds**. FR-5 and FR-26 are in F-SEC-3, and the other refusals are in F-SEC-2. FR-42
  and FR-43 are in F-SEC-6. The rule it cites is in `changing-items.md` line 62.
- `a7#12`: **holds**. TR-8, TR-16, TR-18 and TR-19 are in T-SEC-4. TD-7, TD-8 and TD-9 are in T-SEC-5.
  TD-20 and TD-21 are in T-SEC-8. "Split a section" is in `changing-items.md` line 66.

## 15. Copies outside the specs

- `a7#13`: **holds**. `project-contract.md` restates FR-26, FR-36, FR-37, FR-38, TR-23 and TR-24. It
  says "A run commits every change in its copy of the repo, so such a file would be committed with
  its work", which is FR-38's Why but for the last two words.
- `a7#16`: **holds**. The README part was checked already. `board/manual-settings.md` ends "Auto-add
  to project isn't used, since GitHub Free allows one, which adds the issues of one repo", which is
  TD-15's Why.
- `a7#20`: **holds**. The built parts exist: `project-contract.md`, `plugin/`, `tests.md`, and the
  default of 2 rounds in `factory.toml`. `running-on-a-project.md` still says "Until phase 2 is
  built, the prompts tell the role to read the project's CLAUDE.md" (line 110). `testing-a-run.md`
  still says rounds go "from 3 to 2" (line 78). `blueprints.md` has rules for retiring a whole
  blueprint, and none for one that's partly built.

Verdict changes:

- a7#13 has a second point the topic leaves out. The "Project contract" term in T-SEC-1 is used by
  no item in either spec. That's a cheap fix and could go in topic 13.

## Dropped

- `a1#5`: **holds**, and the drop is right. `testing-a-run.md` line 226 says "Replace FR-24".
- `a1#6`: **holds**, and the drop is right. Line 228 says "Replace FR-28" and plans an item next to
  FR-29.
- `a7#17`: **holds**, and the drop is right. It's the same two changes. Its point that FR-65 to
  FR-75 are already in the spec ahead of their code is covered by lesson 1 in `checked.md`.
- `a7#19`: **holds**, and the drop is right. The notes' entry at line 1296 says "FR-61 has every
  reviewer run in every round, so the quality reviewer's skip changes it."
- `a5#16`: **holds**. TD-4 lists FR-17, FR-19, FR-21 and FR-20, and not FR-74.

Verdict changes:

- Don't drop a5#16. The drop rule needs a blueprint to name the spec item it changes, and
  testing-a-run never names TD-4. `checked.md` says so itself. The blueprint says only "a new field
  of its result". It doesn't say whether FR-74's list comes from the last result, like TD-4, or is
  kept from every result, like TD-5. That's an open choice. It belongs on the list of questions for
  Joe.
