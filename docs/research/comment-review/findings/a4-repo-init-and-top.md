# Findings: a4-repo-init-and-top

Scope: every `.py` file in `src/software_factory/repo_init/`, and the `.py` files directly in
`src/software_factory/`, in the snapshot at `dc27bdd`. I skipped the check of whether a cited ID
says what the code does, or what the asserts under a test marker check.

## Findings

### 1. REPO_WRITES says it holds the PR request, and it doesn't

- **Where:** `src/software_factory/repo_init/conftest.py:29`
- **Label:** F9
- **Check:** "Is each claim true, and from a source you checked?" (`code-comments.md`, "Where a
  claim comes from").
- **What's wrong:** The comment says `# Every request that changes the repo on GitHub, or opens the
  PR.` The set below it is `{"LinkRepo", "CreateLabel", "UpdateLabel", "DeleteLabel"}`. It has no
  `CreatePullRequest`. The one test that uses it adds that request by hand:
  `READS | REPO_WRITES | {"CreatePullRequest"}` (`test_init.py:84`). So "or opens the PR" is false.
  It has been false since the line was written in `0c5c807`.
- **Suggested fix:** Delete the comment. The set's four names say what it holds. If a comment is
  wanted, write `# Every request that changes the repo on GitHub. Opening the PR isn't one.`
- **Needs Joe:** no
- **Source:** the set itself; `test_init.py:84`; `git log -S` on the comment (`0c5c807`).

### 2. The new Makefile's comment says when the factory runs the targets, and gets it wrong

- **Where:** `src/software_factory/repo_init/files.py:70` (the comment inside `NEW_MAKEFILE`, which
  becomes a comment in each project's `Makefile`). The same wording is at `files.py:68`.
- **Label:** F9
- **Check:** "Is each claim true?" and "Use the code's names, and the terms the specs define"
  (`code-comments.md`, "How it's written").
- **What's wrong:** It says `The targets the software factory runs before it starts a run on this
  repo.` Two parts of that are wrong. First, the factory runs both targets in the admission phase,
  and the Run term says the admission phase is part of the run. So they run after the run starts,
  not before. Second, the factory also runs `make setup` before each review, in the quality
  reviewer's review copy (TR-23, and `loop/reviewers.py:64`). A project reader would think setup
  runs once per run. The comment above the constant, at line 68, has the smaller version of the
  first problem: "so a run can start". A refused run has still started.
  I'm fairly sure of this one. I counted text in a generated file as a comment, since it lands in
  the project's repo as one.
- **Suggested fix:** Line 70 to 72: `# The targets the software factory runs on this repo. When a
  run starts, setup builds the project's environment and check runs the project's checks. setup
  also runs before each review. Each does nothing until the project gives it commands.` Line 68:
  `They pass, so the factory doesn't refuse a run (FR-36, FR-37).`
- **Needs Joe:** no
- **Source:** F-SEC-1 term Run; FR-36; FR-37; TR-23; `project-contract.md`, "The Makefile";
  `loop/contract.py:71`; `loop/reviewers.py:64`.

### 3. A lookup whose result is thrown away is explained by a comment, where a name is the standards' fix

- **Where:** `src/software_factory/repo_init/github.py:100`
- **Label:** N7
- **Check:** "Most of what a comment could say has a better home": "A name also fixes a call that
  looks like dead code, such as a lookup whose result is thrown away because it's only there to
  refuse a bad input." (`code-comments.md`, "When a comment is needed").
- **What's wrong:** `read_repo` calls `base_branch(reply.repository)` and drops the result. The
  comment `# Checked first, so a repo the script can't open a PR on is refused before any change.`
  is there to say the call is a check. That's the exact case the standard names. The second half
  of the comment, that the check comes before any change, is a real reason and can stay.
- **Suggested fix:** Pull the check out of `base_branch` into a function named for it, such as
  `refuse_repo_with_no_commits(found)`, and call it from both `read_repo` and `base_branch`. Then
  the comment shrinks to `# Before any change, so a repo the init script can't open a PR on is
  refused with nothing changed.`
- **Needs Joe:** no
- **Source:** `code-comments.md`; the code of `read_repo` and `base_branch`;
  `test_repo_with_no_commits_is_refused_before_any_change`.

### 4. `open_init_pull_request` reads as "open a PR", and its docstring is there to undo that

- **Where:** `src/software_factory/repo_init/github.py:112-113`
- **Label:** N7
- **Check:** "A better name" is the first home for what a comment could say (`code-comments.md`,
  "When a comment is needed").
- **What's wrong:** The function finds the init script's open PR. Its name starts with the verb
  "open", and the function after it, `open_pull_request`, does open one. The docstring `"""The init
  script's PR, when one is open."""` is what tells a caller it's a lookup. A name can carry that.
- **Suggested fix:** Rename it `find_open_init_pull_request`, and delete the docstring. The return
  type already says it can be None.
- **Needs Joe:** no
- **Source:** the code of `open_init_pull_request` and `open_pull_request`.

### 5. init_repo's docstring states an order rule without its reason

- **Where:** `src/software_factory/repo_init/command.py:62`
- **Label:** N7
- **Check:** "What a comment holds": a reason, "when a reader would otherwise change it". "Join a
  reason to what it explains with 'so', 'because' or 'otherwise'." (`code-comments.md`).
- **What's wrong:** `It finds every difference before it changes anything.` gives a rule, but not
  why. A maintainer could start applying GitHub changes as it finds them, and not know what that
  breaks. Two things depend on it. The check mode returns before any change. And a repo the
  script can't set up, such as one with settings that aren't UTF-8, is refused with nothing
  changed. Two tests fail without it.
- **Suggested fix:** `It finds every difference before it changes anything, so the check mode and
  a repo it can't set up both leave the repo as it was.`
- **Needs Joe:** no
- **Source:** `test_repo_with_no_commits_is_refused_before_any_change` and
  `test_settings_that_arent_utf_8_stop_the_script_with_a_reason` in `test_init.py`.

### 6. The branch comment's second sentence repeats the line below it

- **Where:** `src/software_factory/repo_init/command.py:70-71`
- **Label:** F9
- **Check:** "If it were gone, what would the next reader get wrong?" and "What the code does, at
  the code's own level" stays out (`code-comments.md`).
- **What's wrong:** The comment's first sentence gives the reason for a new branch per PR. Its
  second sentence, `While one of its PRs is open, it adds its commits to that PR's branch.`,
  says what the expression right below it says:
  `init_branch_name(...) if open_one is None else open_one.head_ref_name`. It has no reason of its
  own. The reason for reusing the open PR's branch is already on `INIT_BRANCH_PREFIX` in
  `github.py:21`. The commit that wrote this (`af502ef`) says the second part came from TD-21 with
  no Why.
- **Suggested fix:** Delete the second sentence. Keep `# A new branch for each of the init
  script's PRs, so nothing is ever overwritten and it never force pushes, which isn't good
  practice.`
- **Needs Joe:** no
- **Source:** the code below the comment; `github.py:21-23`; TD-21's text at `af502ef^`.

### 7. file_changes' docstring says the init script writes two files

- **Where:** `src/software_factory/repo_init/files.py:97-99`
- **Label:** N7
- **Check:** "Use plain words and full sentences" so a reader can make sense of it
  (`code-comments.md`, "How it's written", and "A comment a reader can't make sense of goes").
- **What's wrong:** `apart from the two files the init script writes` reads as if the init script
  writes only two files. It also writes the specs and the `Makefile`. What's meant is the two files
  it changes even when the repo already has them. Nothing in it is false, but a caller can read it
  wrong.
- **Suggested fix:** `A file the repo already has is left as it is (FR-56), apart from two. The
  settings file gets the factory plugin's entries, and the GitHub Actions workflow is replaced
  whole when it differs.`
- **Needs Joe:** no
- **Source:** `file_changes`, `settings_change` and `workflow_change` in `files.py`.

### 8. Settings comments say "a run", but the review command uses the settings too

- **Where:** `src/software_factory/config.py:60` and `config.py:65-66`
- **Label:** N7
- **Check:** "Use the code's names, and the terms the specs define" (`code-comments.md`).
- **What's wrong:** The docstring says `The settings a run uses.` The field comment says `It's here
  so a run checks it, and doesn't refuse a project that sets it`. Under the Run term, the review
  command isn't a run. But `review/review.py:155` reads the same `Settings` through
  `project_settings`, and FR-94 ends the review command on a setting that isn't valid. A
  maintainer adding a field could forget the review command. I'm not fully sure this is worth a
  change, since neither comment says "only".
- **Suggested fix:** Line 60: `The settings a run and the review command use. A project can set
  each one in its settings file.` Line 65-66: `The doc check script reads it from the settings
  file itself. It's here so the factory checks it, and doesn't refuse a project that sets it
  (TR-14, FR-26, FR-94).`
- **Needs Joe:** no
- **Source:** F-SEC-1 terms Run and Review command; FR-94; `loop/settings.py`;
  `review/review.py:155`.

## Tests with no marker

- `src/software_factory/test_config.py:14 test_config_without_every_status_is_refused`

## Counts

- Files read: 14. That's 9 in `repo_init/` and 5 directly in `src/software_factory/`. Each
  folder's `__init__.py` is empty.
- Comments checked: about 125, of which about 45 are test markers.

## Notes for the curator design

- Tests.md doesn't say where a marker goes when the check is a `with pytest.raises(..., match=...)`
  block. The files do it both ways. `test_init.py:206` puts the marker above the block.
  `test_init.py:191`, `test_run_sfe.py:107` and `test_run_sfe.py:197` put it below, so the
  `match=` check sits under no marker.
- Text that becomes a comment in a file the factory writes into a project, like the YAML in
  `WORKFLOW` and the `Makefile` in `NEW_MAKEFILE`, isn't clearly a comment or code under the
  standards. I checked it as a comment. A curator needs a rule.
- The copy signals on `command.py:113`, `files.py:111` and `test_init_messages.py:50` are message
  strings, not comments. FR-60 and FR-59 ask the message to give that text, so the copy is meant.
  The script can't tell a message a requirement asks for from a stray copy.
- When a term narrows, older comments that used the word loosely go wrong all at once. "Run" no
  longer covers the review command, and "before it starts a run" no longer fits now that the
  admission phase is part of a run (findings 2 and 8). A curator could grep comments for each term
  a spec change touches.
- Outside this review, since they aren't comments: test data still names Dust Law, in `REPO_NAME`
  at `fake_init_github.py:32`, the README text at `conftest.py:44` and the spec text at
  `test_init.py:138`. `8bba097` moved other tests to made-up names.
