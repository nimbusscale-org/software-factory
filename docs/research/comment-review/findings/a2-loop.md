# Comment review: `src/software_factory/loop/`

Agent: a2-loop. Snapshot at `dc27bdd`. Citation checks (whether an ID says what the code does) were
skipped, as the task asked.

The script's lines for this folder:

- `run.py:169` "yet": a real use ("not yet committed"), not history. Not a finding.
- `contract.py:25` copy of the blueprint: outside this review. The comment's reason matches its
  source, the "The make targets" paragraph of `docs/blueprints/running-on-a-project.md`.
- `messages.py:11` copy of FR-9: `FINDINGS_INTRO` is text the implementer reads, not a comment.
  Not a finding.

## Findings

### 1. The token comment sits on the wrong constant

- **Where:** `src/software_factory/loop/contract.py:29-30`
- **Label:** N7
- **Check:** "Where it goes": put a comment next to the smallest piece of code it explains. "These
  stay out": what the code says at its own level.
- **What's wrong:** The comment is above `CLAUDE_TOKEN_VARIABLES`, but its first sentence ("The
  targets run the project's own commands, so they get no token") and "(AD-7 for the GitHub token)"
  explain `LEFT_OUT`, 17 lines down. That's where the GitHub token variables are left out. The
  sentence "These are the variables Claude Code reads its token from" only repeats the constant's
  name.
- **Suggested fix:** Delete the comment above `CLAUDE_TOKEN_VARIABLES`. Above `LEFT_OUT`, write:
  `# The targets run the project's own commands, so they get neither Claude Code's token nor the
  GitHub token (AD-7).`
- **Needs Joe:** no
- **Source:** the code in `contract.py:31-49`. `GITHUB_TOKEN_VARIABLES` is in `git/command.py:60`.
  The reason is in `running-on-a-project.md`, "The make targets".

### 2. A unit written in the docstring instead of the name

- **Where:** `src/software_factory/loop/contract.py:97`
- **Label:** N7
- **Check:** "When a comment is needed": a better name, such as one that carries its unit.
- **What's wrong:** "runs past `time_limit`, in seconds" puts the unit in the docstring. A caller
  who reads only the signature `time_limit: float = TIME_LIMIT_SECONDS` can't see it.
- **Suggested fix:** Rename the parameter to `time_limit_seconds`. Then the docstring's second
  sentence becomes "Raises ContractError when it fails, or runs past `time_limit_seconds`."
- **Needs Joe:** no
- **Source:** the code. `test_contract.py:133` passes `time_limit=0.5`, so the rename touches it
  too.

### 3. `reviewer_message`'s docstring uses a term the specs don't define, and an unclear "it"

- **Where:** `src/software_factory/loop/messages.py:36-39`
- **Label:** N7
- **Check:** "How it's written": use the code's names and the terms the specs define.
- **What's wrong:** "`issue_body` is None for work with no task issue" uses "task issue", which no
  spec defines. TR-26 says "the issue the PR closes". Also, in "`declined_ids` the IDs of the ones
  it declined", the "it" can be read as the workflow. The implementer is the one that declines.
- **Suggested fix:** "`issue_body` is None when the work has no issue, such as a PR that closes no
  issue. `earlier` holds the reviewer's own findings from the run's earlier rounds. `given_ids`
  holds the IDs of the ones the workflow gave the implementer, and `declined_ids` the IDs of the
  ones the implementer declined."
- **Needs Joe:** no
- **Source:** TR-26, F-SEC-1 Terms, T-SEC-1 Terms. `review/review.py:157` passes
  `issue_body()`, which is None when the PR closes no issue or more than one
  (`review/pull_request.py:38-43`).

### 4. "The mark alone" calls "declined" a mark

- **Where:** `src/software_factory/loop/messages.py:68`
- **Label:** N7
- **Check:** "How it's written": use the terms the specs define (one meaning for each term).
- **What's wrong:** `# The mark alone, with no reason (TR-10).` In this code, a mark is one of
  important, pre-existing, nit or to check (`MARK_NAMES`). The docstring above uses the word that
  way: "adds after the finding's mark". The line below returns ", declined by the implementer",
  which isn't a mark. What the comment means is that the implementer's reason stays out.
- **Suggested fix:** `# The implementer's reason stays out (TR-10).`
- **Needs Joe:** no
- **Source:** `github/pull_request.py:328` (`MARK_NAMES`), and `earlier_mark`'s own docstring.

### 5. `ReviewContext`'s docstring says the runner and turn caps are reviewed

- **Where:** `src/software_factory/loop/reviewers.py:43`
- **Label:** F9
- **Check:** "If it were gone, what would the next reader get wrong?" Is each claim true?
- **What's wrong:** `"""What every reviewer reviews."""` sits on a type that holds the runner, a
  repo path, the diff and the turn caps. Only the diff is what the reviewers review. The name and
  fields already show what the type is for.
- **Suggested fix:** Delete.
- **Needs Joe:** no
- **Source:** the fields at `reviewers.py:45-50`.

### 6. `turn_caps` repeats where its value comes from

- **Where:** `src/software_factory/loop/reviewers.py:49`
- **Label:** N7
- **Check:** "When a comment is needed": the comment where the thing is defined. A place that only
  passes the value along doesn't say it again.
- **What's wrong:** `# The project's turn caps, else the factory's defaults (FR-6).`
  `ReviewContext` only carries the value. The rule "the project's, else the factory's" is carried
  out in `settings.py` (`run_settings` and `project_settings`), and `run_settings`'s docstring
  already says it. A change there leaves this copy stale.
- **Suggested fix:** Delete.
- **Needs Joe:** no
- **Source:** `settings.py:35-71`, `config.py:59-67`.

### 7. `reviewer_names`' docstring copies output a test checks

- **Where:** `src/software_factory/loop/reviewers.py:94-95`
- **Label:** N7
- **Check:** "These stay out": a copy of text that has another home, such as an example of output
  a test already checks.
- **What's wrong:** "such as "the quality reviewer and the doc reviewer"" copies the output that
  `test_run_reviewers.py:105` checks. It goes stale as soon as a reviewer is added or renamed in
  `REVIEWERS`.
- **Suggested fix:** `"""Every reviewer's name, joined into one phrase for a sentence."""`
- **Needs Joe:** no
- **Source:** `test_run_reviewers.py:105`, `REVIEWERS` at `reviewers.py:87`.

### 8. `numbered()`'s docstring describes how other files order things

- **Where:** `src/software_factory/loop/rounds.py:101-107`. The pointers to it are at
  `src/software_factory/loop/reviewers.py:85-86` and
  `src/software_factory/loop/findings.py:34`.
- **Label:** F9
- **Check:** "These stay out": what the code says at its own level, and facts about the rest of
  the system today. "Where it goes": next to the smallest piece of code it explains.
- **What's wrong:** `numbered()` only numbers `reviews` in the order it's given. The docstring
  goes on to say "which is the order of REVIEWERS: the quality reviewer's findings first, then
  the doc reviewer's. Within the doc reviewer's, its `findings` come first, then its `to_check`,
  then its `questions`." That repeats the `REVIEWERS` tuple in `reviewers.py` and the code of
  `doc_reviewer_findings` in `findings.py`. Swap either one and this docstring is false. The
  reason it gives, "so a round's IDs don't depend on which reviewer finished first", is carried
  out by `in_order()` in `reviewers.py`, which has no comment.
- **Suggested fix:**
  - `numbered()`: `"""Meets TD-12. The places follow the order of `reviews`."""`
  - `in_order()` in `reviewers.py`: `# In the order of REVIEWERS, not the order the reviewers end
    in, so a round's finding IDs (TD-12) don't depend on which reviewer finished first.`
  - `REVIEWERS`: `# Meets FR-61 and FR-47. This order is the order of a round's finding IDs.`
  - `findings.py:34`: `# This order is the order of the doc reviewer's finding IDs in a round.`
- **Needs Joe:** no
- **Source:** `reviewers.py:87-90` and `reviewers.py:138-139`, `findings.py:33-85`, TD-12.

### 9. `add_review` says each review is written as it ends, but it's written after the round

- **Where:** `src/software_factory/loop/review_list.py:46-47`
- **Label:** F9
- **Check:** Is each claim true?
- **What's wrong:** "One line for each review as it ends, so a run that stops partway keeps the
  reviews before it." The reviews aren't written as each one ends. `run_reviewers` collects them,
  and calls `keep` (which calls `add_review`) only once every reviewer has ended or one has
  aborted. For example, the doc reviewer ends first and the quality reviewer is still running when
  the machine shuts down. The doc reviewer's review is then lost, though the comment says it's
  kept.
- **Suggested fix:** "Adds the entry to the end of the list, one JSON object a line, so a run that
  stops partway keeps the reviews of its earlier rounds. Does nothing when `review_list` is None,
  which keeps no list."
- **Needs Joe:** no. Whether each review *should* be written as it ends is a code question, not a
  comment one.
- **Source:** `reviewers.py:114-135`, `rounds.py:116-129`.

### 10. `run_folder` needs a comment because its name doesn't say it's a name

- **Where:** `src/software_factory/loop/run.py:86` and `src/software_factory/loop/rounds.py:34`
- **Label:** N7
- **Check:** "When a comment is needed": a better name.
- **What's wrong:** `# The run folder's name.` appears on two `run_folder: str` fields. It's needed
  only because `run_folder` reads as a path. That's especially true next to `command.RUN_FOLDER`,
  which *is* the run folder's path.
- **Suggested fix:** Rename both fields to `run_folder_name`, and delete both comments.
- **Needs Joe:** no
- **Source:** `command.py:28` and `command.py:80`, `pull_request.transcripts_line`.

### 11. "None keeps no list" is said in four places

- **Where:** `src/software_factory/loop/run.py:88`, `src/software_factory/loop/rounds.py:36`,
  `src/software_factory/loop/rounds.py:121`, `src/software_factory/loop/review_list.py:47`
- **Label:** N7
- **Check:** "When a comment is needed": the comment where the thing is defined. A place that only
  passes the value along doesn't say it again.
- **What's wrong:** `RunContext.review_list` and `keep_reviews` only pass the value along to
  `add_review`, which handles None. Each one still repeats that None keeps no list.
- **Suggested fix:** Keep it on `Services.review_list`, where a caller chooses it, and in
  `add_review`, where None is handled. At `rounds.py:36`, write `# The run folder's list of
  reviews (FR-63).` Delete the second sentence of `keep_reviews`' docstring.
- **Needs Joe:** no
- **Source:** the code.

### 12. `RunRefusedError` lists the requirements that raise it

- **Where:** `src/software_factory/loop/run.py:59`
- **Label:** N7
- **Check:** "These stay out": facts about the rest of the system today, and a copy of text that
  has another home. "What a comment holds": an ID where the code carries it out.
- **What's wrong:** "Raised for FR-26, FR-35, FR-36, FR-37, FR-38 and FR-78." Most of these are
  already cited where they're carried out: `SettingsError` (FR-26) and `check_contract`
  (FR-35 to FR-38). The list goes stale when another refusal is added, such as FR-65 or FR-66,
  which nothing carries out yet. FR-78, the one this file does carry out, isn't cited at the code
  that turns an admission-phase failure into a refusal.
- **Suggested fix:** Delete the line. Above `except (SettingsError, GitHubError, ContractError)`
  at `run.py:127`, add `# Meets FR-78.`
- **Needs Joe:** no
- **Source:** `settings.py:20`, `contract.py:63`, `run.py:113-128`. A grep finds no FR-65 or
  FR-66 in `src/`.

### 13. `RunEndedError` says the issue says why, which isn't always so

- **Where:** `src/software_factory/loop/run.py:66`
- **Label:** F9
- **Check:** Is each claim true?
- **What's wrong:** `"""The run ended without a PR, and the issue says why (FR-13, FR-14)."""`
  `end_run` still hands back a `RunEndedError` when GitHub fails as the run ends. In that case
  `end_without_pr` may never post the comment, since it posts first and can fail there. GitHub
  failing is a failure the code is meant to handle.
- **Suggested fix:** `"""The run ended without a PR (FR-13, FR-14). The message says why, for the
  owner, and what GitHub refused if the issue couldn't be updated."""`
- **Needs Joe:** no
- **Source:** `run.py:177-188`, `github/board.py:160-164`,
  `test_run_ends.py:375` (`test_github_failing_as_the_run_ends_still_ends_the_run`).

### 14. `SETTINGS_FILE`'s comment repeats the code

- **Where:** `src/software_factory/loop/settings.py:15`
- **Label:** F9
- **Check:** "If it were gone, what would the next reader get wrong?"
- **What's wrong:** `# The project's settings file, at the root of its repo.` The name says it's
  the settings file. The value, `"software-factory.toml"` with no folder, is a path from the
  repo's root. Nothing is left for the comment to add.
- **Suggested fix:** Delete.
- **Needs Joe:** no
- **Source:** the code, `settings.py:16` and `settings.py:29`.

### 15. `SettingsError` says the run is refused, but the review command raises it too

- **Where:** `src/software_factory/loop/settings.py:20`
- **Label:** F9
- **Check:** Is each claim true?
- **What's wrong:** "A setting isn't valid, so the run is refused (FR-26)." The review command
  also calls `project_settings` and catches `SettingsError`. There, no run is refused. The review
  command ends without a review (FR-94).
- **Suggested fix:** `"""A setting isn't valid (FR-26, FR-94).` with the second paragraph ("The
  message says why, in words for the owner.") kept as it is.
- **Needs Joe:** no
- **Source:** `review/review.py:16-18`, `review/review.py:39`, `review/review.py:155`.

### 16. `PASSING_MAKEFILE`'s comment repeats the code

- **Where:** `src/software_factory/loop/conftest.py:220`
- **Label:** F9
- **Check:** "If it were gone, what would the next reader get wrong?"
- **What's wrong:** `# A Makefile whose targets each pass, and do nothing.` The name says
  "passing". The value, `setup:` and `check:` each running `@true`, shows that they do nothing.
- **Suggested fix:** Delete.
- **Needs Joe:** no
- **Source:** the code.

### 17. Three quality-reviewer helpers explain their names in docstrings

- **Where:** `src/software_factory/loop/conftest.py:146`, `conftest.py:161`, `conftest.py:172`
- **Label:** N7
- **Check:** "When a comment is needed": a better name.
- **What's wrong:** `reviewer_result`, `reviewer_turn` and `stopped_reviewer_turn` are for the
  quality reviewer only. Their doc reviewer counterpart is `doc_reviewer_turn`. Each docstring
  ("What the quality reviewer hands back…", "The quality reviewer hands back `findings`.", "The
  quality reviewer stops…") exists mostly to say which reviewer the helper is for.
- **Suggested fix:** Rename them to `quality_reviewer_result`, `quality_reviewer_turn` and
  `stopped_quality_reviewer_turn`. Then cut each docstring to what's left: for the last one,
  "It stops, since it couldn't do a step." The other two can go.
- **Needs Joe:** no
- **Source:** `conftest.py:145-217`.

### 18. `test_real_run.py`'s top comment names the roles' model

- **Where:** `src/software_factory/loop/test_real_run.py:5`
- **Label:** N7
- **Check:** "These stay out": facts about the rest of the system today, and a copy of a rule from
  a spec.
- **What's wrong:** "The roles run on Opus, or on the model `FACTORY_TEST_MODEL` names". Which
  model a role runs on is AD-8, set in each role's definition. The test only swaps it when the
  variable is set. If a role's model changes, this line is wrong.
- **Suggested fix:** "Each role runs on its own model, or on the model `FACTORY_TEST_MODEL` names,
  such as Haiku to keep a run cheap."
- **Needs Joe:** no
- **Source:** AD-8, `ReadingQuery.__call__` at `test_real_run.py:72-77`.

### 19. FR-26 markers sit on two of seven cases, and none is above the asserts

- **Where:** `src/software_factory/loop/test_run_refused.py:20`, `test_run_refused.py:22`
- **Label:** N7
- **Check:** `tests.md`, "Each test names the rule it checks": the name goes in a comment right
  above the asserts that check the rule.
- **What's wrong:** `# FR-26.` labels the first two parametrize cases only. The other five cases
  (a wrong type, a negative turn cap, a wrong `check_docs` type, an unknown key, and TOML that
  doesn't parse) check the same rule but look unmarked. The asserts in the test body (the
  `pytest.raises(..., match=reason)` and `assert github.operations == []`) have no marker.
- **Suggested fix:** Delete both comments in the list. Put `# FR-26.` above
  `with pytest.raises(RunRefusedError, match=reason):` in the test body.
- **Needs Joe:** no
- **Source:** FR-26, `tests.md`.

### 20. Two test markers aren't in the form `tests.md` gives

- **Where:** `src/software_factory/loop/test_run_ends.py:48` and
  `src/software_factory/loop/test_run.py:40`
- **Label:** N7
- **Check:** `tests.md`, "Each test names the rule it checks": `# FR-5.` in a comment right above
  the asserts.
- **What's wrong:** `assert_ended_without_pr` has the docstring `"""Meets FR-13 and FR-14."""`.
  "Meets" is how code says it carries out an item. A test names the rule it checks above its
  asserts. In `test_run_with_an_important_finding_each_round`, the docstring "FR-15's scenario:
  the implementer's last answer goes to the PR unreviewed." stands in for a marker. The asserts it
  covers, at lines 70-78, have none. The docstring also paraphrases the scenario instead of only
  citing it.
- **Suggested fix:** In `assert_ended_without_pr`, replace the docstring with `# FR-13, FR-14.`
  above its first assert. In `test_run.py`, delete the docstring and put `# FR-15.` above
  `assert not roles.turns` at line 70.
- **Needs Joe:** no
- **Source:** `tests.md`, FR-15's scenario.

## Tests with no marker

No marker above any of their asserts:

- `src/software_factory/loop/test_command.py:30 test_command_reads_the_repo_issue_and_rounds`
- `src/software_factory/loop/test_command.py:40 test_command_without_rounds_leaves_them_to_the_settings`
- `src/software_factory/loop/test_command.py:44 test_command_refuses_a_repo_that_isnt_owner_and_name`
- `src/software_factory/loop/test_command.py:49 test_factory_home_follows_xdg_data_home`
- `src/software_factory/loop/test_command.py:55 test_factory_home_without_xdg_data_home_is_in_local_share`
- `src/software_factory/loop/test_command.py:94 test_command_says_why_a_run_ended`
- `src/software_factory/loop/test_command.py:107 test_command_prints_the_pr`
- `src/software_factory/loop/test_run_ends.py:74 test_result_that_doesnt_fit_its_schema_ends_the_run` (only the helper's "Meets FR-13 and FR-14")
- `src/software_factory/loop/test_run_ends.py:320 test_work_that_changes_nothing_ends_the_run` (only the helper's "Meets FR-13 and FR-14")
- `src/software_factory/loop/test_run_ends.py:334 test_error_the_workflow_doesnt_handle_ends_the_run` (only the helper's "Meets FR-13 and FR-14")
- `src/software_factory/loop/test_run_ends.py:355 test_reply_that_doesnt_fit_after_the_pr_opens_leaves_the_board`
- `src/software_factory/loop/test_run_ends.py:375 test_github_failing_as_the_run_ends_still_ends_the_run`
- `src/software_factory/loop/test_run.py:175 test_round_with_no_important_finding_is_the_last`
- `src/software_factory/loop/test_run.py:196 test_answer_that_changes_nothing_ends_the_rounds`
- `src/software_factory/loop/test_run.py:250 test_rounds_the_command_sets_win_over_the_project`
- `src/software_factory/loop/test_run_refused.py:31 test_setting_that_isnt_valid_refuses_the_run` (markers only on two parametrize cases, see finding 19)
- `src/software_factory/loop/test_run_refused.py:44 test_fewer_than_1_round_from_the_command_refuses_the_run`
- `src/software_factory/loop/test_run_refused.py:57 test_issue_that_cant_be_read_refuses_the_run`
- `src/software_factory/loop/test_run_refused.py:67 test_settings_file_that_isnt_utf_8_refuses_the_run`
- `src/software_factory/loop/test_run_refused.py:84 test_remote_that_cant_be_cloned_refuses_the_run`
- `src/software_factory/loop/test_run_refused.py:94 test_failed_clone_with_an_error_that_isnt_utf_8_refuses_the_run`
- `src/software_factory/loop/test_settings.py:34 test_rounds_from_the_command_win_over_the_project`

Marked, but the asserts before the first marker have none. I didn't count a lone
`assert not roles.turns` before a marker, except where it's the test's main check:

- `src/software_factory/loop/test_run_ends.py:55 test_role_with_no_result_ends_the_run` (the `assert_ended_without_pr` call; only `TR-8` is marked)
- `src/software_factory/loop/test_run_ends.py:163 test_failed_git_command_ends_the_run` (the first `assert_ended_without_pr` call)
- `src/software_factory/loop/test_run.py:39 test_run_with_an_important_finding_each_round` (lines 70-78, see finding 20)
- `src/software_factory/loop/test_run.py:221 test_runs_the_rounds_and_turn_caps_the_project_sets` (`assert not roles.turns` checks the project's `rounds = 1`)
- `src/software_factory/loop/test_contract.py:129 test_setup_that_runs_past_its_time_limit_fails` (only the `pytest.raises`)

## Counts

- Files read: 19 (every `.py` file in `loop/`, including the empty `__init__.py`).
- Comments checked: about 120. That's line comments, docstrings and test markers. A comment that
  spans several lines counts as one.

## Notes for the curator design

- "A function that passes the value along doesn't say it again" is easy to apply to one change,
  but hard across the code. The same field comment shows up on `Services`, `RunContext` and a
  helper's docstring (findings 6, 10, 11). A curator needs to follow a value through its types to
  find where each fact's one home is. Nothing in the standards says how to pick that home when the
  value is defined on two dataclasses.
- Docstrings that describe order or behavior owned by another file (finding 8) are invisible when
  you read one diff. They show up only when you read the callers and the callees together. A
  curator should read each module with the ones it imports.
- `tests.md` says "Tests already in a repo aren't changed to meet them". `code-comments.md` and
  the brief treat every comment as in scope. It isn't clear whether a curator should report test
  markers in the wrong form (findings 19 and 20) on old tests, or leave them alone.
- `tests.md` doesn't say how to mark asserts that live in a shared helper, such as
  `assert_ended_without_pr`, or how to mark parametrize cases. Both come up here, and the code
  handles them in different ways.
- The script's copy check flagged agent-facing text, such as `FINDINGS_INTRO` against FR-9. A
  curator needs a way to tell a comment from a string an agent reads in a `.py` file, or it will
  spend time on lines that aren't comments.
