# a6-citations: cited spec IDs, wording shared with a spec, one fact in two comments

Scope: every cited spec ID in `src/software_factory/`, code and tests; script lines that pair a
spec with a `.py` file; facts written in comments in more than one place. Snapshot at `dc27bdd`.

## Findings

### Code files

1. **Where:** `src/software_factory/loop/settings.py:20`, also `src/software_factory/config.py:62` and `:65-66`.
   - **Label:** F9
   - **Check:** each claim is true (code-comments.md, "Where a claim comes from": an ID's item says what this code does).
   - **What's wrong:** `SettingsError` says "A setting isn't valid, so the run is refused (FR-26)." The review command raises it too (`review/review.py:39` and `:155`). There it ends the review command without a review, which is FR-94, not a refused run. `config.py:65-66` has the same gap: "It's here so a run checks it, and doesn't refuse a project that sets it (TR-14, FR-26)." The review command reads the same settings.
   - **Suggested fix:** `settings.py:20`: "A setting isn't valid (FR-26, FR-94). The message says why, in words for the owner." `config.py:62`: "# Meets FR-26 and FR-94." `config.py:65-66`: "It's here so the factory checks it, and doesn't refuse a project that sets it (TR-14)."
   - **Needs Joe:** no
   - **Source:** FR-26, FR-94; `review/review.py` `REVIEW_ENDING_ERRORS` and `review_clone`.

2. **Where:** `src/software_factory/loop/run.py:66`
   - **Label:** F9
   - **Check:** each claim is true; an ID goes where the item is carried out.
   - **What's wrong:** `RunEndedError` says "The run ended without a PR, and the issue says why (FR-13, FR-14)." `end_run` (`run.py:181-187`) also hands back this error when `end_without_pr` fails. `end_without_pr` posts the comment first (`github/board.py:162-163`), so when that post fails, the issue says nothing. The claim is then false. FR-13 and FR-14 are carried out in `end_without_pr`, which already cites them (`board.py:161`).
   - **Suggested fix:** "The run ended without a PR. The message says why, in words for the owner."
   - **Needs Joe:** no
   - **Source:** FR-13, FR-14; `loop/run.py` `end_run`; `github/board.py` `end_without_pr`.

3. **Where:** `src/software_factory/loop/run.py:57-59`
   - **Label:** N7
   - **Check:** an ID goes where the item is carried out; no facts about the rest of the system today (code-comments.md, "These stay out").
   - **What's wrong:** "The run is refused, so the issue and its board are as they were (FR-77)." The error doesn't keep the issue and board as they were. The order of steps in `run_in` does that. FR-77's other part, naming files up to a set number with how many more, is carried out in `loop/contract.py:51-55` and `left_no_files`, which cite nothing. "Raised for FR-26, FR-35, FR-36, FR-37, FR-38 and FR-78." is a list of what callers do today. It goes stale with no pointer back when a new refusal is built, such as FR-65 or FR-66.
   - **Suggested fix:** "The run is refused. The message says why, in words for the owner." Put "# Meets FR-77." on `LISTED_FILES` in `contract.py`, and on the `except` in `run_in` (`run.py:127`) that refuses before anything changes on GitHub.
   - **Needs Joe:** no
   - **Source:** FR-77; `loop/run.py` `run_in`; `loop/contract.py` `left_no_files`.

4. **Where:** `src/software_factory/roles/run.py:46` and `:57`
   - **Label:** N7
   - **Check:** an ID goes only where this code is the place the item is carried out (code-comments.md, "What a comment holds").
   - **What's wrong:** `start` says "Starts the role in a new session (TR-6)." and `resume` says "Resumes the session that `outcome` came from (TD-3)." Both are generic, used by every role. TR-6 is about reviewers, and `start` also starts the implementer. TR-6 is carried out where the reviewers call `start` (`loop/reviewers.py:68`, `:81`), and `run_reviewers` already cites it (`reviewers.py:111`). TD-3 is carried out where `rounds.py:74` resumes the implementer, which cites nothing. With the IDs gone, each docstring only repeats the method's name.
   - **Suggested fix:** delete both docstrings. Add "# Meets TD-3." above `context.runner.resume(` at `loop/rounds.py:74`.
   - **Needs Joe:** no
   - **Source:** TR-6, TD-3; callers of `RoleRunner.start` and `resume`.

5. **Where:** `src/software_factory/loop/reviewers.py:49`
   - **Label:** N7
   - **Check:** one fact in one place ("The comment where the thing is defined": a function that passes the value along doesn't say it again).
   - **What's wrong:** "The project's turn caps, else the factory's defaults (FR-6)." on `ReviewContext.turn_caps`, which only carries the value. The fallback is worked out in `loop/settings.py` `project_settings`, and `config.py:77` already says the config holds the factory's defaults (FR-6). FR-6's "each time it starts or resumes" part is carried out at `roles/definition.py:109`, which cites it.
   - **Suggested fix:** delete.
   - **Needs Joe:** no
   - **Source:** FR-6; `loop/settings.py`; `roles/definition.py:109`.

6. **Where:** `src/software_factory/roles/definition.py:27` and `:107`
   - **Label:** N7
   - **Check:** the item says what this code does.
   - **What's wrong:** both cite only TR-22, which is the implementer's access. `ROLE_ENVIRONMENT` and `role_options` apply to every role. The reviewers' access is TR-21 (and TR-26 for the review command, which points to TR-21). A maintainer reading "(TR-22)" could take memory and `@path` reads as an implementer-only concern.
   - **Suggested fix:** `:27`: "# Claude Code's memory would carry notes from one run to the next (TR-21, TR-22)." `:107`: "... makes Claude Code read that file into the prompt (TR-21, TR-22)."
   - **Needs Joe:** no
   - **Source:** TR-21, TR-22, TR-26.

7. **Where:** `src/software_factory/roles/definition.py:79`
   - **Label:** N7
   - **Check:** the item says what this code does. Unsure: the fit is loose rather than wrong.
   - **What's wrong:** "... such as what a reviewer suspected before a command settled it (FR-40)." FR-40 says each step of a transcript is written to the run folder as the agent takes it. It says when steps are written, not that thinking is in them. The setting is about what a transcript holds, which the Transcript term covers, and terms have no ID.
   - **Suggested fix:** drop "(FR-40)" and keep the reason.
   - **Needs Joe:** no
   - **Source:** FR-40; "Transcript" in the functional spec's Terms.

8. **Where:** `src/software_factory/github/pull_request.py:271-275`
   - **Label:** N7
   - **Check:** a copy of a rule from a spec; cite the ID instead (code-comments.md, "These stay out" and "How it's written").
   - **What's wrong:** "It opens with the reviewers, so a reviewer that found nothing still shows it reviewed the work." This restates FR-90 and its Why ("a reviewer that found nothing then still shows that it ran"). FR-90 is cited nowhere in the code. The review command's comment (`review/review.py:124-126`) does the same and has no comment.
   - **Suggested fix:** "The comment on the run's PR. Meets FR-90." Add "# Meets FR-90." above the `comment = (` at `review/review.py:124`.
   - **Needs Joe:** no
   - **Source:** FR-90.

9. **Where:** `src/software_factory/github/board.py:116-118`
   - **Label:** N7
   - **Check:** a reason a spec item holds is cited by ID, not restated.
   - **What's wrong:** "Every project the factory runs on shares the one board" restates AD-18 ("One board holds the issues of every project the factory runs on") with no ID.
   - **Suggested fix:** "One board holds every project's issues (AD-18), so a run goes straight to it, and doesn't look for it through the repo's links. A repo can link to any number of boards."
   - **Needs Joe:** no
   - **Source:** AD-18.

10. **Where:** `src/software_factory/loop/rounds.py:25`
    - **Label:** N7
    - **Check:** a reason a spec item holds is cited by ID.
    - **What's wrong:** "The implementer's work changed no file, so the run ends." is TR-35 (the implementer hands back "done" without changing a file, so its job aborts), with no ID. TR-35 is cited nowhere in the code.
    - **Suggested fix:** "Meets TR-35." on the docstring, or as a line comment above the `if await commit(...) is None:` at `rounds.py:61`.
    - **Needs Joe:** no
    - **Source:** TR-35.

11. **Where:** `src/software_factory/github/pull_request.py:69`
    - **Label:** N7
    - **Check:** a copy of a spec item; cite the ID alone.
    - **What's wrong:** "Such as `R2-3`, the third finding of round 2 (TD-12)." copies TD-12's own example ("such as `R2-3` for the third finding of round 2"). TD-12 is carried out in `loop/rounds.py` `numbered`, which cites it.
    - **Suggested fix:** delete.
    - **Needs Joe:** no
    - **Source:** TD-12.

12. **Where:** `src/software_factory/git/pull_request_clone.py:56-57`
    - **Label:** N7
    - **Check:** when a spec item holds the reason, cite its ID alone.
    - **What's wrong:** "Meets TR-25. Where the head branched off, so changes made on the base branch since then aren't in the review diff." The second sentence restates TR-25 ("the PR's changes since its head branch branched off its base branch").
    - **Suggested fix:** "# Meets TR-25."
    - **Needs Joe:** no
    - **Source:** TR-25.

13. **Where:** `src/software_factory/loop/command.py:1`
    - **Label:** N7
    - **Check:** use the terms the specs define (code-comments.md, "How it's written").
    - **What's wrong:** "The implementation loop's command (FR-1)." The specs have no "implementation loop". FR-1 calls it starting a run, and "implementation phase" is a different thing, a part of a run. A reader could take the module for the implementation phase alone.
    - **Suggested fix:** "The command that starts a run (FR-1)."
    - **Needs Joe:** no
    - **Source:** FR-1; Terms "Run" and "Implementation phase".

### Test markers

14. **Where:** `src/software_factory/loop/test_run.py:117`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says (tests.md, "Each test names the rule it checks").
    - **What's wrong:** "# TD-5 and FR-18." sits above `assert "Closes #7" in opened.body`, which checks FR-16, not TD-5 or FR-18.
    - **Suggested fix:** "# FR-16." above line 118, and "# TD-5, FR-18." above line 119.
    - **Needs Joe:** no
    - **Source:** FR-16, FR-18, TD-5.

15. **Where:** `src/software_factory/loop/test_run.py:121-125`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# FR-25." also covers `assert board_status(github) == "In review"` at line 125. That checks FR-28 (a PR with no finding to check shows as ready for the owner).
    - **Suggested fix:** "# FR-28." above line 125.
    - **Needs Joe:** no
    - **Source:** FR-25, FR-28.

16. **Where:** `src/software_factory/loop/test_contract.py:32`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# FR-35, FR-36, FR-37: refused, so nothing but the read of the issue reached GitHub." The assert under it checks that a refused run changes nothing on GitHub. That is FR-77 ("change nothing on the issue or the board"). The refusal itself is the `pytest.raises` above it. The helper also serves the FR-38 test, which the list leaves out.
    - **Suggested fix:** "# FR-77."
    - **Needs Joe:** no
    - **Source:** FR-77; callers of `refused_reason`.

17. **Where:** `src/software_factory/loop/test_contract.py:135`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# FR-36." on `test_setup_that_runs_past_its_time_limit_fails`. The asserts check that a target past its time limit fails. That is FR-79. The test calls `make` directly, so no run is refused, which is what FR-36 says.
    - **Suggested fix:** "# FR-79."
    - **Needs Joe:** no
    - **Source:** FR-36, FR-79.

18. **Where:** `src/software_factory/loop/test_run_refused.py:20` and `:22`
    - **Label:** N7
    - **Check:** the marker goes right above the asserts it names (tests.md).
    - **What's wrong:** "# FR-26." is on two of the seven cases in the `parametrize` list, not above the asserts. The other five cases check FR-26 just as much, but read as unmarked. `assert github.operations == []` at line 41 checks FR-77 and has no marker.
    - **Suggested fix:** delete both case comments. Put "# FR-26." above the `with pytest.raises` at line 38, and "# FR-77." above line 41.
    - **Needs Joe:** no
    - **Source:** FR-26, FR-77.

19. **Where:** `src/software_factory/loop/test_run_ends.py:224` and `:270`
    - **Label:** N7
    - **Check:** a marker names each item its asserts check (tests.md: "A comment can name several IDs").
    - **What's wrong:** "# FR-34." also covers `assert_ended_without_pr(github, f"The run's work is on the branch `{RUN_BRANCH}`.")`. That checks FR-86 (the comment names the run branch). FR-86 is cited nowhere in the code or tests.
    - **Suggested fix:** "# FR-34, FR-86." at both places.
    - **Needs Joe:** no
    - **Source:** FR-34, FR-86.

20. **Where:** `src/software_factory/loop/test_run_ends.py:181`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# FR-34." sits above an assert that the comment says "The run branch couldn't be put on GitHub". FR-34 says the factory puts the branch on GitHub. It doesn't say what happens when that fails. No item says the comment tells the owner the push failed. FR-14 (the comment gives the reason) is the nearest.
    - **Suggested fix:** "# FR-14." if Joe agrees that FR-14 covers it; otherwise a new item, or a `Bug:` marker.
    - **Needs Joe:** yes. When the run branch can't be pushed, should a spec item say the issue's comment says so, or does FR-14 cover it?
    - **Source:** FR-14, FR-34; `loop/run.py` `with_work_on_github`.

21. **Where:** `src/software_factory/loop/test_run_ends.py:48`, `src/software_factory/loop/test_run.py:40`
    - **Label:** N7
    - **Check:** how a test names its rule (tests.md: a comment right above the asserts, such as `# FR-5.`).
    - **What's wrong:** the helper `assert_ended_without_pr` has the docstring "Meets FR-13 and FR-14." "Meets" is how code that carries out an item cites it, not how a test names what it checks. `test_run_with_an_important_finding_each_round` names FR-15 in a docstring ("FR-15's scenario: the implementer's last answer goes to the PR unreviewed."), which also restates the scenario, and has no marker above the asserts that check it.
    - **Suggested fix:** in the helper, replace the docstring with "# FR-13, FR-14." above its asserts. In the test, delete the docstring and put "# FR-15." above `assert not roles.turns` at line 70 and the commit list at line 74.
    - **Needs Joe:** no
    - **Source:** tests.md; FR-13, FR-14, FR-15.

22. **Where:** `src/software_factory/loop/test_run_reviewers.py:76-80` and `:89-105`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# TD-12." covers line 80, `"**Suggested rewrite:** The game shall deal 7 tiles" in answer_prompt`. That checks that the doc reviewer's rewrite reaches the implementer, which TD-12 (finding IDs) doesn't say. "# FR-63." covers line 105, `"the quality reviewer and the doc reviewer, reviewed" in comment`, which checks FR-90. Unsure on line 80: FR-23 gives the implementer the findings, and a finding carries its rewrite, so FR-23 is the nearest fit.
    - **Suggested fix:** "# FR-23." above line 80, and "# FR-90." above line 105.
    - **Needs Joe:** no
    - **Source:** TD-12, FR-23, FR-63, FR-90.

23. **Where:** `src/software_factory/repo_init/test_init.py:158-164`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# FR-59." also covers lines 160-164. Those check that the repo's own labels and its own settings are left as they are, which is FR-56.
    - **Suggested fix:** "# FR-56." above line 160.
    - **Needs Joe:** no
    - **Source:** FR-56, FR-59.

24. **Where:** `src/software_factory/repo_init/test_init.py:191`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# FR-58." on `test_repo_with_no_commits_is_refused_before_any_change`. The asserts check that the script tells the owner why, and changes nothing. That is TR-37 (leave a repo with no commits as it is) and FR-98 (tell the owner why). FR-58 is only TR-37's Why.
    - **Suggested fix:** "# TR-37, FR-98."
    - **Needs Joe:** no
    - **Source:** TR-37, FR-58, FR-98.

25. **Where:** `src/software_factory/git/test_command.py:93`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** "# AD-7." above an assert that git sends the token, as `x-access-token`, when the remote asks for a login. That checks that the workflow's git can log in. AD-7 says only the workflow can use the factory's GitHub access, and nothing here checks that a role can't. The other AD-7 test in the file (line 105) does check that. No item fits the login check.
    - **Suggested fix:** for Joe to choose: a `Bug:` marker if a bug caused it, or the item the push serves (FR-15 or FR-34).
    - **Needs Joe:** yes. Which rule should the test of git sending the token name, since AD-7 is about keeping it from the roles?
    - **Source:** AD-7; `git/command.py` `WITH_TOKEN`.

26. **Where:** `src/software_factory/github/test_board_setup.py:136`, `:148` and `:307`
    - **Label:** F9
    - **Check:** the asserts below a marker check what the item says.
    - **What's wrong:** `:136` "# TD-31." checks that a new board whose number differs from the config's makes the script say "Set board.number to N". `:148` "# TD-31." checks that a board with another title is refused before any change. `:307` "# TD-30." checks that an owner that isn't an organization is refused before any change. TD-30 and TD-31 say the factory's code sets the board from the board file and config, can run again, and has a check mode. None of them says these refusals. The rules for `:136` and `:148` live in code comments in `board_setup.py` (such as line 134). AD-17 (the board belongs to an organization) fits `:307`.
    - **Suggested fix:** `:307`: "# AD-17." `:136` and `:148`: for Joe.
    - **Needs Joe:** yes. For a rule whose home is a code comment, such as refusing a board the config names by mistake, what should its test's marker name?
    - **Source:** TD-30, TD-31, AD-17; `github/board_setup.py:134`.

27. **Where:** `src/software_factory/loop/test_real_run.py:157`, `:161` and `:188`
    - **Label:** N7
    - **Check:** the asserts below a marker check what the item says. Unsure: these are loose fits more than wrong ones.
    - **What's wrong:** `:157` "# TR-21, TR-22." checks that the prompts name standards files that exist in the factory plugin. TD-26 (every role gets all of the factory standards, which meets TR-21 and TR-22) says that directly, and is cited nowhere. `:161` and `:188` "# TR-21." check that a role read the factory's own rubric, in the second test even though the project has a rubric of its own. That is AD-14 (the standards reach the roles as a skill in the factory plugin), with AD-13.
    - **Suggested fix:** `:157`: "# TD-26." `:161`: "# AD-14." `:188`: "# AD-13, AD-14."
    - **Needs Joe:** no
    - **Source:** TR-21, TR-22, TD-26, AD-13, AD-14.

28. **Where:** `src/software_factory/test_run_sfe.py:166` and `:138-142`
    - **Label:** N7
    - **Check:** a marker names each item its asserts check.
    - **What's wrong:** `:166` "# FR-44." covers an assert that the factory version is `<commit>-local`. The value's form is TD-24 and TD-25. At `:138`, "# FR-44." also covers `assert not (folder / "factory-changes.diff").exists()`, which is FR-45.
    - **Suggested fix:** `:166`: "# FR-44, TD-24, TD-25." Put "# FR-45." above line 142.
    - **Needs Joe:** no
    - **Source:** FR-44, FR-45, TD-24, TD-25.

### One fact in comments in more than one place

29. **Where:** `src/software_factory/loop/run.py:88`, `src/software_factory/loop/rounds.py:36`, `src/software_factory/review/review.py:67`; also `loop/rounds.py:121`.
    - **Label:** N7
    - **Check:** "Where it goes": what a value means goes in one place; a function that passes the value along doesn't say it again.
    - **What's wrong:** "The run folder's list of reviews (FR-63), or None to keep no list." is written word for word on three fields that only carry the path. `keep_reviews` says again "`review_list` is None to keep no list." What None means is decided in `add_review` (`loop/review_list.py:47`), which says it.
    - **Suggested fix:** delete the comments at `run.py:88`, `rounds.py:36` and `review.py:67`, and the second sentence of `keep_reviews`. If a reader needs to know what the path is, rename the fields `review_list_path` rather than comment each one.
    - **Needs Joe:** no
    - **Source:** FR-63; `loop/review_list.py` `add_review`.

30. **Where:** `src/software_factory/loop/run.py:86`, `src/software_factory/loop/rounds.py:34`, `src/software_factory/review/review.py:65`, `src/software_factory/github/pull_request.py:80`
    - **Label:** N7
    - **Check:** "When a comment is needed": a better name is the better home.
    - **What's wrong:** "# The run folder's name." is on four `run_folder: str` fields. It only tells the reader it's a name, not a path.
    - **Suggested fix:** rename the fields `run_folder_name` and delete the four comments.
    - **Needs Joe:** no
    - **Source:** the code.

31. **Where:** `src/software_factory/github/pull_request.py:83` and `:87`; `src/software_factory/loop/rounds.py:45` and `:47`
    - **Label:** N7
    - **Check:** one fact in one place; a value passed along isn't explained again.
    - **What's wrong:** `RunRecord.declined` says "From every one of the implementer's results (TD-5)." and `RunRecord.given` says "The IDs of the findings the workflow gave the implementer.", word for word the same as `Kept.declined` and `Kept.given` in `rounds.py`. `work_and_rounds` fills `Kept` and copies it into `RunRecord`. TD-5 is carried out where `rounds.py:60` and `:77` extend `kept.declined`.
    - **Suggested fix:** delete the two comments on `RunRecord`.
    - **Needs Joe:** no
    - **Source:** TD-5; `loop/rounds.py` `work_and_rounds`.

32. **Where:** `src/software_factory/repo_init/command.py:183-184` (and `:125-126`)
    - **Label:** N7
    - **Check:** one fact in one place.
    - **What's wrong:** "Its files count as set up (FR-56), but they reach the default branch, and take effect, only once the PR merges." The first half repeats `clone_on_init_branch`'s docstring ("the files it holds count as set up ... (FR-56)"). The second half repeats the message printed right below it ("They take effect once it's merged.").
    - **Suggested fix:** delete.
    - **Needs Joe:** no
    - **Source:** FR-56; the code.

33. **Where:** `src/software_factory/github/pull_request.py:156-158` and `:187`
    - **Label:** N7
    - **Check:** one fact in one place.
    - **What's wrong:** `open_pull_request` cites FR-76 twice: in its docstring ("it also posts a comment on the issue (FR-76)") and on the line that does it ("# Meets FR-76.").
    - **Suggested fix:** drop "(FR-76)" from the docstring, and keep the line comment.
    - **Needs Joe:** no
    - **Source:** FR-76.

34. **Where:** `src/software_factory/loop/command.py:72` and `src/software_factory/review/command.py:51`
    - **Label:** N7
    - **Check:** one fact in one place.
    - **What's wrong:** "The GitHub CLI reads the same variable for the workflow's requests to GitHub." is written in both `main` functions, above the same `from_environment("GH_TOKEN")` call. `review/command.py` already imports from `loop/command.py`.
    - **Suggested fix:** move the token read into one shared function in `loop/command.py`, with the comment once, and call it from both.
    - **Needs Joe:** no
    - **Source:** the code.

## End

- **Counts:** 52 files read: every non-test file in `src/software_factory/` that cites an ID, read whole, plus `loop/findings.py`; and every test file that cites one, read whole or around each marker. About 326 cited IDs checked, from the grep in the task (fewer than the 400 the task guessed), plus a check of every comment line that appears more than once in `src/`. All cited IDs resolve. Of the script's lines that pair a spec with a `.py` file, none is a finding: `messages.py:11`, `command.py:113`, `test_init_messages.py:50` and `files.py:111` are text the code prints or an agent reads; `review.py:101`, `pull_request.py:39` and `test_review.py:133` share a name for one thing ("the body of the issue the PR closes", "ends without a review"); `quality_reviewer.py:77` is the tool reason CS-11 asks for, and only shares TR-23's description of the reviewer's task.
- **Notes for the curator design:**
  - Several items the code carries out are cited nowhere: FR-79, FR-86, FR-89, FR-90, FR-93, FR-94, FR-98, TR-32, TR-35, TD-4, TD-26. `check_docs.py --uncited` would list them, but a curator also needs to tell "built, not cited" from "not built yet" (FR-65 to FR-75), which only reading the code shows.
  - A marker covers every assert after it, up to the next marker, and tests.md doesn't say so. Most wrong markers here (findings 14, 15, 22, 23, 28) are an assert added under a marker that was right for the asserts before it. A rule such as "a new assert under a marker checks that marker's items, or gets its own" would make this checkable.
  - tests.md has no answer for a test of a rule whose home is a code comment, not a spec (finding 26). Such tests borrow a nearby ID.
  - "Where it's carried out" is hard to judge for a shared helper used by several roles (finding 4): the standards don't say whether the ID goes on the helper or on the caller that makes the choice.
  - The brief's rule for printed text left out FR-59, whose wording is nearly the init script's message (`files.py:111`). A curator needs a rule for a spec item that fixes a message's wording: whether that is a copy, or the requirement the message meets.
