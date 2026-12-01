# Findings: a2-functional-5-8

Scope: the functional spec's F-SEC-5 (The PR), F-SEC-6 (The run folder), F-SEC-7 (Reviewing a PR
outside a run) and F-SEC-8 (Joining a repo to the factory). That's 38 items: FR-15 to FR-21,
FR-25, FR-30, FR-33, FR-62, FR-72 to FR-75, FR-39, FR-40, FR-42 to FR-46, FR-63, FR-47 to FR-49,
FR-64, and FR-50 to FR-60. The doc check script flags nothing on main.

Every finding is an older problem, since nothing changed.

## 1. FR-39, FR-40, FR-44, FR-45 and FR-46 don't cover the review command

- **Where:** FR-39, FR-40, FR-44, FR-45, FR-46 (F-SEC-6).
- **Label:** F7.
- **Check:** each requirement can be tested from its own text and the Terms. The Terms say what a
  run folder is. They don't say who makes one.
- **What's wrong:** the Terms define a run folder as "the folder that holds what the factory keeps
  from one run, or from one use of the review command". FR-63 has "the implementation loop and the
  review command" each keep reviews in "their run folder". But no requirement says the review
  command makes a run folder, where it goes, or what else it holds. FR-39 says "The implementation
  loop shall make each run's run folder". FR-40, FR-44, FR-45 and FR-46 also name only the
  implementation loop or a run. The code does all of them for the review command too:
  `tools/run-sfe.sh` makes the folder, `run.json`, the factory changes and the transcripts mount
  for `--review`. `review/command.py` writes the agent list. `test_run_sfe.py`'s
  `test_review_runs_the_review_command` checks the review's run folder under the comment
  "# FR-39", but FR-39 doesn't say that. A builder who reads F-SEC-6 for the review command would
  build a review command that keeps nothing but its reviews.
- **Suggested rewrite:** give each item the same subject FR-63 uses. For example:
  - FR-39: "The implementation loop and the review command shall each make their run folder in
    the folder the owner sets for run folders, else in the factory's default folder for them."
  - FR-40: "The implementation loop and the review command shall each write each step of an
    agent's transcript to their run folder as the agent takes it."
  - FR-44: "When a run or a use of the review command starts, the factory shall record in its run
    folder the factory version it uses, what the command was called with, and when it started."
  - FR-45 and FR-46 the same way.

  The meaning widens, so by `changing-items.md` these may need new IDs, with every citation
  updated. That includes the code comments and tests that cite them.
- **Why it fixes it:** each of these is one fact for both commands. Where run folders go would
  change for both at once. One item that names both gives the review command's behavior a
  requirement a test can name.

## 2. The rule that only the owner can read a run folder is only in an Accepted gap

- **Where:** FR-39's *Accepted gap*.
- **Label:** F7.
- **Check:** each item follows the rules for its kind of doc. "Lines under an item" in `specs.md`
  says a rule goes in the requirement's own text. The rubric puts "a rule in a plain line under a
  requirement" under F7.
- **What's wrong:** the gap says "A transcript holds what each command an agent ran printed, which
  can include a secret, so the factory doesn't put it anywhere others could read it." That's a rule
  the factory must keep: a run folder that only the owner can read. But it appears only as the
  reason for a gap. The code and tests treat it as FR-39's rule. `run-sfe.sh` makes the folder with
  `mkdir --mode 700`, under a comment citing FR-39. `test_only_the_owner_can_open_the_run_folder`
  checks mode `0o700` under "# FR-39". FR-39's text says only where the folder is made.
- **Suggested rewrite:** add a requirement in F-SEC-6:

  > **FR-77.** The implementation loop and the review command shall each let only the owner read
  > their run folder.
  >
  > *Why:* a transcript holds what each command an agent ran printed, which can include a secret.

  Then the gap keeps only its own point: "the run folder is only on the machine the run was started
  on, unlike the run's work (FR-34). This is accepted because FR-77 keeps it where only the owner
  can read it." Point the code comment and the test at FR-77. (If finding 1 isn't taken, drop "and
  the review command".)
- **Why it fixes it:** the rule gets its own text and ID, so a test can name it. A builder reading
  FR-39 for where the folder goes no longer has to spot a rule in a gap's reason.

## 3. FR-54 lists the start checks by ID and misses FR-65

- **Where:** FR-54.
- **Label:** F8.
- **Check:** one item for each fact. "One item for each fact" in `specs.md` says that when a list
  names the members of a set another item defines, it cites that item in place of the list.
- **What's wrong:** FR-54 says the init script adds "each file that the repo lacks and that FR-35,
  FR-36 and FR-37 need for a run to start". What a run needs to start is the set of refusals in
  F-SEC-2. That set now also holds FR-65: the run is refused when the project gives no way to run
  its tests one file at a time. FR-54's list wasn't updated. A builder following FR-54 adds a
  `Makefile` with no `test` target, and FR-65 then refuses every run on that repo. The active
  blueprint `testing-a-run.md` already plans "Change FR-54 so it cites FR-65 as well", which would
  leave the list to go stale again with the next refusal.
- **Suggested rewrite:** "When the init script runs on a project's repo, the init script shall add
  each file that the repo lacks and that F-SEC-2 needs for a run to start." Then change the
  blueprint's planned step to match.
- **Why it fixes it:** the item cites the set, so a new refusal in F-SEC-2 is covered without a
  hand edit to FR-54.

## 4. FR-51 doesn't say that issues are added only once the init script's PR merges

- **Where:** FR-51.
- **Label:** F7.
- **Check:** each requirement can be tested from its own text and the Terms.
- **What's wrong:** FR-51 says "Where the init script has set up a project's repo, when an issue
  is opened in the repo, the factory shall add the issue to the board." The init script adds its
  files through a PR (FR-58). The add-to-board workflow file only works once that PR merges. The
  init script itself prints "They take effect once it's merged." So an issue opened after the init
  script ran, but before the merge, isn't added. FR-51's "has set up" reads as "has run". The code
  also treats the files in the open PR as set up for FR-56, which makes the plain reading more
  likely. A test written from FR-51 could expect the issue on the board and fail on correct code.
- **Suggested rewrite:** "Where a project's default branch holds what the init script adds to the
  repo (FR-58), when an issue is opened in the repo, the factory shall add the issue to the board."
- **Why it fixes it:** the condition names the state that really makes issues get added, so a test
  knows when to expect it.

## 5. FR-60 copies the cause from FR-51's accepted gap

- **Where:** FR-60, and FR-51's *Accepted gap*.
- **Label:** F8.
- **Check:** one item for each fact. "Point, don't restate" in `project-docs.md`.
- **What's wrong:** FR-51's gap says "on GitHub Free, a private repo's workflows can't read the
  organization's secrets, so the factory can't add the repo's issues to the board." FR-60 has the
  init script warn the owner "that, on GitHub Free, the repo's GitHub Actions workflows can't read
  the organization's secrets, so the issues opened in the repo won't be added to the board." The
  cause is written twice. It's also a detail of the design in TD-15 and TD-19 (an Actions workflow
  reading an organization secret). If that design changed, both items would have to change, and
  the warning could give the owner a stale reason. FR-60 also fixes the warning's wording, which is
  the code's level of detail ("Keeps out the prompt's or the code's level of detail" in `specs.md`).
- **Suggested rewrite:** "Where a project's repo is private, when the init script runs on the repo,
  the init script shall warn the owner that the factory won't add the issues opened in the repo to
  the board, for the reason FR-51's accepted gap gives." The exact message stays in
  `repo_warnings` in `repo_init/command.py`.
- **Why it fixes it:** the cause lives in one item. FR-60 says what the owner is told, and a test
  can check that the warning says the issues won't be added.

## 6. FR-19 asks for every disagreement left in place, not those the implementer found

- **Where:** FR-19.
- **Label:** F7.
- **Check:** each requirement can be tested from its own text and the Terms.
- **What's wrong:** "The description of a run's PR shall name each disagreement between a doc and
  the code that the run left in place". Read as written, this covers every doc and code mismatch in
  the repo that the run didn't fix, including ones it never looked at. Nobody could build or test
  that. The implementer's result schema asks for something narrower: "Each place where a doc and
  the code say different things and your change leaves both as they are". That is, mismatches the
  implementer came across, as `changing-items.md` has it report them.
- **Suggested rewrite:** "The description of a run's PR shall name each disagreement between a doc
  and the code that the implementer found and left in place, by the doc item's ID and the code."
- **Why it fixes it:** the set is now one a test can set up: plant a mismatch the issue's work
  touches but can't fix, then check the PR names it.

## 7. The review command's comment names its factory version, run folder and commit, with no requirement

- **Where:** FR-49 (F-SEC-7). The code is in `review/review.py`, where the comment is built.
- **Label:** F10.
- **Check:** every item is in the right home. Question 6 of "Which doc a fact goes in": a user
  would notice if it changed, so it's an `FR`.
- **What's wrong:** the review command's comment opens with "reviewed this PR at `<commit>`". It
  ends with "Reviewed by factory version `<version>`" and the run folder's name. For a run, FR-33
  and FR-42 hold the same two facts for the PR's description. For the review command, these three
  facts are written only in the code. FR-49 says the comment lists only "what FR-25 and FR-30 list
  for a run". A builder working from the spec would leave them out, and nothing tests them by ID.
- **Suggested rewrite:** add to F-SEC-7:
  - "When the review command posts its comment on the PR, the comment shall name the factory
    version the review command used and its run folder."
  - "When the review command posts its comment on the PR, the comment shall name the commit of the
    PR's head branch that it reviewed."

  These are two facts: the commit could be dropped while the version stays.
- **Why it fixes it:** the facts get a home in the spec, so the comment's code and its tests can
  cite them.

## 8. Both PR comments open by naming the reviewers, with no requirement

- **Where:** F-SEC-5 and F-SEC-7. The code is in `review_comment` in `github/pull_request.py` and
  in `review/review.py`.
- **Label:** F10. I'm fairly sure this is a spec fact, but less sure than for finding 7.
- **Check:** every item is in the right home (question 6).
- **What's wrong:** each comment opens with "The factory's reviewers, <names>, reviewed ...". The
  docstring gives the reason: "so a reviewer that found nothing still shows it reviewed the work."
  The owner sees this, and the retired `doc-reviewer.md` made it the phase's done condition ("a PR
  whose comment shows the doc reviewer's findings, or that it found none"). No requirement holds
  it. FR-62 covers only findings the comment lists, so a reviewer with no findings leaves no trace.
- **Suggested rewrite:** add to F-SEC-5: "Where a comment that the factory posts on a PR lists a
  review's findings, the comment shall name every reviewer that did the review." It could sit next
  to FR-62 and cover the review command's comment too, as FR-62 does.
- **Why it fixes it:** the behavior gets an ID, so a test can check it, and a change to the
  comment's code can't drop it without breaking a spec item.

## 9. Five items each post "a comment on the PR", which reads as five comments

- **Where:** FR-25, FR-30, FR-72, FR-73, FR-75.
- **Label:** F7. I'm unsure: a test of any one item passes whether there's one comment or five.
  The open question is whether a builder would build five.
- **Check:** each requirement can be tested from its own text and the Terms.
- **What's wrong:** each says "When a run opens its PR, the implementation loop shall post a
  comment on the PR that lists ...". Read one at a time, each posts its own comment. The code posts
  one comment holding FR-25's and FR-30's lists. `testing-a-run.md` plans to put FR-72's, FR-73's
  and FR-75's lists in "the PR's comment", singular. The PR's description items avoid this: they
  all say "The description of a run's PR shall ...".
- **Suggested rewrite:** add one item that posts the comment, and have the others name it, as the
  description items do:
  - New item: "When a run opens its PR, the implementation loop shall post a comment on the PR."
  - FR-25: "The comment on a run's PR shall list each nit and pre-existing finding the implementer
    didn't get." The same goes for FR-30.
  - FR-72: "Where a run has acceptance test files, the comment on the run's PR shall list each
    acceptance test file that passed before the implementer started." The same goes for FR-73 and
    FR-75.

  Finding 8's item would then read "The comment on a run's PR shall name every reviewer ...".
- **Why it fixes it:** "the comment" says there's one. Each list stays its own item and fact.

## 10. FR-57 holds two behaviors

- **Where:** FR-57.
- **Label:** F8. This is a close call. If the owner reads "change nothing" as what a check mode
  is, it's only N6.
- **Check:** each item follows the rules for its kind of doc ("One behavior per requirement" in
  GEARS), and one item for each fact.
- **What's wrong:** "the init script shall list each part of the repo it would set up, and change
  nothing." Listing and changing nothing are two behaviors under one "shall". Each could change for
  a reason of its own. For example, the list could grow to show the parts already set up, while
  "change nothing" stays.
- **Suggested rewrite:**
  - FR-57: "When the init script runs in its check mode, the init script shall change nothing."
  - New item: "When the init script runs in its check mode, the init script shall list each part
    of the repo it would set up."
- **Why it fixes it:** one behavior per item. A later change to the list can't take the "change
  nothing" rule with it.

## 11. FR-55 is a bare ban

- **Where:** FR-55.
- **Label:** N6.
- **Check:** each item follows the rules for its kind of doc. "Holds a limit only where it guides
  the build" in `specs.md` says to write a limit as what the app does, with "only", then what that
  rules out. A ban that names only what's ruled out tells a builder nothing to build.
- **What's wrong:** "The init script shall add no issue to the board." It's a real limit: it means
  no import of a repo's existing issues. But it's written as a ban. What the factory does instead
  is in FR-51, and the Why explains it.
- **Suggested rewrite:** "The factory shall add to the board only the issues opened in a repo after
  the init script sets it up, not the issues the repo already has." Keep the Why.
- **Why it fixes it:** the limit says what's built and where it stops, as the standard asks.
  Nothing different gets built, so this is a note.

## 12. FR-44's Why states a fact about the rest of the spec today

- **Where:** FR-44's *Why*.
- **Label:** N6.
- **Check:** each requirement's Why passes both tests. "Lines under an item" in `specs.md`: a Why
  never states a fact about the rest of the system today.
- **What's wrong:** "a run that ends early names its factory version nowhere else." That's true
  only because FR-14's and FR-43's comment doesn't name the version. If it did, the Why would be
  wrong, and nothing links the two.
- **Suggested rewrite:** "*Why:* comparing two runs' transcripts needs the factory each one ran,
  and the run folder is where the owner reads a run, whether or not it opened a PR."
- **Why it fixes it:** the reason holds whatever other items say. (It's my rewording of the
  existing reason, so check it doesn't add a reason the owner didn't give.)

## 13. FR-58's Why states a setting of the repos today, and names `main`

- **Where:** FR-58's *Why*.
- **Label:** N6.
- **Check:** each requirement's Why passes both tests. A Why never states a fact about the rest of
  the system today, and a condition goes in the Where or While.
- **What's wrong:** "*Why:* `main` is protected, so the init script's files can reach it only
  through a PR." Branch protection is a setting on each project's repo, not something FR-58
  depends on as written. The code opens the PR into the repo's default branch, whatever its name,
  and whether or not it's protected. A reader could take the Why to mean that a repo without
  protection, or whose default branch isn't `main`, doesn't need the PR.
- **Suggested rewrite:** I can't give the reason without making one up. Ask the owner: is the PR
  there only because the default branch is protected? If yes, the condition goes in the item:
  "Where a project's default branch takes changes only through a PR, ...". If the PR is wanted for
  every repo, the owner gives that reason, and the Why says it, naming "the default branch", not
  `main`.
- **Why it fixes it:** either the condition is in the item where it can be tested, or the Why
  gives a reason that holds for every repo the item covers.

## Notes for the curator design

- "One item for each fact" is easy to apply to a pair named in a change. Over a whole doc, the hard
  part is finding the pairs that matter, such as FR-54 against F-SEC-2, or FR-51 against FR-58.
  These live in different sections and don't cite each other. A curator needs a step that, for
  each item, greps the other sections for its key nouns, not only its IDs.
- Several findings (1, 2, 7, 8) came from reading the code and tests, not the spec: tests that cite
  an item for something its text doesn't say, and user-visible behavior with no item. A curator
  over the whole doc should compare each test's cited ID with what the item says. No check in
  `reviewing.md` asks for that today.
- The GEARS "one behavior" rule and the "reason of its own" test pull apart on wording like "and
  change nothing" or "refuse to start the run, and say why" (FR-35, FR-36 and FR-37 use it too). The
  standards don't say when a second verb is a qualifier and when it's a second behavior.
- Active blueprints plan spec changes (`testing-a-run.md` for FR-54 and FR-59). A curator needs a
  rule for a spec item a blueprint already plans to change: report it, or leave it to the
  blueprint.
- The standards say a rule never goes in a plain line under a requirement. They don't say whether
  a rule inside an *Accepted gap* counts. Finding 2 treats it as a rule.
