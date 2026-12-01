# Comment review: `src/software_factory/roles/`

Agent: a3-roles. Snapshot at `dc27bdd`. Citation checks (whether an ID says what the code does) were
skipped, as the task asked.

The doc check script flagged two lines in scope. Neither is history:
`definition.py:79` "settled" means a command answered the reviewer's question, and
`quality_reviewer.py:16` "yet" is the set phrase "changes not yet committed" (TD-29).

## Findings

### 1. `ModelUse` says it holds one start's use, but it holds the session's totals

- **Where:** `src/software_factory/roles/agent_list.py:19`
- **Label:** F9
- **Check:** "Is each claim true, and from a source you checked?" (`code-comments.md`, "Checking
  comments").
- **What's wrong:** The docstring says "What one model used in one start or resume of a role". For
  a resume that's false. The comment on `cost_usd` at line 53 says Claude Code gives a resumed
  session's tokens as the session's totals so far, and FR-46 asks for the tokens "its session had
  used ... by the end of that time". So a resume's `ModelUse` includes the start's tokens too. A
  reader who believes the docstring would add up the lines of one session and count the start
  twice. "by its names" is also hard to read: it means the camelCase aliases.
- **Suggested fix:** "What one model had used in the role's session by the end of one start or
  resume (FR-46). Read from the `modelUsage` in Claude Code's result by its camelCase names, and
  that object holds more keys than these. Written to the list, and read back, by the names here."
- **Needs Joe:** no
- **Source:** FR-46; the comment at `agent_list.py:53`; commit 20c22f7 (#133), whose message
  reports the measured Haiku start and resume that showed resume totals include the start.

### 2. The memory reason says notes carry from one run to the next, which the SFE prevents

- **Where:** `src/software_factory/roles/definition.py:27`
- **Label:** F9
- **Check:** "Is each claim true, and from a source you checked?"
- **What's wrong:** "Claude Code's memory would carry notes from one run to the next (TR-22)." This
  was written in #95, when runs shared the owner's machine. Since #116 each run has its own SFE,
  thrown away at the end (AD-12), and `tools/run-sfe.sh` mounts only this run's folder at
  `~/.claude/projects`. Claude Code keeps its memory there, so memory can't reach the next run. The
  reason the setting still matters comes from #95's commit message: memory goes into the system
  prompt. TR-21 and TR-22 list everything a role may read, and memory isn't in either list.
- **Suggested fix:** "Otherwise Claude Code puts its memory in the system prompt, and a role may
  read only what TR-21 or TR-22 lists."
- **Needs Joe:** no
- **Source:** AD-12; TR-21; TR-22 and its Why; `tools/run-sfe.sh:156-161`; commits 33a734f (#95)
  and 4dcb38b (#116).

### 3. `RoleFailedError` says the owner reads its message in the issue's comment

- **Where:** `src/software_factory/roles/run.py:27`
- **Label:** F9
- **Check:** "Is each claim true?" Also "Facts about the rest of the system today" stay out
  (`code-comments.md`, "What a comment holds").
- **What's wrong:** "The message says why, in words for the owner, who reads it in the issue's
  comment." The review command also catches this error (`REVIEW_ENDING_ERRORS` in
  `review/review.py`), and there the reason is printed (FR-64). No issue comment is involved. Where
  the message goes is decided by the callers, not by this class.
- **Suggested fix:** "The message says why, in words for the owner."
- **Needs Joe:** no
- **Source:** FR-14; FR-64; `src/software_factory/review/review.py:35-41`;
  `src/software_factory/loop/run.py:44-50`.

### 4. `test_claude.py` gives a run command that runs tests that fail outside the SFE

- **Where:** `src/software_factory/roles/test_claude.py:1`
- **Label:** F9
- **Check:** "Is each claim true?"
- **What's wrong:** "Run it with `uv run pytest -m claude src`." This was written in #95, before
  the SFE existed. That command runs every test marked `claude` in `src`, not just this one. That
  includes `loop/test_real_run.py`, whose fixture fails any run outside the SFE with "These tests
  run in the SFE. Run them with tools/test-in-sfe.sh." The roles' options also load the factory
  plugin from `/factory/plugin`, a path that exists only in the SFE. The README and
  `tools/test-in-sfe.sh` say tests that call Claude run in an SFE through that script.
- **Suggested fix:** "The test that calls Claude (CS-4). Run it in an SFE with
  `bash tools/test-in-sfe.sh`, which runs every test that calls Claude." The second sentence stays
  as it is.
- **Needs Joe:** no
- **Source:** `tools/test-in-sfe.sh`; `src/software_factory/loop/test_real_run.py:96-99`;
  README.md lines 60-62; commits 33a734f (#95) and 4dcb38b (#116).

### 5. `UNCOMMITTED_CHANGES` names one prompt that must match, but two do

- **Where:** `src/software_factory/roles/quality_reviewer.py:16-17`
- **Label:** F9. I'm not fully sure between F9 and N7. The claim isn't false, but it's
  incomplete in a way that misleads.
- **Check:** "Is each claim true?"
- **What's wrong:** "The prompt names this target where it gives the git command for it, so the
  words have to match." In `quality_reviewer.py`, "the prompt" reads as the quality reviewer's
  prompt. But `doc-reviewer.md:38` holds the same words, and `doc_reviewer.py` uses this
  constant too. A maintainer who changes the constant and follows this comment would update one
  prompt and leave the other wrong. No test checks the git command line in either prompt.
- **Suggested fix:** "Each reviewer's prompt names this target where it gives the git command for
  it, so the words have to match."
- **Needs Joe:** no
- **Source:** `src/software_factory/prompts/quality-reviewer.md:39`;
  `src/software_factory/prompts/doc-reviewer.md:38`; `views.py:37-38`.

### 6. The system prompt comment restates AD-13's reason in other words

- **Where:** `src/software_factory/roles/definition.py:81-82`
- **Label:** N7
- **Check:** "A copy of text that has another home" stays out. "When a spec item holds the reason,
  cite its ID alone" (`code-comments.md`, "How it's written").
- **What's wrong:** "The roles are coding agents, so they keep Claude Code's own guidance on its
  tools." AD-13 already says Claude Code's system prompt is kept for its guidance on Claude Code's
  tools. The comment gives that reason again in different words, and cites nothing.
- **Suggested fix:** "Meets AD-13."
- **Needs Joe:** no
- **Source:** AD-13.

### 7. The `setting_sources` comment copies AD-13's rule, and has drifted from it before

- **Where:** `src/software_factory/roles/definition.py:97-99`
- **Label:** N7
- **Check:** "A copy of text that has another home" stays out. "Don't restate the item, since a
  copy drifts when the item changes."
- **What's wrong:** "...so a role's instructions come only from its prompt, Claude Code's own
  system prompt and the factory plugin (AD-13)" restates AD-13. It already drifted once: #210
  changed AD-13 to allow Claude Code's system prompt, and this comment had to be fixed in the same
  commit. The first part is worth keeping. It tells the reader that `[]` means no settings file and
  no CLAUDE.md.
- **Suggested fix:** "No settings file and no CLAUDE.md, the project's or any other (AD-13)."
- **Needs Joe:** no
- **Source:** AD-13; commit af502ef (#210), which changed this comment to match AD-13.

### 8. `ended` says `stopped_by_workflow` is for a role stopped before it ended

- **Where:** `src/software_factory/roles/agent_list.py:48-49`
- **Label:** F9. This one is minor, and I'm not fully sure readers take "ended" the wrong way.
- **Check:** "Is each claim true?"
- **What's wrong:** The comment says the field is `stopped_by_workflow` "when the workflow stopped
  the role before it ended". In `run.py:78-91`, a role stopped after it sent its result, while the
  SDK was still closing the session, gets its result's subtype instead. That role hadn't ended
  either. The `session_id` comment three lines up draws the line in the right place: "before
  Claude Code sent its result".
- **Suggested fix:** "...or `stopped_by_workflow` when the workflow stopped the role before Claude
  Code sent its result."
- **Needs Joe:** no
- **Source:** `run.py:77-93`; `test_run_stopped.py:57-78`.

### 9. `add_entry` says there's one line for each role

- **Where:** `src/software_factory/roles/agent_list.py:79-80`
- **Label:** F9 (minor)
- **Check:** "Is each claim true?"
- **What's wrong:** "One line for each role as it ends". The list gets a line for each start or
  resume, so a run's implementer has several lines (FR-46, and `test_lists_each_start_and_resume_in_order`).
- **Suggested fix:** "Each start or resume gets its line as it ends, so a run that stops partway
  keeps the lines written before it."
- **Needs Joe:** no
- **Source:** FR-46; `run.py:94-101`; `test_run.py:138-168`.

### 10. A test helper says the implementer reads the messages

- **Where:** `src/software_factory/roles/test_run_stopped.py:42`
- **Label:** F9 (minor)
- **Check:** "Is each claim true?"
- **What's wrong:** "Stops the implementer once it has read every message." "It" can only mean
  the implementer. But the implementer sends the messages. The runner reads them, and
  `HangingQuery.read` is set once the caller has read them (line 24).
- **Suggested fix:** "Stops the implementer once the runner has read every message it sent. Hands
  back its entry."
- **Needs Joe:** no
- **Source:** `test_run_stopped.py:19-54`.

### 11. A comment on a test's commands covers only the first three of them

- **Where:** `src/software_factory/roles/test_doc_reviewer.py:69`
- **Label:** N7
- **Check:** "Put it next to the smallest piece of code it explains" (`code-comments.md`, "Where
  it goes").
- **What's wrong:** "Claude Code runs these read-only commands with no rule that allows them." The
  comment sits at the top of a list of nine commands. It's true only of the first three, `cat`,
  `ls` and `git log`. The rest are commands with shell operators, `git diffx` and `python3 -c`. A
  reader could take all nine for commands Claude Code runs without a rule.
- **Suggested fix:** Keep the comment above the first three. Put the other six below them, with no
  comment, or with "# Commands the rules allow, joined to another by a shell operator, and
  near-misses." above them.
- **Needs Joe:** no
- **Source:** `shell_limit.py:1-7`; `shell_limit.py:22-23`.

## Tests with no marker

These test functions have asserts with no ID or `Bug:` marker above them. They aren't findings.

- `src/software_factory/roles/test_run.py:52 test_hands_back_the_result_and_session`
- `src/software_factory/roles/test_run.py:62 test_success_without_structured_output_aborts_the_job`
- `src/software_factory/roles/test_run.py:67 test_turn_cap_reached_aborts_the_job`
- `src/software_factory/roles/test_run.py:72 test_result_that_doesnt_fit_its_schema_aborts_the_job`
- `src/software_factory/roles/test_run.py:79 test_result_with_a_field_the_schema_lacks_aborts_the_job`
- `src/software_factory/roles/test_run.py:86 test_error_result_aborts_the_job`
- `src/software_factory/roles/test_run.py:95 test_no_result_message_aborts_the_job`
- `src/software_factory/roles/test_run.py:100 test_quality_reviewer_that_stopped_aborts_the_job`
- `src/software_factory/roles/test_run.py:115 test_start_uses_a_new_session_and_resume_the_same_one`
- `src/software_factory/roles/test_run.py:248 test_gives_the_role_its_turn_cap_each_time`
- `src/software_factory/roles/test_run.py:267 test_gives_the_role_its_result_schema`
- `src/software_factory/roles/test_run.py:278 test_api_failure_gives_the_text_claude_code_sent`
- `src/software_factory/roles/test_run.py:287 test_sdk_error_after_a_success_result_aborts_the_job`
- `src/software_factory/roles/test_quality_reviewer.py:24 test_prompt_names_the_review_target_on_its_first_line`
- `src/software_factory/roles/test_quality_reviewer.py:31 test_is_a_different_agent_from_the_implementer`
- `src/software_factory/roles/test_quality_reviewer.py:38 test_has_no_tool_that_edits`
- `src/software_factory/roles/test_quality_reviewer.py:44 test_result_needs_the_dropped_list_even_when_its_empty`
- `src/software_factory/roles/test_quality_reviewer.py:52 test_finding_takes_each_mark`
- `src/software_factory/roles/test_quality_reviewer.py:65 test_finding_refuses_any_other_mark`
- `src/software_factory/roles/test_quality_reviewer.py:77 test_dropped_candidate_takes_only_the_two_reasons`
- `src/software_factory/roles/test_quality_reviewer.py:88 test_refuses_a_prompt_without_one_review_target_placeholder`
- `src/software_factory/roles/test_views.py:13 test_view_file_matches_the_code`
- `src/software_factory/roles/test_views.py:21 test_write_role_views_writes_each_view_file`

Partly marked: `src/software_factory/roles/test_claude.py:48 test_role_starts_and_resumes_with_a_result`.
Its marker (AD-13) covers the assert at line 58 only. The asserts at lines 62 and 67, that a resume
gives the same session and result, have none.

## Counts

- Files read: 14 `.py` files in scope (`__init__.py` is empty), plus the standards, both specs, and
  the sources named above.
- Comments checked: about 130. That counts docstrings, line comments, field comments and test
  markers.

## Notes for the curator design

- The most useful finds were comments that went stale because of a later change somewhere else,
  such as the memory reason and the test run command after the SFE came in (#116). A change review
  can't catch these, since the later change never touched the comment's lines. A curator needs to
  check each claim against what's true today, not against the diff. `git log -L` on the comment
  showed when it was written, which made these quick to spot.
- A comment that says "the prompt" or "the two have to match" needs a grep for every place that
  must match. One such comment named one prompt where two depend on it. A curator should run that
  grep for each comment of this kind.
- `tests.md` says tests already in a repo aren't changed to meet it, so the curator has no clear
  action for unmarked tests. The standards should say whether a curator raises them.
- Comments often hold a citation and a claim together, such as the memory reason with "(TR-22)".
  Splitting "check the ID" from "check the rest" between agents was workable. But the fix for one
  part often changes the other, so the two agents' fixes may collide.
- Test names aren't comments, but they make claims the same way. For example,
  `test_dropped_candidate_takes_only_the_two_reasons` asserts three values. A curator scoped only
  to comments misses this.
