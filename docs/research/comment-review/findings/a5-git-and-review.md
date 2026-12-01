# Comment review: git and review

Scope: every `.py` file in `src/software_factory/git/` and `src/software_factory/review/`, at
`dc27bdd`. Line numbers are the snapshot's. Spec-ID citations were not checked against their items,
as the task asked.

## Findings

### 1. The stall check's last sentence overclaims

- **Where:** `src/software_factory/git/command.py:38-40`
- **Label:** F9
- **Check:** Is each claim true? ("Where a claim comes from", `code-comments.md`.)
- **What's wrong:** "A slow clone that's still moving never trips them." A clone that moves at
  500 bytes a second for 60 seconds is still moving, and it does trip them. The sentence before it
  already says where the line is: "it gives up once a transfer stays under 1000 bytes a second for
  60 seconds".
- **Suggested fix:** delete the last sentence.
- **Needs Joe:** no
- **Source:** git's `http.lowSpeedLimit` and `http.lowSpeedTime`, as the code sets them; the test
  `test_git_gives_up_on_a_silent_server`.

### 2. "Any other file a role can read" is stronger than AD-7's accepted gap allows

- **Where:** `src/software_factory/git/command.py:43-44`
- **Label:** F9 (I'm not fully sure; it hangs on whether `/proc/<pid>/environ` counts as a file)
- **Check:** Is each claim true?
- **What's wrong:** "so it's never in git's config or any other file a role can read (AD-7)". The
  token is in the git process's environment. Roles run as the same user as the workflow, so a role
  can read it from `/proc/<pid>/environ` while git runs. AD-7's accepted gap says exactly this for
  the workflow's own process. An agent that trusts the comment could think the token is out of a
  role's reach.
- **Suggested fix:** "The GitHub token reaches git only in this variable, set for the one command
  that needs it, so it's never written to git's config or to any file on disk (AD-7)."
- **Needs Joe:** no
- **Source:** AD-7 and its accepted gap; the code in `git()`.

### 3. The token's meaning is written twice

- **Where:** `src/software_factory/git/command.py:75` and
  `src/software_factory/git/working_copy.py:24-25`
- **Label:** N7
- **Check:** "A copy of text that has another home" and "The comment where the thing is defined"
  (`code-comments.md`).
- **What's wrong:** `git()`'s docstring says "`token` is the token git sends when the remote asks
  for one." `Remote.token` says "The token git sends when the remote asks for one, or None when it
  asks for none." `Remote` only passes the value on to `git()`, so the meaning has one home, in
  `git()`. The second copy drifts if `git()` changes.
- **Suggested fix:** keep `git()`'s docstring. Make `Remote.token`'s comment "None when the remote
  needs no token. Out of the repr, so an error that prints the remote doesn't print it."
- **Needs Joe:** no
- **Source:** the two comments, and how `pull_request_clone`, `working_copy` and `push` pass
  `remote.token` to `git()`.

### 4. The base commit's last sentence can't be decoded

- **Where:** `src/software_factory/git/review_copy.py:19-20`
- **Label:** N7
- **Check:** "A comment a reader can't make sense of goes, even when part of it is true"
  (`code-comments.md`).
- **What's wrong:** "The author is set through these variables, since they win over git config,
  and git sets them for its hooks." The reader has to guess why "git sets them for its hooks"
  matters. The reason, from the commit that added it, is that when this code runs inside a git
  hook, such as the tests in the factory's pre-commit hook, those variables already hold the outer
  commit's author. Set through config, the base commit would then take the owner's name.
- **Suggested fix:** "The author is set through these variables, not git config. Git sets them for
  the hooks it runs, and they win over config, so code run from a hook would otherwise commit as
  the hook's author."
- **Needs Joe:** no
- **Source:** commit `5303b91`'s message ("Git sets those for its hooks, and they win over config,
  so the owner's name showed up as the author").

### 5. "The working copy's own index" names the wrong thing for the review command

- **Where:** `src/software_factory/git/review_copy.py:82`
- **Label:** N7
- **Check:** "Use the code's names, and the terms the specs define" (`code-comments.md`).
- **What's wrong:** "A separate index, so the working copy's own index stays as it is." The
  function writes from `repo`, which is the working copy in a run but the PR clone in the review
  command. "Working copy" is a term (T-SEC-1) for a run's checkout only.
- **Suggested fix:** "A separate index, so `repo`'s own index stays as it is."
- **Needs Joe:** no
- **Source:** T-SEC-1's "Working copy"; `review_copy()`'s callers in `loop/` and
  `review/review.py` via `pull_request_clone`.

### 6. The GitHub quirk sits on the wrong line

- **Where:** `src/software_factory/git/pull_request_clone.py:17-18`
- **Label:** N7
- **Check:** "Put it next to the smallest piece of code it explains" (`code-comments.md`).
- **What's wrong:** "GitHub keeps every PR's head at refs/pull/<number>/head, also for a PR from a
  fork, whose branch isn't in the repo." This explains the `refs/pull/{number}/head` in the fetch
  at line 49. It sits on `HEAD_REF`, which is the clone's own local ref and has nothing to do with
  GitHub's layout.
- **Suggested fix:** move the second sentence to just above the `fetch` call. Keep "Where the
  clone keeps the PR's head." on `HEAD_REF`.
- **Needs Joe:** no
- **Source:** the code.

### 7. The merge-base comment restates TR-25

- **Where:** `src/software_factory/git/pull_request_clone.py:56-57`
- **Label:** N7
- **Check:** "When a spec item holds the reason, cite its ID alone ... Don't restate the item"
  (`code-comments.md`).
- **What's wrong:** "Meets TR-25. Where the head branched off, so changes made on the base branch
  since then aren't in the review diff." TR-25 already says the review diff is the PR's changes
  since its head branched off its base branch. The second sentence is a copy that drifts if TR-25
  changes.
- **Suggested fix:** "# Meets TR-25."
- **Needs Joe:** no
- **Source:** TR-25.

### 8. `Remote`'s docstring says who uses it

- **Where:** `src/software_factory/git/working_copy.py:21`
- **Label:** N7
- **Check:** "Facts about the rest of the system today" stay out (`code-comments.md`).
- **What's wrong:** "The project's repo on GitHub, which each run clones." The review command
  clones it too, through `pull_request_clone`. Who clones it is a fact about callers, and it's
  already incomplete.
- **Suggested fix:** "The project's repo on GitHub."
- **Needs Joe:** no
- **Source:** `pull_request_clone.py` and `review/review.py`.

### 9. No source for why the run branch is named by time

- **Where:** `src/software_factory/git/working_copy.py:40-41`
- **Label:** V2 (unsure: the reason may be obvious enough that it needs no source)
- **Check:** "A reason comes from where the choice was made" (`code-comments.md`).
- **What's wrong:** "A time, not a count of earlier runs, so naming a branch needs no lookup of the
  branches already there." The retired blueprint `implementation-loop.md` sets the name format, and
  commit `5303b91` says Joe chose a name "named for the issue and the time the run started". Neither
  gives this reason. Nothing I found says whether a count was ever considered.
- **Suggested fix:** keep the comment if Joe confirms the reason. Otherwise delete it.
- **Needs Joe:** yes. Is "no lookup of the existing branches" the reason the run branch is named by
  its start time rather than a count of runs?
- **Source:** `docs/blueprints/implementation-loop.md` step 3; commit `5303b91`.

### 10. `working_copy`'s second docstring line repeats the first

- **Where:** `src/software_factory/git/working_copy.py:51`
- **Label:** F9
- **Check:** "If it were gone, what would the next reader get wrong?" (`code-comments.md`).
- **What's wrong:** "Each run clones the remote afresh, and keeps nothing from an earlier run." The
  first line already says the function clones the remote at `path`. The second adds nothing a
  caller or a maintainer needs. It reads as a contrast with the clone the workflow used to keep
  between runs, which commit `4dcb38b` replaced. AD-12 already throws the SFE away after each run.
- **Suggested fix:** delete the second line.
- **Needs Joe:** no
- **Source:** commit `4dcb38b`; AD-12; `running-on-a-project.md` ("It keeps no clone from one run
  to the next").

### 11. The reason for `first: 2` doesn't explain the 2

- **Where:** `src/software_factory/review/pull_request.py:8`
- **Label:** F9 (I'm not fully sure; it's a weak claim)
- **Check:** Is each claim true?
- **What's wrong:** "Two closing issues at most, since TR-26 only needs to know whether there's
  one." `issue_body()` uses `totalCount`, which gives the full count whatever `first` is. So 1 node
  would do. The comment suggests the second node is how the code tells one from more than one,
  which it isn't.
- **Suggested fix:** change the query to `first: 1`, and make the comment "Only the first closing
  issue's body, since TR-26 uses it only when `totalCount` is 1." Or keep `first: 2` and delete the
  comment.
- **Needs Joe:** no
- **Source:** `PullRequestToReview.issue_body()` in the same file; GitHub's GraphQL connections,
  whose `totalCount` is the full count.

### 12. `REVIEW_ENDING_ERRORS`'s comment repeats its name

- **Where:** `src/software_factory/review/review.py:34`
- **Label:** F9
- **Check:** "What the code does, at the code's own level" stays out (`code-comments.md`).
- **What's wrong:** "The errors that end the review command with a reason for the owner." The name
  and the `except` at line 121 already say this. What the comment could say and doesn't is which
  requirements this list carries out.
- **Suggested fix:** "# Meets FR-64, FR-94 and FR-95." (I checked that those items say the review
  command ends without a review on a bad setting or an aborted job, and says why.) Or delete.
- **Needs Joe:** no
- **Source:** FR-64, FR-94, FR-95; the `except` in `review_pull_request`.

### 13. `review_clone`'s docstring copies `run_reviewers`'s

- **Where:** `src/software_factory/review/review.py:149`
- **Label:** N7
- **Check:** "A copy of text that has another home" (`code-comments.md`).
- **What's wrong:** "Runs every reviewer on the PR's review diff, each in a review copy of its own."
  `run_reviewers` in `loop/reviewers.py` says nearly the same words, with TD-23. Each reviewer
  getting its own review copy happens there, not here.
- **Suggested fix:** "Reviews the PR's review diff with every reviewer, keeps each review in the
  review list, and hands back the reviews' findings."
- **Needs Joe:** no
- **Source:** `loop/reviewers.py:108`.

### 14. No source for reading the settings from the base

- **Where:** `src/software_factory/review/review.py:153-154`
- **Label:** V2
- **Check:** "A reason comes from where the choice was made" (`code-comments.md`).
- **What's wrong:** "From where the head branched off, so the PR's own changes don't set how it's
  reviewed." The reason sounds right: a PR can't raise its own turn caps. But issue #117, PR #143's
  description and commit `321913b` don't give it. No spec item says which commit the review command
  reads the settings from. A PR that changes its settings file is reviewed with the old settings,
  which the PR's author could notice.
- **Suggested fix:** keep it if Joe confirms the reason. Consider a spec item for which commit the
  settings come from.
- **Needs Joe:** yes. Is "the PR's own changes don't set how it's reviewed" why the review command
  reads the settings from the merge base, and should a spec item say so?
- **Source:** issue #117; PR #143; commit `321913b`; FR-94 (silent on which commit).

### 15. The TD-12 comment is far from the `1` it explains

- **Where:** `src/software_factory/review/review.py:161-162`
- **Label:** N7
- **Check:** "Put it next to the smallest piece of code it explains" and "A better name"
  (`code-comments.md`).
- **What's wrong:** "The IDs of a run's first round, so the comment and the printed findings name
  each finding the way a run's would (TD-12)." It explains the bare `1` passed to `keep_reviews`
  on line 166. It sits above the whole `run_reviewers` call instead, so a reader has to work out
  which argument it's about.
- **Suggested fix:** pass the number by name, as in
  `keep_reviews(services.review_list, round_number=1, reviews=reviews)` or a `FIRST_ROUND`
  constant, and put the comment right above that line.
- **Needs Joe:** no
- **Source:** `keep_reviews` in `loop/rounds.py`, which numbers the findings from its
  `round_number`.

### 16. A test helper's docstring reads as if it pushes a fake GitHub

- **Where:** `src/software_factory/review/test_review.py:61`
- **Label:** N7
- **Check:** "Use plain words and full sentences" (`code-comments.md`).
- **What's wrong:** "Pushes a PR's head that adds TILES.md, and a fake GitHub that holds the PR."
  Read as written, the function pushes a fake GitHub. It returns one.
- **Suggested fix:** "Pushes a PR's head that adds TILES.md, and hands back a fake GitHub that
  holds the PR."
- **Needs Joe:** no
- **Source:** the function.

## Tests with no marker

- `src/software_factory/git/test_command.py:14 test_git_works_in_cwd_when_git_dir_points_elsewhere`
- `src/software_factory/git/test_command.py:26 test_git_never_waits_for_a_username`
- `src/software_factory/git/test_command.py:32 test_git_gives_up_on_a_silent_server`
- `src/software_factory/git/test_working_copy.py:53 test_run_branch_name_holds_the_start_time_in_utc`

One more, partly: `src/software_factory/git/test_review_copy.py:61`
`test_review_copy_holds_the_review_diff_as_changes_not_yet_committed` has a marker for its
`check_review_copy` call. Its asserts on lines 78-79 (the review copy is removed, and the working
copy's own index is untouched) check other rules and have no marker of their own.

## Counts

- Files read: 13 (11 with code, plus 2 empty `__init__.py`).
- Comments checked: about 80, counting docstrings, field comments and test markers.

## Notes for the curator design

- Code used by both a run and the review command keeps comments in a run's terms ("each run
  clones", "the working copy's own index"). A per-change review doesn't see those go wrong when the
  code is later shared. A curator needs to know every caller of a function.
- Copies between two comments (findings 3 and 13) only show up when you read the code as a whole.
  The doc check script looks only for copies between a spec and other text, not between two
  comments.
- Most reasons' sources were in squashed commit messages (such as `5303b91`), not in issues or
  specs. A curator needs `git blame` and the commit messages, and will still find reasons with no
  source.
- `tests.md` says older tests aren't changed to meet it, but also that each group of asserts gets
  its own marker. It isn't clear whether a curator should report an older test's missing marker.
- "Put it next to the smallest piece of code it explains" is hard to follow when that code is
  inside a string, such as a GraphQL query (finding 11).
