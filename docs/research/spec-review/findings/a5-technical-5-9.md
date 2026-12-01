# Findings: a5-technical-5-9

Scope: T-SEC-5, T-SEC-6, T-SEC-7, T-SEC-8 and T-SEC-9 of `docs/technical-spec.md` (TD-4 to TD-21,
TR-14, TR-15, TR-25, TR-26, TR-27). Line numbers are in the snapshot's `docs/technical-spec.md`.
The doc check script (`check_docs.py docs main`) printed nothing.

Items I checked and found written the way the standards ask: TD-5, TD-7, TD-8, TD-10, TD-17,
TD-18, TR-14, TR-25, TR-26.

## Findings

### 1. TD-9 doesn't say which commits it holds for, and the code makes one it doesn't fit

- **Where:** TD-9 (line 331). Code: `src/software_factory/loop/run.py:170`.
- **Label:** F7
- **Check:** "Every new item is in the right home", through "An exception goes in the decision
  it's an exception to" in `specs.md`. Also "The code and the docs agree" in `changing-items.md`.
- **What's wrong:** TD-9 says "The message of each commit TD-7 makes is the one the implementer's
  result holds." When a run ends without a PR, the workflow also commits the changes the
  implementer left without a result, such as at its turn cap. It needs this commit to meet FR-34.
  That commit has no result to take a message from, so the code uses its own message, "Changes not
  yet committed when the run ended". A builder who reads TD-9 can't tell what message that commit
  gets. A test written from TD-9 would fail on it.
- **Suggested rewrite:** "**TD-9.** The message of each commit TD-7 makes after the implementer
  hands back a result is the one that result holds. This meets FR-15." Then add a sentence to the
  Why: "A commit of changes the implementer left when the run ended has no result, so the workflow
  writes its message." That last sentence is settled by the code. If the owner wants TD-9 to
  cover the leftover commit's message some other way, ask.
- **Why the rewrite fixes it:** the line now says where the choice holds, so the leftover commit
  isn't a break of it. The Why says why that commit is left out, so no agent tries to make it
  match.

### 2. TR-15 says nothing for the review command

- **Where:** TR-15 (line 343). Code: `src/software_factory/review/review.py:35` and `:121`.
- **Label:** F7
- **Check:** "Each requirement can be tested from its own text and the Terms."
- **What's wrong:** TR-15 says "When a reply from GitHub doesn't fit its schema, the workflow shall
  end the run." The review command also reads replies from GitHub, such as the PR it reviews. No
  requirement says what the review command does when such a reply doesn't fit. The code ends the
  review command without a review. A builder can't tell that from the docs. TR-29 already shows
  the pattern for covering both: "end the run, or the review command's review". TR-2 and TR-18, in
  T-SEC-4, have the same gap, but they're outside my scope.
- **Suggested rewrite:** "**TR-15.** When a reply from GitHub doesn't fit its schema, the workflow
  shall end the run, or the review command's review, that asked for the reply." Keep the ID, since
  the rule for runs stays the same.
- **Why the rewrite fixes it:** a test for the review command can now be written from TR-15 alone,
  and it matches what the code does.

### 3. TD-14 doesn't say the code sets each linked repo's labels

- **Where:** TD-14 (line 367). Code: `src/software_factory/github/board_setup.py:160` and
  `src/software_factory/github/repo_labels.py`.
- **Label:** F7
- **Check:** "Each item follows the rules for its kind of doc", and "The code and the docs agree"
  in `changing-items.md`.
- **What's wrong:** TD-14 says the code sets "Every board setting GitHub's API can set, and the
  issue types of the board's owner", "from a board file and the statuses, issue types and labels
  in the factory's config." It names the labels as an input, but never says what the code does
  with them. The code sets the factory's labels on every repo linked to the board. A builder
  reading TD-14 can't tell why it reads labels, or that it changes repos.
- **Suggested rewrite:** see finding 4, which splits TD-14. The first part reads: "Every board
  setting GitHub's API can set, the issue types of the board's owner, and the labels of each repo
  linked to the board, are set by the factory's own code, from a board file and the statuses,
  issue types and labels in the factory's config."
- **Why the rewrite fixes it:** each input now has something it's used for, and the item says
  everything the code changes.

### 4. TD-14 makes several choices in one line

- **Where:** TD-14 (line 367).
- **Label:** F8
- **Check:** "One item for each fact", through "A line that makes two choices is two decisions"
  in `specs.md`.
- **What's wrong:** TD-14 chooses three things: the board is set by the factory's own code, not a
  tool like Pulumi; "the code is safe to run again"; and it "has a check mode that lists how GitHub
  differs". The Why gives two different reasons for two of them. "Neither the Terraform GitHub
  provider nor the Pulumi one ... has resources" is the reason for own code. "The file is what's
  intended and committed, and the board is what's set up, so the check can tell the two apart" is
  the reason for a file and a check mode. Dropping the check mode would mean deleting part of an
  item that also holds the choice of tool.
- **Suggested rewrite:** two items.
  - "**TD-14.** Every board setting GitHub's API can set, the issue types of the board's owner, and
    the labels of each repo linked to the board, are set by the factory's own code, from a board
    file and the statuses, issue types and labels in the factory's config. This meets FR-11, FR-28,
    FR-29 and FR-13, which need the statuses on the board." *Why:* the Terraform and Pulumi
    sentence.
  - "**TD-24.** The code TD-14 names is safe to run again, and has a check mode that lists how
    GitHub differs from the board file and the config, without changing anything. This meets FR-11,
    FR-28, FR-29 and FR-13." *Why:* the "file is what's intended" sentence.

  Keep TD-14's ID, since its main choice stays the same. I'm less sure "safe to run again" needs a
  reason of its own: code you run again to match a file arguably has no other option.
- **Why the rewrite fixes it:** each choice is now one item with its own reason. Either can change
  or be dropped without touching the other.

### 5. TR-24 and TR-27 are one fact

- **Where:** TR-27 (line 434), with TR-24 (line 222, in T-SEC-4).
- **Label:** F8
- **Check:** "One item for each fact."
- **What's wrong:** TR-24 says "When the project setup fails in a review copy, the workflow shall
  end the run." TR-27 says "When the project setup fails in the quality reviewer's review copy, the
  review command shall end without a review." Both are the same rule: setup failure in a review
  copy stops the review. Any real change, such as letting the doc reviewer's review go on, would
  change both. The code carries out both in one place (`src/software_factory/loop/reviewers.py:63`).
  The two already disagree. TR-24 says "a review copy", but only the quality reviewer's review copy
  runs the setup (TR-23). TR-29 shows the pattern for one item that covers a run and the review
  command.
- **Suggested rewrite:** replace TR-24 and TR-27 with one item in T-SEC-4: "**TR-30.** When the
  project setup fails in the quality reviewer's review copy, the workflow shall end the run, or the
  review command's review, that the review copy is for." Update the citations in
  `src/software_factory/loop/reviewers.py:63`, `src/software_factory/loop/run.py:45`,
  `src/software_factory/review/test_review.py:285` and `docs/blueprints/doc-reviewer.md:232`.
  Unsure, one line: the PR's author and the owner both see this happen, as they see FR-36, so its
  home may be the functional spec, next to FR-36. Worth a look, but merge them either way.
- **Why the rewrite fixes it:** one rule in one item, so the two cases can't drift apart again.

### 6. "GitHub Free" is a fact stated in several Whys, with no item of its own

- **Where:** TD-15's Why (line 381) and TD-19's Why (line 408). Also FR-51's Accepted gap and
  FR-60 in the functional spec, outside my scope.
- **Label:** F8. Unsure, one line: it could be N6, since nothing different gets built today.
- **Check:** "One item for each fact", and "Point, don't restate" in `project-docs.md`. The rule
  in `specs.md` that "An outside services section holds choices about a service that span files
  or have no code to attach to" gives it a home.
- **What's wrong:** "nimbusscale-org is on GitHub Free" is a choice about an outside service with
  no code to attach to. It's written as part of TD-15's Why, again in TD-19's Why, and twice in the
  functional spec. If the org moved to a paid plan, all four would need a look. Nothing links them,
  so a person changing one wouldn't find the others.
- **Suggested rewrite:** add one item in T-SEC-8 (or an outside services section): "**TD-25.**
  nimbusscale-org is on GitHub's Free plan." No Why: the docs don't give the reason, so ask the
  owner. Then TD-15's Why opens "On GitHub Free (TD-25), one built-in ...", and TD-19's Why opens
  "On GitHub Free (TD-25), a public repo ...".
- **Why the rewrite fixes it:** the fact has one home. Every item that depends on it cites its ID,
  so a change to the plan shows each one.

### 7. TD-21 makes two choices, and the Why covers only one

- **Where:** TD-21 (line 416).
- **Label:** F8
- **Check:** "One item for each fact", through "A line that makes two choices is two decisions"
  in `specs.md`. Also "Each requirement's Why passes both tests", as applied to a decision's Why.
- **What's wrong:** TD-21 chooses (a) a new branch for each of the init script's PRs, so it never
  force pushes, and (b) "While the init script's PR is open, the init script adds its commits to
  that PR's branch", instead of opening another PR. The Why explains only (a). Choice (b) has no
  reason. The Why also says force pushing is "used very sparingly", while the line says the init
  script "never force pushes". A reader can't tell whether "never" is meant.
- **Suggested rewrite:** split it (or two comments, if finding 8 is taken).
  - "**TD-21.** Each of the init script's PRs comes from a new branch made from the default branch,
    so the init script never force pushes. This meets FR-58." *Why:* "Nothing is ever overwritten
    on a new branch, so no force push is needed."
  - "**TD-26.** While the init script's PR is open, the init script adds its commits to that PR's
    branch. This meets FR-58." No Why: ask the owner why it adds to the open PR rather than opening
    another one.
- **Why the rewrite fixes it:** each choice can change on its own, and the missing reason is now a
  visible question, not hidden under the other choice's Why. "Very sparingly" goes, so the line and
  the Why agree.

### 8. TD-21's home is a comment in the init script

- **Where:** TD-21 (line 416). Code: `src/software_factory/repo_init/command.py:68` to `:100`, and
  `src/software_factory/repo_init/github.py:106`.
- **Label:** N6
- **Check:** "Every new item is in the right home", by question 8 of "Which doc a fact goes in"
  ("Is there one place in the code that every case of it goes through?").
- **What's wrong:** every PR the init script opens goes through one function in `command.py`. It
  picks the branch, commits and pushes. New code elsewhere can't make an init PR without going
  through it. So the choice is carried out in one place, and its home is a comment there.
- **Suggested rewrite:** delete TD-21. Put the choice and its reason in a comment where `command.py`
  picks the branch, such as: "A new branch for each of the init script's PRs, so nothing is
  overwritten and no push needs `--force`. While a PR is open, its commits go on that PR's branch."
  Add the reason for the second part once the owner gives it (finding 7). Update the citations in
  `command.py:93`, `github.py:108` and `test_init_pr.py:82` and `:107`.
- **Why the rewrite fixes it:** the reason sits next to the code that would break it, which is
  where an agent changing that code reads.

### 9. TD-15 and TD-16 are carried out in one file, so their home is a comment there

- **Where:** TD-15 (line 378) and TD-16 (line 386). Code: `WORKFLOW` in
  `src/software_factory/repo_init/files.py:26`.
- **Label:** N6
- **Check:** "Every new item is in the right home", by question 8 ("one place in the code that
  every case of it goes through").
- **What's wrong:** every repo's add-to-board workflow is written from the one `WORKFLOW` text in
  `files.py`. That text holds both choices: run `actions/add-to-project` on each new issue (TD-15),
  and use a token made from the App's client ID and key (TD-16). No new code can follow or break
  either choice without changing that text. TD-17, TD-18 and TD-19 are different: they're GitHub
  settings with no code to attach to, so they stay in the spec.
- **Suggested rewrite:** delete TD-15 and TD-16. Move each Why into the comment on `WORKFLOW` in
  `files.py`, or into the comment at the top of the workflow text. Change TD-17 to name the App
  without citing TD-16: "The App whose token the add-to-board workflow uses is ...". Update the
  citations in `files.py:26` and `test_init.py:53`.
- **Why the rewrite fixes it:** the reasons sit with the one file that carries them out. The spec
  keeps only the choices that no code holds.

### 10. TD-16's Why ends with a record of a test, not a reason

- **Where:** TD-16's Why (line 389).
- **Label:** N6
- **Check:** "Every new item is in the right home", by question 2 of "Which doc a fact goes in" (a
  record of something tried). Also "Would a first-time reader do anything differently if it were
  gone?" in `project-docs.md`.
- **What's wrong:** "A token from the App adds an issue to the board, and the issue lands in
  Backlog" isn't a reason for choosing an App token. It reports that the choice worked when tried.
  The status a new issue gets comes from a board setting, written in `board/manual-settings.md`,
  not from the token.
- **Suggested rewrite:** cut the sentence. The Why becomes: "the token expires within an hour, and
  no personal token gets copied into the repos."
- **Why the rewrite fixes it:** the Why holds only the reason for the choice. The test result's
  home is the commit message or a research doc.

### 11. TD-13's home is the Dockerfile

- **Where:** TD-13 (line 357). Code: `Dockerfile:21`.
- **Label:** N6
- **Check:** "Every new item is in the right home", by question 5 of "Which doc a fact goes in",
  and "A tool that could be swapped while the app stays much the same ... isn't a spec item. Its
  config file is its record, with any reason in a comment there" in `specs.md`.
- **What's wrong:** which runtimes the image holds is written in one file, the Dockerfile. All of
  it goes through that file, and putting a runtime back is a quick fix. The Dockerfile already has
  a comment that cites TD-13.
- **Suggested rewrite:** delete TD-13. Move its reason into the Dockerfile comment, without the
  history in finding 12: "# Node 24 and Python 3.14 for the projects to use, the runtimes Dust Law
  and the factory's own repo need that the image doesn't already hold. Debian's nodejs package
  isn't Node 24." Update `docs/blueprints/running-on-a-project.md:73`.
- **Why the rewrite fixes it:** the reason is next to the lines that would change, and the spec
  keeps only choices new code could break from anywhere.

### 12. TD-13's Why holds history and a plan

- **Where:** TD-13's Why (lines 360 to 363).
- **Label:** N6
- **Check:** "No history got in", and "Write the present only" in `project-docs.md`. A plan for
  later stays out, as "Describes the app as it is" in `specs.md` says.
- **What's wrong:** "Putting them in the image lets the factory be used on both sooner" is about
  the work in progress. "The factory will later let each project build its own SFE image" is a
  plan. "Dust Law and the factory's own repo are the only projects the factory runs on" is a fact
  about today that goes stale as soon as a third project joins.
- **Suggested rewrite:** if TD-13 stays in the spec: "*Why:* they're the runtimes Dust Law and the
  factory's own repo need that the image doesn't already hold." Cut the other two sentences. If
  finding 11 is taken, the same applies to the comment.
- **Why the rewrite fixes it:** the Why gives only today's reason for the choice.

### 13. TD-11's home is a comment in `role_options`

- **Where:** TD-11 (line 350). Code: `src/software_factory/roles/definition.py:107`.
- **Label:** N6
- **Check:** "Every new item is in the right home", by question 8 ("one place in the code that
  every case of it goes through").
- **What's wrong:** every role starts through `role_options`, which builds its structured output
  schema from `result_model.model_json_schema()`. A new role gets its options from the same
  function. So the choice is carried out in one place.
- **Suggested rewrite:** delete TD-11. Put its reason in the comment at `output_format` in
  `definition.py`: "The JSON Schema comes from the role's result model, so the schema the Agent SDK
  gets and the check the workflow runs can't drift apart (TD-1, TD-10)." Update the citation at
  `definition.py:36`.
- **Why the rewrite fixes it:** the reason sits where an agent would change how the schema is made.

### 14. TD-6 has no other option under TR-22

- **Where:** TD-6 (line 317).
- **Label:** N6. Unsure, one line: you could read TD-6 as the choice not to pass the number in.
- **Check:** "Every new item is in the right home", through "Is there no other option?" in
  question 8.
- **What's wrong:** TD-6 says the workflow writes the `Closes #<number>` line. TR-22 gives the
  implementer only "the body of the run's issue", not its number. So the implementer can't write
  that line, and nobody chose the workflow over it. The Why, "the workflow already has the issue
  number", says the same. The factory version (FR-33) and the run folder (FR-42) are written by the
  workflow for the same reason, and no item covers them, which fits them having no other option
  either.
- **Suggested rewrite:** delete TD-6. The comment in `src/software_factory/github/pull_request.py:210`
  becomes "Meets FR-16. The workflow writes it, since the implementer gets the issue's body but not
  its number (TR-22)."
- **Why the rewrite fixes it:** the fact goes where it's carried out, and the spec keeps only real
  choices.

### 15. TD-20's Why covers only half of what it leaves out

- **Where:** TD-20 (line 411).
- **Label:** N6
- **Check:** "Every new item is in the right home" (a decision's Why says why the option was
  chosen, as "Writing a decision" in `specs.md` says).
- **What's wrong:** TD-20 leaves "the board's own settings and its owner's issue types" to the code
  TD-14 names. The Why gives a reason for the issue types only: "the issue types belong to the
  organization that owns the board, not to a repo." Nothing says why the init script leaves the
  board's settings alone. An agent could add them to the init script, so that one command does it
  all, and see no reason not to.
- **Suggested rewrite:** keep the line. Ask the owner why the init script doesn't set the board's
  settings, and add that to the Why. Don't write a guess, such as "the board belongs to the
  organization too".
- **Why the rewrite fixes it:** both parts of what the decision leaves out get a reason, so neither
  looks unneeded.

### 16. TD-4 leaves out FR-74

- **Where:** TD-4 (line 305).
- **Label:** N6. Unsure, one line: this may be a decision not made yet, so a question, not a fix.
- **Check:** "Each item follows the rules for its kind of doc."
- **What's wrong:** TD-4 lists the PR description text that comes from the implementer's last
  result: FR-17, FR-19, FR-21 and FR-20. FR-74, "each acceptance test the implementer thinks is
  wrong", is also text only the implementer has. TD-4 doesn't say whether it comes from the last
  result, or is kept from every result, as TD-5 does for declined findings.
  `docs/blueprints/testing-a-run.md` says it's "a new field of its result", but its list of spec
  changes doesn't mention TD-4.
- **Suggested rewrite:** ask the owner which one. If it's the last result, TD-4 lists FR-74 as
  well. Otherwise it's a new item next to TD-5. Either way, add the TD-4 change to the blueprint's
  list of spec changes.
- **Why the rewrite fixes it:** whoever builds FR-74 then knows which result its list comes from.

## Notes for the curator design

- "Is there one place in the code that every case goes through?" was the hardest test to apply
  across a whole doc. It needs a code search for each decision. Several decisions in scope (TD-11,
  TD-13, TD-15, TD-16, TD-21) were written before their code existed, which is right for that
  moment. Once the code is there, they turn into comments. A curator needs a step that rechecks
  each decision's home once code cites it, or this never gets caught.
- The rule that a requirement's Why "never states a fact about the rest of the system today" is
  written for requirements only. Decisions' Whys in this scope often rest on such facts ("GitHub
  Free", "the only projects the factory runs on"). The standards don't say when that's fine for a
  decision's Why, or when the fact needs an item of its own (finding 6).
- Requirements that "end the run" (TR-2, TR-15, TR-18, TR-24) were mostly written before the review
  command existed. TR-29 shows the pattern for covering both. A curator would do better grepping
  for each verb pattern across the whole spec than checking item by item.
- Pairs that cross scope lines (TR-24 with TR-27, TD-19 with FR-60) were easy to miss when the
  split is by section. A curator should run "One item for each fact" over the whole doc, not over
  each section.
- The rubric gives no label for "a decision that's open and needs the owner" in a whole-doc review
  (V2 is about a change). I used N6 with a question for finding 16.
