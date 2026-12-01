# Comment review: checked findings

Each finding is checked once against the code and the specs at `dc27bdd`. Verdicts: **holds**,
**partly** (the fix changes), **dropped** (false or not worth a change), **merged** (into another
finding). Bucket: **clear** (one right fix under the standards) or **Joe** (needs his decision).

## a1-github

| # | Where | Verdict | Bucket | Note |
|---|---|---|---|---|
| 1 | `github/api.py:16` | holds | clear | `board.py:125` and `:143` raise it with no failed request. |
| 2 | `github/api.py:25` | holds | clear | Lists today's implementers. |
| 3 | `github/api.py:37` | holds | clear | `alias_generator=to_camel` says it. |
| 4 | `github/board.py:116` | holds | clear | Restates AD-18; keep the repo-links reason. |
| 5 | `github/board_setup.py:1` | holds | clear | `board_changes` also changes each linked repo's labels. |
| 6 | `github/board_views.py:94` | holds | clear | Returns changes; `set_up_board` applies them only without `--check`. |
| 7 | `github/repo_labels.py:1,14` | holds | clear | Bare "labels", and "task" for the Task issue type. |
| 8 | `github/pull_request.py:46` | holds | clear | Describes `loop/findings.py`. |
| 9 | `github/pull_request.py:273` | holds | clear | Restates FR-90 and its Why. The FR-89/FR-90 citations go to a6 to confirm. |

## a4-repo-init-and-top

| # | Where | Verdict | Bucket | Note |
|---|---|---|---|---|
| 1 | `repo_init/conftest.py:29` | holds | clear | The set has no `CreatePullRequest`; `test_init.py:84` adds it by hand. |
| 2 | `repo_init/files.py:68,70` | holds | clear | Text in the Makefile written into each project. Says "before it starts a run"; admission is part of the run, and setup also runs before each review (TR-23). |
| 3 | `repo_init/github.py:100` | holds | clear | The standards' own case: a lookup kept only to refuse a bad input gets a name. |
| 4 | `repo_init/github.py:112` | holds | clear | Rename to `find_open_init_pull_request`. |
| 5 | `repo_init/command.py:62` | holds | clear | A rule with no "so". |
| 6 | `repo_init/command.py:70` | holds | clear | Second sentence repeats the expression below it. |
| 7 | `repo_init/files.py:97` | holds | clear | "the two files the init script writes" reads as all it writes. |
| 8 | `config.py:60,65` | holds | clear | "a run" where the review command uses the settings too. |

Outside the review, for Joe at the end: test data in `repo_init/` still names another project
(`fake_init_github.py:32`, `conftest.py:44`, `test_init.py:138`), which `8bba097` moved other tests
away from.

## a5-git-and-review

| # | Where | Verdict | Bucket | Note |
|---|---|---|---|---|
| 1 | `git/command.py:38` | holds | clear | A clone moving at 500 bytes a second does trip the check. |
| 2 | `git/command.py:43` | holds | clear | AD-7's accepted gap: a role can read the token from the process. |
| 3 | `git/command.py:75`, `git/working_copy.py:24` | holds | clear | Token's meaning in two places. |
| 4 | `git/review_copy.py:19` | holds | clear | Reason from `5303b91`. |
| 5 | `git/review_copy.py:82` | holds | clear | "working copy" is a run's term; the review command passes the PR clone. |
| 6 | `git/pull_request_clone.py:17` | holds | clear | Quirk belongs above the fetch. |
| 7 | `git/pull_request_clone.py:56` | holds | clear | Restates TR-25. |
| 8 | `git/working_copy.py:21` | holds | clear | "which each run clones"; the review command does too. |
| 9 | `git/working_copy.py:40` | holds | Joe | Why a run branch is named by time, not a count. |
| 10 | `git/working_copy.py:51` | holds | clear | History of the kept clone. |
| 11 | `review/pull_request.py:8` | holds | clear | `issue_body` uses `totalCount`; `first: 1` would do. |
| 12 | `review/review.py:34` | holds | clear | FR-64, FR-94 and FR-95 checked. |
| 13 | `review/review.py:149` | holds | clear | Copies `run_reviewers`'s docstring. |
| 14 | `review/review.py:153` | holds | Joe | Why the review command reads settings from the merge base; maybe a spec item. |
| 15 | `review/review.py:161` | holds | clear | Name the `1`. |
| 16 | `review/test_review.py:61` | holds | clear | "Pushes ... a fake GitHub". |

## a3-roles

| # | Where | Verdict | Bucket | Note |
|---|---|---|---|---|
| 1 | `roles/agent_list.py:19` | holds | clear | A resume's use is the session's total so far (FR-46). |
| 2 | `roles/definition.py:27` | holds | clear | Memory can't reach the next run: the SFE mounts only this run's folder (`run-sfe.sh:155`). Check the new reason against `33a734f` when fixing. |
| 3 | `roles/run.py:27` | holds | clear | The review command prints it; no issue comment. |
| 4 | `roles/test_claude.py:1` | holds | clear | `uv run pytest -m claude src` also runs `test_real_run.py`, which fails outside the SFE. |
| 5 | `roles/quality_reviewer.py:16` | holds | clear | `doc-reviewer.md:38` holds the same words. |
| 6 | `roles/definition.py:81` | holds | clear | Restates AD-13. |
| 7 | `roles/definition.py:97` | holds | clear | Copies AD-13's rule; already drifted once. |
| 8 | `roles/agent_list.py:48` | holds | clear | Minor. |
| 9 | `roles/agent_list.py:79` | holds | clear | A line per start or resume. |
| 10 | `roles/test_run_stopped.py:42` | holds | clear | Minor. |
| 11 | `roles/test_doc_reviewer.py:69` | holds | clear | Comment covers three of nine commands. |

## a2-loop

| # | Where | Verdict | Bucket | Note |
|---|---|---|---|---|
| 1 | `loop/contract.py:29` | holds | clear | The reason belongs on `LEFT_OUT`. |
| 2 | `loop/contract.py:97` | holds | clear | Rename to `time_limit_seconds`. |
| 3 | `loop/messages.py:36` | holds | clear | "task issue" where TR-26 says the issue the PR closes. |
| 4 | `loop/messages.py:68` | holds | clear | "declined" isn't a mark. |
| 5 | `loop/reviewers.py:43` | holds | clear | |
| 6 | `loop/reviewers.py:49` | holds | clear | The rule lives in `settings.py`. |
| 7 | `loop/reviewers.py:94` | holds | clear | Copies output a test checks. |
| 8 | `loop/rounds.py:101` and pointers | holds | clear | Docstring describes `REVIEWERS` and `findings.py`. Check the IDs in the suggested fix with a6. |
| 9 | `loop/review_list.py:46` | holds | clear | `keep` runs once all reviewers end or one aborts, not as each ends. |
| 10 | `loop/run.py:86`, `loop/rounds.py:34` | holds | clear | Rename to `run_folder_name`. |
| 11 | `loop/run.py:88` and three more | holds | clear | "None keeps no list" in four places. |
| 12 | `loop/run.py:59` | holds | clear | Lists callers' IDs; cite FR-78 where it's carried out. |
| 13 | `loop/run.py:66` | holds | clear | `end_run` hands back the error even when the comment failed. |
| 14 | `loop/settings.py:15` | holds | clear | |
| 15 | `loop/settings.py:20` | holds | clear | The review command raises it too (FR-94). Same as a4#8. |
| 16 | `loop/conftest.py:220` | holds | clear | |
| 17 | `loop/conftest.py:146,161,172` | holds | clear | Rename to say quality reviewer. |
| 18 | `loop/test_real_run.py:5` | holds | clear | Names the roles' model (AD-8). |
| 19 | `loop/test_run_refused.py:20,22` | holds | Joe | Marker in the wrong place on an older test. Waits on the older-tests question. |
| 20 | `loop/test_run_ends.py:48`, `loop/test_run.py:40` | holds | Joe | Marker in the wrong form on older tests. Waits on the older-tests question. |

## Question for Joe from several agents: older tests

`tests.md` says "Tests already in a repo aren't changed to meet them." a2, a3 and a5 each asked
whether the audit should fix an older test's marker that's in the wrong place or form, or add a
missing one. A marker that names the wrong item is false, so it's F9 either way.

## a6-citations

| # | Where | Verdict | Bucket | Note |
|---|---|---|---|---|
| 1 | `loop/settings.py:20`, `config.py:62,65` | merged | clear | Into a2#15 and a4#8. Use a6's text: cite FR-26 and FR-94. |
| 2 | `loop/run.py:66` | merged | clear | Into a2#13. FR-13/FR-14 are cited in `end_without_pr`. |
| 3 | `loop/run.py:57` | merged | clear | Into a2#12. Adds `# Meets FR-77.` on `LISTED_FILES` and the `except` in `run_in`. |
| 4 | `roles/run.py:46,57` | holds | clear | `start`/`resume` are shared; TR-6 and TD-3 belong at the callers. |
| 5 | `loop/reviewers.py:49` | merged | clear | Into a2#6. |
| 6 | `roles/definition.py:27,107` | merged | clear | Into a3#2. Cite TR-21 and TR-22. |
| 7 | `roles/definition.py:79` | holds | clear | FR-40 is about when steps are written, not what's in them. |
| 8 | `github/pull_request.py:271` | merged | clear | Into a1#9. Also `# Meets FR-90.` at `review/review.py:124`. |
| 9 | `github/board.py:116` | merged | clear | Into a1#4. |
| 10 | `loop/rounds.py:25` | holds | clear | Cite TR-35. |
| 11 | `github/pull_request.py:69` | holds | clear | Copies TD-12's example. |
| 12 | `git/pull_request_clone.py:56` | merged | clear | Into a5#7. |
| 13 | `loop/command.py:1` | holds | clear | "implementation loop" isn't a spec term. |
| 14 | `loop/test_run.py:117` | holds | clear | The assert checks FR-16. |
| 15 | `loop/test_run.py:121` | holds | clear | Line 125 checks FR-28. |
| 16 | `loop/test_contract.py:32` | holds | clear | The assert checks FR-77. |
| 17 | `loop/test_contract.py:135` | holds | clear | Time limit is FR-79. |
| 18 | `loop/test_run_refused.py:20` | merged | Joe | Into a2#19. Waits on the older-tests question. |
| 19 | `loop/test_run_ends.py:224,270` | holds | Joe | Adds FR-86 to a marker. Waits on the older-tests question. |
| 20 | `loop/test_run_ends.py:181` | holds | Joe | No item says the comment reports a failed push. |
| 21 | `loop/test_run_ends.py:48`, `loop/test_run.py:40` | merged | Joe | Into a2#20. |
| 22 | `loop/test_run_reviewers.py:76,89` | holds | clear | Line 80: FR-23. Line 105: FR-90. |
| 23 | `repo_init/test_init.py:158` | holds | clear | Lines 160-164 check FR-56. |
| 24 | `repo_init/test_init.py:191` | partly | clear | FR-58 is its own item, not TR-37's Why. The fix, TR-37 and FR-98, still fits better. |
| 25 | `git/test_command.py:93` | holds | Joe | AD-7 doesn't say the workflow's git logs in. |
| 26 | `github/test_board_setup.py:136,148,307` | holds | Joe for 136/148 | `:307` gets AD-17. The other two test rules whose home is a code comment. |
| 27 | `loop/test_real_run.py:157,161,188` | holds | Joe | Loose fits on older tests. Waits on the older-tests question. |
| 28 | `test_run_sfe.py:166,138` | holds | Joe | Missing IDs in markers. Waits on the older-tests question. TD-24/TD-25 meet FR-92, so FR-92 may be the better marker. |
| 29 | `run.py:88`, `rounds.py:36`, `review.py:67` | merged | clear | Into a2#11; adds `review/review.py:67`. |
| 30 | four `run_folder` fields | merged | clear | Into a2#10; adds `review.py:65` and `pull_request.py:80`. |
| 31 | `github/pull_request.py:83,87` | holds | clear | Copies `Kept`'s comments. |
| 32 | `repo_init/command.py:183` | holds | clear | |
| 33 | `github/pull_request.py:156` | holds | clear | FR-76 cited twice. |
| 34 | `loop/command.py:72`, `review/command.py:51` | holds | clear | Same comment above the same call; share the function. |

## Totals

102 findings from six agents. All hold, one partly. 13 merged as repeats, which leaves 89.

The list for Joe, in the order to bring them:

1. Older tests: does the audit fix a marker that's in the wrong place or form, or add a missing
   ID? (a2#19, a2#20, a6#19, a6#27, a6#28; also the agents' lists of tests with no marker.)
2. a6#20: a failed push of the run branch. Does FR-14 cover the comment saying so, or is an item
   missing?
3. a6#25: what the test of git sending the token should name.
4. a6#26: what a test's marker names when the rule's home is a code comment.
5. a5#9: why a run branch is named by time, not a count.
6. a5#14: why the review command reads settings from the merge base, and whether a spec item
   should say so.

After those: test data in `repo_init/` still names another project (from a4).
