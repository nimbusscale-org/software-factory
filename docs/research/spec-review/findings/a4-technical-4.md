# Findings: a4-technical-4

Scope: every item in T-SEC-4 of `docs/technical-spec.md` (TR-1, TR-2, TR-29, TD-1, TR-3, TR-4,
TR-5, TR-6, TR-21, TR-23, TR-24, TD-2, TR-28, TD-22, TD-23, TR-8, TR-16, TR-19, TR-18, TR-10,
TR-20, TD-12, TR-22, TR-12, TR-13, TD-3).

The doc check script (`check_docs.py docs main`, and with `--uncited`) printed nothing. Every
problem below is an older one, since nothing changed.

## 1. TR-22 leaves out the acceptance test output that FR-70 gives the implementer

- **Where:** TR-22.
- **Label:** F7.
- **Check:** each requirement can be tested from its own text. A requirement that limits access
  must cite or list the whole set, and no other requirement may make an exception to it ("When a
  requirement limits who may do something...", GEARS in `specs.md`).
- **What's wrong:** TR-22 says the implementer has access "only to the body of the run's issue,
  the working copy, the factory's doc standards, the findings the workflow gives it, and the web".
  FR-70 says the loop "shall give the implementer each failing acceptance test file, with its
  output". That output is not a finding, and it isn't in the working copy. So FR-70 is an
  exception TR-22 doesn't allow. A test written from TR-22 would fail on code that meets FR-70.
- **Suggested rewrite:** "**TR-22.** The implementer shall have access only to the body of the
  run's issue, the working copy, the factory's doc standards, the findings the workflow gives it,
  the acceptance test output FR-70 gives it, and the web through web search and web fetch."
- **Why the rewrite fixes it:** the list then holds everything the implementer is given, so the
  two requirements agree and a test of TR-22 can pass.

## 2. "The factory's doc standards" in TR-21 and TR-22 leaves out the rubric and the test standards

- **Where:** TR-21 and TR-22. It depends on the term "Doc standards" in T-SEC-1.
- **Label:** F7.
- **Check:** each requirement can be tested from its own text and the Terms.
- **What's wrong:** T-SEC-1 defines "Doc standards" as "the rules a project's docs are written and
  checked by". TR-21 and TR-22 allow only "the factory's doc standards". But the reviewers label
  findings with `review-rubric.md`, and the implementer and quality reviewer read `tests.md`.
  Neither is a rule for docs. In the code, every role gets the whole standards skill
  (`roles/definition.py`, `skills=[STANDARDS_SKILL]`). So read by its term, TR-21 forbids the
  rubric the reviewers need. A builder could hide it, and a test from TR-21 would flag correct
  code.
- **Suggested rewrite:** in both items, replace "the factory's doc standards" with "the standards
  in the factory plugin". "Factory plugin" is already a term in F-SEC-1 ("The Claude Code plugin
  that holds the factory's standards").
- **Why the rewrite fixes it:** it names what each role really gets, using a term that already
  exists, so no new name is added.

## 3. TR-2 and TR-18 say only what happens in a run, not in the review command

- **Where:** TR-2 and TR-18. TR-15 in T-SEC-6 has the same gap but is outside my scope.
- **Label:** F7.
- **Check:** each requirement can be tested from its own text. "Role" in T-SEC-1 covers the
  review command's roles too.
- **What's wrong:** TR-2 says that when a role hands back no result, or a result that doesn't fit,
  "the workflow shall end the run". TR-18 says the same for a failed git command. The review
  command also runs roles and git commands. It has no run, so neither item says what it does. The
  code ends the review command on both (`REVIEW_ENDING_ERRORS` in `review/review.py` holds
  `RoleFailedError` and `GitError`), but no spec item asks for that. TR-29 already covers both
  cases in one item: "the workflow shall end the run, or the review command's review, that the
  role is part of".
- **Suggested rewrite:**
  - "**TR-2.** When a role hands back no result, or a result that doesn't fit its result schema,
    the workflow shall end the run, or the review command's review, that the role is part of."
  - "**TR-18.** When a git command the workflow runs fails, the workflow shall end the run, or the
    review command's review, that the command is part of."
- **Why the rewrite fixes it:** a builder of the review command can then tell what to do in both
  cases, and the code's behavior has a requirement a test can name. The two keep their IDs, since
  the run half means the same as before.

## 4. TD-22's line doesn't state its choice, and what it does state is already in TR-21

- **Where:** TD-22.
- **Label:** F7.
- **Check:** each item follows the rules for its kind ("A decision is a one-line statement of the
  choice", `specs.md`), and one item for each fact.
- **What's wrong:** the line says "No reviewer in a round uses another reviewer's result." The
  choice is in the Why: "the reviewers in a round can then run at the same time". The code
  (`loop/reviewers.py`: "The reviewers run at the same time (TD-22)") and the retired doc-reviewer
  blueprint ("Start the reviewers at the same time (TD-22)") both read TD-22 as running the
  reviewers in parallel. A builder who reads only the line could run them one after another and
  still meet it. And the line itself repeats TR-21. TR-21 already gives each reviewer access only
  to its own earlier findings, not another reviewer's result. So the same rule sits in two items,
  with two different reasons.
- **Suggested rewrite:** "**TD-22.** The reviewers in a round run at the same time. This meets
  FR-61." *Why:* "a round then takes only as long as its slowest reviewer."
- **Why the rewrite fixes it:** the line now states the choice the code makes. The rule that no
  reviewer sees another's result is left to TR-21, its one home.

## 5. TR-12 doesn't say what "check its own change" means

- **Where:** TR-12.
- **Label:** F7. I'm fairly but not fully sure; a reader might take "check" as obvious.
- **Check:** each requirement can be tested from its own text and the Terms.
- **What's wrong:** "the implementer shall check its own change" doesn't say what a check is. It
  could mean running the tests, the doc check script, a read-through, or all of them. The
  implementer's prompt settles it: "Run `make check`, which runs the project's checks, and do the
  checks its docs ask for on a change such as yours." The spec doesn't, so no test can be written
  from TR-12 alone.
- **Suggested rewrite:** "**TR-12.** When the implementer finishes the work the issue asks for, or
  its changes in answer to a round's findings, the implementer shall run the project checks, and
  do the checks the project's docs ask for on a change such as its own."
- **Why the rewrite fixes it:** it names the two checks the prompt already asks for, using the
  existing term "Project checks". A test can then look for both.

## 6. TR-19 deletes a local run branch that TR-8 has already removed

- **Where:** TR-19.
- **Label:** F7. It could be N6 if you think a builder would just skip the dead half.
- **Check:** each requirement can be tested from its own text.
- **What's wrong:** TR-19 says that when an issue is closed, the workflow deletes each run branch
  "both on GitHub and on the machine the workflow runs on". A run branch on the machine lives in
  the working copy. TR-8 removes the working copy when the run ends. The code clones afresh for
  each run and removes the clone (`git/working_copy.py`), and AD-12 throws the whole SFE away. So
  when an issue closes, no run branch is left on any machine. A builder can't tell what local
  branch is meant. Also, the workflow only runs during a run or a review, and the active
  running-on-a-project blueprint says "whatever starts runs deletes the branches, not the SFE". So
  "the workflow" may be the wrong subject too.
- **Suggested rewrite:** "**TR-19.** When an issue is closed, the factory shall delete each run
  branch of the issue's runs on GitHub." Keep the Why. Which part of the factory does it is a
  design decision, which the running-on-a-project blueprint already leaves open.
- **Why the rewrite fixes it:** it keeps only the branches that outlive a run, and stops naming a
  part (the workflow) that isn't running when an issue is closed.

## 7. TR-6 is one fact with TR-21

- **Where:** TR-6 and TR-21.
- **Label:** F8. I'm fairly sure, but it hangs on reading TR-21's list as covering a session's
  context.
- **Check:** one item for each fact (`specs.md`), and the right home ("Is there no other option?"
  in `project-docs.md`).
- **What's wrong:** TR-6 says "The reviewers shall each start every round in a new session." TR-21
  limits each reviewer to the docs and code "as they stand when the round starts", "the round's
  review diff" and its own earlier findings. A resumed session would hold the earlier round's
  review diff and the code as it stood then, which TR-21 doesn't allow. So TR-21 already forces
  a new session. Test: if TR-21 let a reviewer keep its earlier context, TR-6 would have to change.
  If TR-6 let reviewers resume, TR-21 would be broken. Changing either forces the other, so they
  are one fact. TR-6 also has no Why, and nobody had another option once TR-21 holds.
- **Suggested rewrite:** delete TR-6. Move it to the comment where reviewers are started, which
  already exists: `RoleRunner.start` in `roles/run.py` ("Starts the role in a new session") and
  `loop/reviewers.py`. Have those comments cite TR-21 in place of TR-6. Update the tests that name
  TR-6 (`loop/test_run.py`) to name TR-21.
- **Why the rewrite fixes it:** the rule then has one home, TR-21. The comment says how the code
  meets it, at the one place every reviewer starts.

## 8. TR-24 and TR-27 are one fact, and TR-24 says "a review copy" where only one gets the setup

- **Where:** TR-24, and TR-27 in T-SEC-9 (outside my scope; raised because TR-24 is in it).
- **Label:** F8.
- **Check:** one item for each fact.
- **What's wrong:** TR-24: "When the project setup fails in a review copy, the workflow shall end
  the run." TR-27: "When the project setup fails in the quality reviewer's review copy, the review
  command shall end without a review." Same trigger, same response, in two contexts. If the
  quality reviewer were let go on without its environment, both would change. TR-29 shows the
  one-item form for this ("end the run, or the review command's review"). Also, TR-23 gives the
  setup only to the quality reviewer's review copy, so "a review copy" in TR-24 suggests the setup
  runs in every review copy.
- **Suggested rewrite:** "**TR-24.** When the project setup fails in the quality reviewer's review
  copy, the workflow shall end the run, or the review command's review, that the review copy is
  for." Delete TR-27 and point its citations (`loop/reviewers.py` line 63, `review/test_review.py` line 285)
  to TR-24. TR-24 keeps its ID only if you accept "a review copy" always meant the quality
  reviewer's; otherwise give it a new ID.
- **Why the rewrite fixes it:** one rule, in one item, covering both places the setup runs.

## 9. TD-2 makes two choices in one line

- **Where:** TD-2.
- **Label:** F8. Medium confidence.
- **Check:** "A line that makes two choices is two decisions" (`specs.md`), and one item for each
  fact.
- **What's wrong:** TD-2 says each review copy is "a git repo with one commit", and that it holds
  "the review diff on top as changes not yet committed". These are two choices. The first, a new
  repo with no history, keeps the implementer's commit messages out. The second, the diff as
  uncommitted changes rather than a second commit, is so `git diff` shows the review diff. The
  code says so: "The base commit is only there so the review diff shows as changes not yet
  committed" (`git/review_copy.py`). Either could change without the other. The Why only explains
  the first.
- **Suggested rewrite:**
  - "**TD-2.** Each review copy is a new git repo with no history, only the docs and code of the
    reviewed work. This meets TR-21." *Why:* "the quality reviewer can run the tests in it, and
    the implementer's commit messages aren't in it."
  - A new TD: "In each review copy, the review diff is changes not yet committed, on top of one
    commit that holds the docs and code as they stood before it. This meets TR-21." Leave its Why
    out and ask Joe for it, unless he confirms the reason is that reviewers then see the review
    diff with a plain `git diff`.
- **Why the rewrite fixes it:** each choice has its own item and its own reason, so changing one
  can't lose the other.

## 10. TR-10's Why doesn't explain "with no reason"

- **Where:** TR-10.
- **Label:** N6.
- **Check:** each requirement's Why passes both tests ("Lines under an item", `specs.md`).
- **What's wrong:** TR-10 marks each declined finding "as declined, with no reason". The Why only
  explains the mark: "without the mark, the reviewer raises a declined finding again". The part a
  reader would question is "with no reason". An agent might add the implementer's reason to help
  the reviewer. The reason for leaving it out is already in the docs: TR-21's Why says the
  author's reasons sway a review.
- **Suggested rewrite:** add to the Why: "The implementer's reason stays out, since it's the
  author's account of its work, which TR-21 keeps from the reviewers."
- **Why the rewrite fixes it:** the part of the rule an agent would likely change now has its
  reason next to it, taken from TR-21 rather than made up.

## 11. TR-28's Why states a fact about the rest of the system today

- **Where:** TR-28.
- **Label:** N6. I'm unsure whether the better fix is the rewrite or a move to code.
- **Check:** each requirement's Why passes both tests. "A Why never states a fact about the rest
  of the system today" (`specs.md`). Also the right home (question 8 in `project-docs.md`).
- **What's wrong:** the Why says the doc check script and `git diff` are "the only commands its
  checks need". That's a fact about `reviewing.md` today. If the doc standards add a check that
  runs another command, the Why goes stale and TR-28 is wrong, and nothing links the two. The rest
  of the Why is CS-9 applied to one role. The command list itself lives in one place,
  `DOC_REVIEWER_ALLOWED_RULES` in `roles/doc_reviewer.py`, and the CS-6 view file shows it.
- **Suggested rewrite:** either cut the Why to "a role gets only the tools its task needs (CS-9)",
  or delete TR-28 and put its rule in the comment on `DOC_REVIEWER_ALLOWED_RULES`: "Only the
  commands the doc standards' checks run, since a role gets only the tools its task needs (CS-9)."
- **Why the rewrite fixes it:** the spec no longer holds a claim about another doc that can go
  stale without anyone seeing it.

## 12. TD-12 cites FR-18, but FR-63 and FR-76 are the requirements that need a finding's ID

- **Where:** TD-12.
- **Label:** N6.
- **Check:** each item follows the rules for its kind. "A TD cites the requirement it meets"
  (`specs.md`).
- **What's wrong:** TD-12 says "This meets FR-18." FR-18 asks only that the PR list each declined
  finding with its reason. It says nothing about IDs. FR-63 asks for "the ID of each finding" in
  the run folder, and FR-76 gives "each finding to check by its ID" in the issue comment. Those
  are the requirements TD-12 meets. Whoever changes FR-63 or FR-76 can't see that TD-12 depends
  on them.
- **Suggested rewrite:** "... such as `R2-3` for the third finding of round 2. This meets FR-63
  and FR-76." Keep FR-18 too if you see the ID as how a declined finding is matched across
  rounds.
- **Why the rewrite fixes it:** the citation shows the real dependency both ways.

## Notes for the curator design

- "One item for each fact" was the hardest to scope. Most real pairs crossed my section (TR-24 and
  TR-27, TR-2 and TR-15). A curator splitting work by section needs a pass that pairs items across
  sections by trigger, such as every "shall end the run".
- With no change, the script's history and copy checks print nothing, since they only look at
  added lines. A curator needs a mode that runs them over the whole doc.
- Several problems only show against the code or other sections (TR-19 against TR-8 and the clone
  code, TR-22 against FR-70). A curator needs the whole spec and a grep of the code, not just its
  section.
- The standards don't say how to handle a fact that follows from a requirement, as TR-6 follows
  from TR-21. "Is there no other option?" talks about the rules or the domain, not about another
  spec item, so I had to stretch it.
- It wasn't clear whether a retired blueprint that disagrees with the spec is a finding. The
  retired implementation-loop blueprint gives TD-12's ID as `R2-F3`, which TD-12's Why rules out.
  I left it out.
