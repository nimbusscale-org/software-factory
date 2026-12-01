# Comment review: src/software_factory/github/

Reviewer: a1-github. Snapshot at `dc27bdd`. Spec-ID citations were not checked against the specs
(another agent does that). The doc check script's output had no lines for this folder.

## Findings

### 1. GitHubError's docstring leaves out the errors board.py raises

- **Where:** `src/software_factory/github/api.py:16`
- **Label:** F9
- **Check:** "Is each claim true, and from a source you checked?" (`code-comments.md`, "Checking
  comments").
- **What's wrong:** The docstring says the error means "A request to GitHub failed, or its reply
  doesn't fit its schema (TR-33)." But `read_board` raises it when the board has no Status field
  (`board.py:125`), and `move_issue` raises it when the board lacks a status the config names
  (`board.py:143`). In both cases the request worked and the reply fit its schema. A caller who
  trusts the docstring would expect only network or schema failures.
- **Suggested fix:** "A request to GitHub failed, its reply doesn't fit its schema (TR-33), or
  GitHub doesn't hold what the factory's config needs, such as a board with no Status field. The
  message says why, in words for the owner."
- **Needs Joe:** no
- **Source:** `board.py:124-143`; also `repo_init/command.py:143,153`.

### 2. The GraphQL protocol's docstring lists who implements it

- **Where:** `src/software_factory/github/api.py:25`
- **Label:** N7
- **Check:** "What a comment holds": facts about the rest of the system today stay out.
- **What's wrong:** "`gh_graphql`, or a fake GitHub in tests." This lists the code that implements
  the protocol today. It isn't false: `FakeGitHub`, `FakeBoardOwner` and the helpers in
  `test_api.py` are all fakes. But nothing points back here when a new implementation is added, and
  a reader finds them by searching anyway. I'm only fairly sure this is worth a finding.
- **Suggested fix:** delete the second sentence.
- **Needs Joe:** no
- **Source:** callers of `GraphQL` across `src/`.

### 3. Reply's docstring repeats `alias_generator=to_camel`

- **Where:** `src/software_factory/github/api.py:37-38`
- **Label:** F9
- **Check:** "If it were gone, what would the next reader get wrong?" and "What the code does, at
  the code's own level" stays out.
- **What's wrong:** "Each field is read from the camelCase name GitHub gives it, such as
  `commentEdge` for `comment_edge`." The line right below says `alias_generator=to_camel`, which
  says the same thing. The sentence before it, about strict mode, gives the reason for `strict=True`
  and can stay.
- **Suggested fix:** delete the last sentence.
- **Needs Joe:** no
- **Source:** `api.py:41`.

### 4. read_board's docstring restates AD-18 instead of citing it

- **Where:** `src/software_factory/github/board.py:116-118`
- **Label:** N7
- **Check:** "How it's written": when a spec item holds the reason, cite its ID and don't restate
  it. And "What a comment holds": a copy of text that has another home stays out.
- **What's wrong:** "Every project the factory runs on shares the one board" is AD-18 in other
  words ("One board holds the issues of every project the factory runs on"). If AD-18 changes, this
  copy won't. The rest of the comment holds a real reason: a run doesn't look the board up through
  the repo's links, because a repo can link to any number of boards.
- **Suggested fix:** "The board the factory's config names (AD-18). A run doesn't look for it
  through the repo's links, since a repo can link to any number of boards."
- **Needs Joe:** no
- **Source:** AD-18; commit `70a2fed` ("A run now finds the board by the owner and number in the
  factory's config, not through the repo's linked boards").

### 5. board_setup.py's top comment leaves out the repos' labels

- **Where:** `src/software_factory/github/board_setup.py:1-2`
- **Label:** F9
- **Check:** "Is each claim true?"
- **What's wrong:** The top comment says the command makes "the factory's board, and its owner's
  issue types" match the board file and the config. It also creates, renames and deletes issue
  labels in every repo linked to the board (`board_changes`, line 160-161). Someone who runs
  `uv run set-up-board` from this comment wouldn't expect it to delete labels in other repos.
- **Suggested fix:** "Makes the factory's board, its owner's issue types, and the issue labels of
  each repo linked to the board match the board file and the factory's config."
- **Needs Joe:** no
- **Source:** `board_setup.py:152-162`; TD-30; commit `70a2fed` ("sets the statuses, views and repo
  labels").

### 6. view_changes' docstring says it creates and deletes views, but it only hands back changes

- **Where:** `src/software_factory/github/board_views.py:94`
- **Label:** F9
- **Check:** "Is each claim true?"
- **What's wrong:** "Creates or updates each view in the file, then deletes the board's others."
  The function changes nothing on GitHub. It returns `Change` objects, and `set_up_board` applies
  them only when it isn't in check mode. A caller who believes the docstring would think check mode
  changes the views. The second sentence, on why the deletes come last, is a real reason and stays.
- **Suggested fix:** "The changes that create or update each view in the file, then delete the
  board's other views. The deletes come last, since a board always keeps at least one view."
- **Needs Joe:** no
- **Source:** `board_views.py:91-120`, `board_setup.py:126-129`.

### 7. repo_labels.py uses the bare word "labels", and "task" for the Task issue type

- **Where:** `src/software_factory/github/repo_labels.py:1` and `:14-15`
- **Label:** N7
- **Check:** "How it's written": use the terms the specs define. `project-docs.md`, "Names": never use
  a shared word alone unless it's a term.
- **What's wrong:** The functional spec defines "Issue label" and "Finding label", so "label" alone
  is a shared word. The top comment says "the factory's labels", and line 14 says "The labels GitHub
  adds". Line 15 says `documentation` goes "because a change to docs only is a task". Here "task"
  means the Task issue type in `factory.toml`, but a reader can take it as the plain word. The
  reason itself is real: the notes moved into this code by commit `70a2fed` say "`documentation` is
  dropped because a doc-only change is a task". The comment is also the place FR-52 is carried out,
  so it can cite FR-52 rather than leave the reader to guess why the defaults go. I checked that
  the list matches GitHub's docs: the ten default labels include `accessibility`.
- **Suggested fix:** Line 1: "The changes that give each repo linked to the board the factory's
  issue labels." Lines 14-15: "The issue labels GitHub adds to each new repo, which FR-52 replaces
  with the factory's. `documentation` goes too, since a change to docs only is a Task issue."
- **Needs Joe:** no
- **Source:** F-SEC-1 Terms; FR-52; `factory.toml` `[issue_types.Task]`; the notes removed in
  `70a2fed`; GitHub's "Managing labels" docs page.

### 8. ReviewerFinding's docstring says where its values come from

- **Where:** `src/software_factory/github/pull_request.py:46-47`
- **Label:** N7
- **Check:** "What a comment holds": facts about the rest of the system today stay out. And "If it
  were gone, what would the next reader get wrong?"
- **What's wrong:** "One function for each reviewer turns its result into this shape." This is true
  today (`loop/findings.py`). But it describes other code, and nothing points back here when that
  code changes. Nobody needs it either: if a field is added, the strict type check fails at every
  place that builds a `ReviewerFinding`. The sentence before it, on why each reviewer keeps its own
  result schema (CS-8), is a real reason and stays.
- **Suggested fix:** delete the last sentence.
- **Needs Joe:** no
- **Source:** `loop/findings.py`; CS-10.

### 9. review_comment's docstring restates FR-90's Why instead of citing it

- **Where:** `src/software_factory/github/pull_request.py:273-274`
- **Label:** N7
- **Check:** "How it's written": when a spec item holds the reason, cite its ID alone, and don't
  restate the item.
- **What's wrong:** "It opens with the reviewers, so a reviewer that found nothing still shows it
  reviewed the work." This is FR-90's rule and its Why ("a reviewer that found nothing then still
  shows that it ran"), written out again. The other functions in this file cite their FR items.
- **Suggested fix:** "The comment on the run's PR (FR-89). It opens with the reviewers (FR-90)."
- **Needs Joe:** no
- **Source:** FR-89, FR-90.

## Tests with no marker

- test_api.py:33 test_repo_is_read_from_owner_and_name
- test_api.py:40 test_repo_that_isnt_owner_and_name_is_refused
- test_api.py:52 test_reply_is_read_from_githubs_camel_case_names
- test_api.py:60 test_reply_that_doesnt_fit_its_schema_ends_the_run
- test_api.py:67 test_reply_with_data_of_another_shape_ends_the_run
- test_api.py:74 test_reply_with_no_data_ends_the_run
- test_api.py:92 test_gh_sends_the_query_and_variables
- test_api.py:112 test_gh_that_fails_ends_the_run
- test_api.py:128 test_gh_reply_that_isnt_json_ends_the_run
- test_api.py:137 test_gh_that_isnt_installed_ends_the_run
- test_board.py:33 test_run_start_moves_the_issue_to_in_development
- test_board.py:42 test_moving_an_issue_on_the_board_again_changes_its_status
- test_board.py:53 test_run_that_ends_without_a_pr_says_why_and_needs_the_owner
- test_board.py:65 test_each_moment_has_a_status_in_the_config
- test_board.py:75 test_board_without_the_status_ends_the_run
- test_board.py:84 test_board_with_no_status_field_ends_the_run
- test_board.py:92 test_status_reply_that_doesnt_fit_its_schema_ends_the_run
- test_board_setup.py:202 test_view_with_a_field_the_board_lacks_is_refused
- test_issue.py:20 test_reads_the_issues_title_and_body
- test_issue.py:26 test_issue_reply_that_doesnt_fit_its_schema_ends_the_run
- test_issue.py:33 test_posts_a_comment_on_the_issue
- test_pull_request.py:212 test_comment_lists_the_findings_the_implementer_didnt_get
- test_pull_request.py:244 test_pr_gets_the_review_comment
- test_pull_request.py:251 test_pr_with_no_finding_to_check_is_ready_for_the_owner
- test_pull_request.py:257 test_pr_with_a_finding_to_check_needs_the_owner

## Counts

- Files read: 18 `.py` files (`__init__.py` is empty), plus the six standards files and both specs.
- Comments checked: about 135. That's about 85 in the code and fakes, and about 50 in the tests,
  most of them ID or `Bug:` markers.

## Notes for the curator design

- **Where a quirk's source comes from.** The standards accept only the service's docs or a saved
  response. Several GitHub quirks here are backed only by a commit message saying the author tried
  it on GitHub. One example is `board.py:144`, where commit `b4f448d` says adding the issue again
  "handed back its existing item". The fakes then copy the quirk. A curator needs to know whether a
  commit message's account of a live check counts as a source.
- **Comments that describe other code.** It's hard to tell a useful pointer from a fact about the
  rest of the system. Examples are a protocol that names its implementations, and a field that says
  who reads it (`in_result`: "The run folder's review list keeps it"). The standards give the rule,
  but no line between the two.
- **Restated spec Whys.** A docstring that copies a spec item's Why in other words, like finding 9,
  is only caught by someone who has the specs in their head. The script's copy check needs eight
  identical words. A curator could use a list of every spec Why to compare comments against.
- **Docstrings on functions that build deferred changes.** Finding 6 needed the caller read to see
  that "Creates" was false. When checking code as a whole, a curator should read each function's
  callers, not only its body.
- **Finding the reasons.** Most of the reasons in this folder came from blueprint notes that commit
  `70a2fed` deleted. They only turned up through `git log -S` on the notes file. A curator needs
  that search as a step, since the current blueprints no longer hold them.
