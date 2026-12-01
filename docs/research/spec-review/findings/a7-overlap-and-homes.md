# Findings: a7-overlap-and-homes

Scope: problems that show up only when items are compared across sections, across the two specs,
or between a spec and a blueprint, a standards file, a prompt, the README or the code. Reviewed
against main at 008f3b7.

## Findings

### 1. The review command's failure rules are written only for a run

- **Where:** TR-2, TR-15, TR-18, FR-6, FR-7, FR-26, against F-SEC-7 and T-SEC-9.
- **Label:** F10
- **Check:** Every new item is in the right home, and "When a doc and the code disagree" in
  `project-docs.md`. A fact a new piece of code could break belongs in a spec.
- **What's wrong:** each of these items says what happens in a run: "the workflow shall end the
  run" (TR-2, TR-15, TR-18), "the implementation loop shall end the run" (FR-7), "the
  implementation loop shall refuse to start the run" (FR-26), and "The implementation loop shall
  give ... each reviewer the turn cap" (FR-6). The review command uses roles, GitHub, git, turn caps
  and the settings file too. The code ends the review command on each of these failures:
  `REVIEW_ENDING_ERRORS` in `src/software_factory/review/review.py` lists `GitHubError`,
  `GitError`, `ContractError`, `SettingsError` and `RoleFailedError`. No spec item says so.
  F-SEC-7 and T-SEC-9 only have TR-27 (setup fails) and FR-64 (say why). TR-29 already shows the
  right shape: "the workflow shall end the run, or the review command's review, that the role is
  part of."
- **Suggested rewrite:** write each of these the way TR-29 is written, so one item covers both
  commands. For example: "TR-2. When a role hands back no result, or a result that doesn't fit its
  result schema, the workflow shall end the run, or the review command's review, that the role is
  part of." Do the same for TR-15, TR-18 and FR-7. In FR-6, make the subject cover both: "The
  implementation loop and the review command shall each give each role they start the turn cap the
  project sets for it, else the factory's default". In FR-26, add the review command's case, or
  add an FR to F-SEC-7 that says it ends without a review when a setting isn't valid.
- **Why it fixes it:** a builder working on the review command reads F-SEC-7 and T-SEC-9 and today
  finds no rule for these failures. After the rewrite, each failure has one rule, and the rule
  covers both commands, as the code already does.

### 2. TR-24 and TR-27 are one fact in two items

- **Where:** TR-24 (T-SEC-4) and TR-27 (T-SEC-9).
- **Label:** F8
- **Check:** One item for each fact (`specs.md`, "One item for each fact").
- **What's wrong:** TR-24 says "When the project setup fails in a review copy, the workflow shall
  end the run." TR-27 says "When the project setup fails in the quality reviewer's review copy, the
  review command shall end without a review." Both have the same trigger and the same reason. A
  real change to one, such as letting the quality reviewer go on without running code, would force
  the same change to the other. The code serves both from one line:
  `src/software_factory/loop/reviewers.py` says "Meets TR-23, and TR-24 and TR-27 through the error
  it raises". The two items have also drifted apart. TR-24 says "a review copy", but only the
  quality reviewer's copy runs the project setup (TR-23, and `doc_review` in the same file).
- **Suggested rewrite:** delete TR-27. Replace TR-24 with a new item: "When the project setup
  fails in the quality reviewer's review copy, the workflow shall end the run, or the review
  command's review, that the copy is for." Update the code comment in `reviewers.py`.
- **Why it fixes it:** one item holds the rule for both commands. It also names the one review copy
  that runs the setup, the same as TR-23.

### 3. FR-54 lists the members of a set that F-SEC-2 defines, and the list is already out of date

- **Where:** FR-54 (F-SEC-8), against FR-35, FR-36, FR-37 and FR-65 (F-SEC-2).
- **Label:** F8
- **Check:** One item for each fact. A list that repeats the members of a set another item defines
  cites that item instead (`specs.md`, "One item for each fact").
- **What's wrong:** FR-54 says the init script adds "each file that the repo lacks and that FR-35,
  FR-36 and FR-37 need for a run to start". The set is "what a run needs from the repo before it
  starts", and F-SEC-2 defines it. FR-65 was added to F-SEC-2 and needs a `make test` target. FR-54
  wasn't updated, so the init script's `Makefile` has no `test` target, and FR-65 refuses every run
  on a repo the init script set up. `docs/blueprints/testing-a-run.md` plans to add FR-65 to the
  list by hand. That is exactly the hand update the standard warns about. TD-14 has the same
  pattern on a smaller scale: "This meets FR-11, FR-28, FR-29 and FR-13, which need the statuses on
  the board."
- **Suggested rewrite:** "FR-54. When the init script runs on a project's repo, the init script
  shall add each file the repo lacks that a check in F-SEC-2 needs before a run can start." The
  wording keeps out FR-66 and FR-67, since those are about an issue, not about the repo's files.
- **Why it fixes it:** a new refusal added to F-SEC-2 is covered without anyone editing FR-54.
  The doc check script's signal for citations of an edited section then points whoever adds a
  refusal back to FR-54.

### 4. The terms for the marks state the marking rule, and disagree with the rubric

- **Where:** F-SEC-1 terms Important finding, Nit and Pre-existing finding; FR-27;
  `plugin/skills/standards/review-rubric.md`, "From a label to a mark".
- **Label:** F8
- **Check:** No term states a rule (`specs.md`, "The Terms section").
- **What's wrong:** the three terms hold the rule for which mark a finding gets. That rule's home
  is the rubric's table, and the copies disagree with it:
  - Nit is "a minor problem that the reviewed work adds". The rubric gives a nit to a minor problem
    the change adds, makes worse or exposes again.
  - Pre-existing finding is "a problem that was there before the reviewed work". The rubric drops
    a minor problem that was there before ("a note about an older problem"). Only a fix-level one
    becomes a pre-existing finding.

  The owner sees the result of this rule, since it decides what the implementer gets (FR-23) and
  what the PR's comment lists (FR-25). But no FR holds it. FR-27 only names the four marks.
- **Suggested rewrite:** write the rule in FR-27, or in a new FR next to it, in the user's terms.
  Say how bad the problem is and whether the reviewed work added it, made it worse or exposed it
  again, and say that a minor problem it didn't cause is dropped. Then cut the rule from the three
  terms and have them cite that FR, for example "Nit. A finding about a minor problem, marked as
  FR-27 says."
- **Why it fixes it:** the rule lives in one requirement that the rubric carries out. The terms
  can no longer drift from the rubric. A reader of the spec also learns that minor older problems
  are dropped.

### 5. AD-11 and AD-15 both decide that reviewers label findings with a rubric

- **Where:** AD-11 and AD-15 (T-SEC-2).
- **Label:** F8
- **Check:** One item for each fact. Also a line that makes two choices is two decisions
  (`specs.md`, "Writing a decision").
- **What's wrong:** AD-11 says the quality reviewer's prompt "labels each finding with a rubric
  that gives a rule for each label", and its Why argues for that. AD-15 says "Every reviewer labels
  its findings with one set of labels, each defined once". A change to how findings are labeled
  would force a change to both. AD-11 also makes a second choice in the same line: the prompt is
  the factory's own rather than Claude Code's stock review. And "started from road-trip-agent's
  reviewer" is where the prompt came from, which is history.
- **Suggested rewrite:** cut the rubric from AD-11, and make it a TD: "The quality reviewer's
  prompt is the factory's own, not Claude Code's stock code review." Keep the Why about a new
  version of Claude Code changing the review, and about one review process for any project. Move
  the Why sentence "a reviewer with a rule for each label marks findings more consistently than one
  that only picks among the marks" into AD-15's Why. Put the note that the reviewer checks each
  candidate against the code in the prompt, which is where that step lives.
- **Why it fixes it:** the labeling choice is in one item, and AD-11's other choice stands on its
  own.

### 6. Three architecture decisions are design decisions

- **Where:** AD-8, AD-11, AD-15.
- **Label:** N6
- **Check:** Every new item is in the right home. Use `AD` only when a change would touch most of
  the system (`specs.md`, "Writing a decision").
- **What's wrong:** AD-8 ("Every role uses Opus") is a setting in each role's definition, shown in
  its view file (CS-6). Changing one role's model changes that role and nothing else. AD-11 picks a
  prompt. AD-15 picks how the rubric is organized, and changing it touches the rubric and the
  reviewers' prompts, not most of the system.
- **Suggested rewrite:** make each of them a TD, with the requirement it meets. AD-15 and AD-11
  meet FR-27. AD-8 meets no requirement, which `specs.md` calls a sign of a problem. Either the
  Why names a requirement, or the owner says what it's for.
- **Why it fixes it:** the AD section then holds only choices that shape the whole system, so a
  reader can tell which changes mean looking at everything again.

### 7. TD-22 repeats TR-21, and cites a requirement it doesn't meet

- **Where:** TD-22 and TR-21 (both T-SEC-4), FR-61.
- **Label:** F8
- **Check:** One item for each fact; a TD cites the requirement it meets.
- **What's wrong:** TD-22 says "No reviewer in a round uses another reviewer's result. This meets
  FR-61." TR-21 already gives each reviewer access only to "its own findings from the run's earlier
  rounds", and its Why says why. So TD-22's line restates TR-21. The choice TD-22 actually makes is
  in its Why and in the code comment that cites it (`reviewers.py`: "The reviewers run at the same
  time (TD-22)"). FR-61 is about every reviewer reviewing in every round. The line as written does
  nothing for that.
- **Suggested rewrite:** "TD-22. The reviewers in a round run at the same time. This meets FR-61."
  Why: "a round then takes only as long as its slowest reviewer. TR-21 already keeps each reviewer
  from another's result, so nothing orders them."
- **Why it fixes it:** TR-21 alone holds what a reviewer may see. TD-22 holds the choice about
  timing, and its citation fits.

### 8. CS-9 is a decision, and CS-7 is an exception written as its own item

- **Where:** CS-7 and CS-9 (T-SEC-3).
- **Label:** N6
- **Check:** Every new item is in the right home; "An exception goes in the decision it's an
  exception to" (`specs.md`).
- **What's wrong:** T-SEC-3's opening says it holds "How all code is written". CS-9, "A role gets
  only the tools its task needs", is a choice about what each role is given. `worked-examples.md`
  sorts the same rule as a design decision with a Why ("TD-2. Each agent gets only the tools it
  uses"). Filed as a code standard, it gets no Why. CS-7, "No other code standard applies to the
  scripts in the factory plugin", only leaves something out of the other code standards. That
  makes it their exception, not an item.
- **Suggested rewrite:** move CS-9 to T-SEC-4 as a TD with a Why, which only the owner can give.
  It meets TR-21 and TR-22, which limit what a role can reach. Delete CS-7 and put its scope in
  T-SEC-3's opening: "How the factory's own code is written, apart from the scripts in the factory
  plugin, with examples where they help." Keep CS-7's Why there.
- **Why it fixes it:** each item is the kind its section says, and the one exception sits where a
  reader of the section sees it.

### 9. Four spec items are carried out in one place in the code

- **Where:** TD-1, TD-11, TD-13, TR-28.
- **Label:** N6
- **Check:** Every new item is in the right home. Question 8 in "Which doc a fact goes in" in
  `project-docs.md`: a decision that every case goes through one place for is a comment there. The
  technical spec's own first paragraph says so too.
- **What's wrong:**
  - TD-1 and TD-11 are both carried out in `role_options` in
    `src/software_factory/roles/definition.py` ("Meets TD-1 and TD-11"), which every role is
    started through. They also sit in different sections (T-SEC-4 and T-SEC-6).
  - TD-13 is the Dockerfile's Node and Python install, which already has a comment citing it. Any
    change to the image's runtimes goes through that file.
  - TR-28 is the doc reviewer's permission rules, in `src/software_factory/roles/doc_reviewer.py`
    ("Meets TR-28"). Those rules are also shown in the role's view file (CS-6).

  I'm less sure about TR-28. It may be meant as the requirement that CS-9 serves.
- **Suggested rewrite:** move each fact and its reason into the comment at that place, and delete
  the item. Do this only after checking that no other item needs to cite them.
- **Why it fixes it:** each fact has one home, next to the code that carries it out.

### 10. Two technical requirements are things the owner sees

- **Where:** TR-16 and TR-19 (T-SEC-4), against FR-34 (F-SEC-4).
- **Label:** N6
- **Check:** Every new item is in the right home. Question 6 in "Which doc a fact goes in": if a
  user would notice it changing, it's an FR.
- **What's wrong:** TR-19 deletes a closed issue's run branches "on GitHub", and its Why is about
  the owner ("the owner closes an issue on purpose"). TR-16 gives each run a new branch, so it
  never overwrites "an earlier run's branch, which might still be needed". Those branches are the
  ones FR-34 pushes for the owner to look at. The owner sees both rules on GitHub.
- **Suggested rewrite:** move both to the functional spec in the user's terms, next to FR-34. For
  example: "When an issue is closed, the implementation loop shall delete each branch its runs put
  on GitHub." Keep "and on the machine the workflow runs on" as a TR if it's still wanted.
  (`running-on-a-project.md` says nothing outlasts the SFE, so that half may no longer apply.)
- **Why it fixes it:** someone changing what the owner sees on GitHub reads the functional spec and
  finds these rules there.

### 11. Several functional requirements sit in a section that doesn't match them

- **Where:** FR-5 and FR-26 (F-SEC-3), FR-42 and FR-43 (F-SEC-6), FR-34 (F-SEC-4).
- **Label:** N6
- **Check:** "It's in the section whose readers need it" (`changing-items.md`).
- **What's wrong:**
  - FR-5 and FR-26 refuse to start a run, but they're in "How a run goes". Every other refusal
    (FR-35, FR-36, FR-37, FR-38, FR-65, FR-66) is in F-SEC-2, "Starting a run".
  - FR-42 is a line in the PR's description. Its siblings, FR-16 to FR-21 and FR-33, are in
    F-SEC-5, but FR-42 is in "The run folder".
  - FR-43 is the issue comment that FR-14 calls for, and FR-14 is in F-SEC-4.
  - FR-34 puts the run's work on a branch. That isn't about the board or the issue's comments.
- **Suggested rewrite:** move FR-5 and FR-26 to F-SEC-2, FR-42 to F-SEC-5 and FR-43 to F-SEC-4.
  Rename F-SEC-4 to "A run that ends without a PR, and the board" or similar, or move FR-34 next to
  FR-39's accepted gap, which already contrasts the two. Moving items keeps their IDs.
- **Why it fixes it:** an agent building the PR's description, or the start-of-run checks, finds
  every item it needs by reading one section.

### 12. Technical spec sections hold items about other topics

- **Where:** T-SEC-4, T-SEC-5 and T-SEC-8.
- **Label:** N6
- **Check:** "It's in the section whose readers need it" and "Split a section when it serves two
  tasks" (`changing-items.md`).
- **What's wrong:**
  - T-SEC-4, "A run's rounds and roles", also holds the working copy and the run branch: TR-8,
    TR-16, TR-18 and TR-19.
  - T-SEC-5, "GitHub and the PR", holds TD-7, TD-8 and TD-9. Those are about commits in the working
    copy, not GitHub, and TD-8 meets TR-3 and TR-4.
  - T-SEC-8, "The board", holds TD-20 and TD-21. Both are about the init script: TD-21 is the init
    script's PR branches (FR-58), and TD-20 is what the init script sets up. The functional spec
    has a section for the init script (F-SEC-8), but the technical spec has none.
- **Suggested rewrite:** add "The working copy and the run branch" for TR-8, TR-16 (unless it
  moves, see finding 10), TR-18, TR-19, TD-7, TD-8 and TD-9. Add "Joining a repo to the factory"
  for TD-20 and TD-21. Consider moving TD-15 to TD-19 there too, since they're the workflow the init
  script writes into each repo for FR-51.
- **Why it fixes it:** someone working on git handling, or on the init script, reads one section,
  not three.

### 13. The project contract restates rules whose home is the functional spec

- **Where:** `plugin/skills/standards/project-contract.md`, "The Makefile" and "The settings
  file", against FR-26, FR-36, FR-37, FR-38, TR-23 and TR-24.
- **Label:** F8
- **Check:** Copies (doc check script) and "Point, don't restate" (`project-docs.md`).
- **What's wrong:** "When a run starts, before it changes anything, the factory runs `make setup`,
  then `make check` ... It refuses the run when either one fails, or adds or changes a file that
  git doesn't ignore. Before each review, it also runs `make setup` in the quality reviewer's copy,
  and ends the run when that fails." That restates FR-36, FR-37, FR-38, TR-23 and TR-24. "A run
  commits every change in its copy of the repo, so such a file would be committed with its work" is
  FR-38's Why, word for word. "The factory refuses a run when a setting isn't valid" is FR-26. The
  contract will also need the `test` target, and testing-a-run plans to add it by hand there too.
  Separately, the term Project contract in T-SEC-1 is used by no item in either spec.
- **Suggested rewrite:** keep in the contract what a project must hold, and cite the factory's
  checks by ID: "A run checks these targets before it starts (FR-36, FR-37, FR-38) and before each
  review (TR-24)." Keep the "so" reason only if a project author needs it to follow the rule, and
  cite FR-38 for it. Replace the settings sentence with a citation of FR-26. Cut the unused term,
  or use it in the FRs that check the contract.
- **Why it fixes it:** when a refusal rule changes, the spec item changes and the contract still
  points to it. There's no second copy to fall behind.

### 14. The make targets' 10-minute limit is written only outside the specs

- **Where:** `plugin/skills/standards/project-contract.md` ("Each target gets 10 minutes"),
  `TIME_LIMIT_SECONDS` and its comment in `src/software_factory/loop/contract.py`, and
  `docs/blueprints/running-on-a-project.md` phase 2.
- **Label:** F10
- **Check:** Every new item is in the right home, question 6: a user would notice it.
- **What's wrong:** a project whose `make setup` takes 12 minutes has every run refused. FR-36 and
  FR-37 say the run is refused when setup or the checks "fail", but no spec item says that running
  past 10 minutes counts as failing. The owner would notice this limit, and it limits what a
  project can be, so its home is the functional spec.
- **Suggested rewrite:** add an FR to F-SEC-2: "When the project setup or the project checks run
  for more than 10 minutes, the implementation loop shall stop them and count them as failed." Use
  the reason in the code comment as its Why. Have the contract and the code comment cite it.
- **Why it fixes it:** someone changing how a run starts reads F-SEC-2 and sees the limit. Today
  they'd find it only by reading the code.

### 15. The init script's refusal of a repo with no commits isn't in the spec

- **Where:** README, "Commands" ("It refuses a repo with no commits"), and
  `src/software_factory/repo_init/github.py` line 129. F-SEC-8 has no matching item.
- **Label:** F10
- **Check:** Every new item is in the right home, question 6.
- **What's wrong:** the owner sees this refusal when they run the init script on a new, empty
  repo. It follows from FR-58 (changes go through a PR), but it's a choice: the script could make
  a first commit instead. It's written only in the README and the code.
- **Suggested rewrite:** add to F-SEC-8: "When the repo has no commits, the init script shall
  refuse to set it up, and say why." Use the README's reason ("its PR needs a branch to go into")
  as its Why, if the owner confirms it.
- **Why it fixes it:** a builder changing the init script finds the rule in the spec.

### 16. The README and the board's how-to doc copy spec facts, and one copy has drifted

- **Where:** README, "Running the factory" (`run-sfe.sh --review`), and
  `board/manual-settings.md`, last paragraph.
- **Label:** F8
- **Check:** Copies, and "Point, don't restate".
- **What's wrong:** the README says the review command "runs one quality review of a PR". FR-47
  has it review "with each reviewer", and the code runs the doc reviewer too. The copy went stale
  when FR-61 and FR-47 changed. `board/manual-settings.md` says "Auto-add to project isn't used,
  since GitHub Free allows one, which adds the issues of one repo. Each repo on the board has the
  `actions/add-to-project` Action instead." That's TD-15 and its Why.
- **Suggested rewrite:** README: "runs every reviewer on a PR made outside a run (FR-47)". Keep
  what the command prints as how-to text, or cite FR-48 and FR-49. `manual-settings.md`: "Set
  Auto-add to project off. TD-15 says why."
- **Why it fixes it:** the how-to docs say how to do the task and point to the spec for what the
  factory does and why. A later change to the spec can't leave them wrong.

### 17. Requirements for acceptance tests are written only in the blueprint

- **Where:** `docs/blueprints/testing-a-run.md`, "The run" steps 5, 7 and 8, and "The spec
  changes", against FR-24 and FR-28.
- **Label:** F10
- **Check:** Every new item is in the right home. "Is the code not written yet?" in
  `project-docs.md`: requirements go in the specs before any code exists.
- **What's wrong:** the blueprint says "A failing acceptance test keeps the rounds going, the same
  as an important finding". It also says that when one "still fails after the last round, the PR
  opens anyway ... and the issue moves to Needs attention". The spec has FR-65 to FR-75, but FR-24
  still ends the rounds on "no important finding", and FR-28 still shows the PR as ready. An agent
  building FR-70 or FR-75 from the spec would build rounds that stop with tests failing, and a
  board that says the PR is ready. The commit that wrote FR-65 to FR-75 left these replacements to
  the build tasks on purpose, so the code and the spec stay in step. But FR-65 to FR-75 are already
  ahead of the code, so the same reason would keep them out too.
- **Suggested rewrite:** replace FR-24 and FR-28 now, with new IDs, as the blueprint describes.
  Add the item next to FR-29 that sends a run with a failing acceptance test file to the owner.
  Then cut those requirements from the blueprint's "spec changes" list.
- **Why it fixes it:** the functional spec holds the whole behavior that the acceptance-test tasks
  build, and the blueprint holds only the plan.

### 18. The board decisions that T-SEC-8 rests on are only in the notes

- **Where:** `docs/blueprints/factory-spec-notes.md`, "The factory board": the entries on the
  organization (line 1343), one board for every project (line 1355), and a parent issue moving to
  In development (line 1422). Against TD-15, TD-17, TD-19 and FR-51.
- **Label:** F10
- **Check:** Every new item is in the right home. The notes' own opening says entries move to the
  specs once their part has spec sections, and the board has F-SEC-4 and T-SEC-8.
- **What's wrong:** TD-15's Why rests on "nimbusscale-org is on GitHub Free" and "one board across
  repos". TD-17 says the App "belongs to nimbusscale-org". Neither choice is a spec item. The
  choice that the repos and board belong to an organization, and the choice of one board for every
  project, are made decisions with reasons, but they're written only in the notes. The rule that a
  run moves an issue's parent to In development is a decided requirement for a run that a user
  sees, and it's also only in the notes.
- **Suggested rewrite:** add an AD (or a TD, if it doesn't shape most of the system) for "the
  factory's repos and board belong to a GitHub organization", and one for "one board holds the
  issues of every project the factory runs on", with the reasons the notes give. Have TD-15 and
  TD-17 cite them. Add an FR to F-SEC-4 for the parent's move in a run. Delete those entries from
  the notes.
- **Why it fixes it:** someone changing the board setup reads T-SEC-8 and finds the choices its
  items depend on.

### 19. The notes still state a reviewer skip that FR-61 contradicts

- **Where:** `docs/blueprints/factory-spec-notes.md` line 1296 ("The quality reviewer runs when
  the round changes code, so a round that changes only docs skips it"), against FR-61.
- **Label:** V1
- **Check:** One item for each fact. Two docs state opposite rules for the same thing.
- **What's wrong:** FR-61 has every reviewer review in every round. FR-61's Why only argues for
  the doc reviewer in a round that changes only code. It says nothing about the quality reviewer in
  a round that changes only docs. The notes have no "the spec wins" line, unlike the other
  blueprints. The retired doc-reviewer blueprint parks the conflict until the purpose reviewer.
  Whether the skip is still wanted is the owner's call, and nothing in the repo settles it.
- **Suggested rewrite:** ask the owner. If the skip stands, write it as a replacement for FR-61
  when the purpose reviewer is designed, and mark the notes entry as waiting on that. If not,
  delete the entry.
- **Why it fixes it:** an agent reading the notes then can't build a skip that the spec rules out.

### 20. The built phases of two active blueprints still copy what's now in the specs

- **Where:** `docs/blueprints/running-on-a-project.md` phases 1 to 4 and its Terms, and
  `docs/blueprints/testing-a-run.md` phases 1 and 2.
- **Label:** F8
- **Check:** Copies, and "Retiring" in `blueprints.md`.
- **What's wrong:** these phases are built. AD-12, AD-13, AD-14, TR-23, FR-35 to FR-37,
  `project-contract.md`, `plugin/`, the `Makefile`, `tests.md`, N5 and FR-32's default of 2 all
  exist. The blueprints still state those facts. Some copies are word for word, such as the Terms
  for Project contract and Factory plugin. Some have gone stale, such as "Until phase 2 is built,
  the prompts tell the role to read the project's CLAUDE.md" and "The factory's default number of
  rounds goes from 3 to 2".
- **Suggested rewrite:** cut each built phase down to nothing, or to a line that it's done. Leave
  running-on-a-project with phase 5 only, and testing-a-run with phases 3 and 4. Check first that
  each fact a built phase holds is in a spec, a code comment or a check, as "Retiring" asks.
- **Why it fixes it:** the active blueprints then hold only plans for code that doesn't exist yet,
  so they can't contradict the specs on work that's done.

## Notes for the curator design

- "One item for each fact" and the home questions are written for a new item. For a whole doc, the
  check needs a way to choose which pairs to compare. I used items that end in the same action
  ("end the run", "refuse to start"), shared triggers, lists of IDs, and a grep for 8-word runs
  shared with other files. A curator needs that list of methods written down.
- The check script's copy detection looks only at lines a change added, so it can't find older
  copies. I wrote a small shingle script to find them. A curator needs a `--all` mode for copies,
  like `--uncited`.
- Blueprints that are partly built aren't covered by the standards. "Retiring" assumes a blueprint
  retires all at once, so nothing says what happens to a built phase while later phases are still
  planned (finding 20). The factory spec notes are a different kind of blueprint, a holding area
  with its own sorting rule, and the standards don't describe that kind.
- The rubric gives F8 to a copy even when nothing different would get built (findings 16 and 20).
  N6 says "an item in a spec whose home is somewhere else" is a note. The line between F8 and N6
  for copies outside the specs, such as in the README or the standards, isn't clear.
- Deferring a spec change "to the task that changes the code" (finding 17) clashes with
  "requirements go in the specs before any code exists". A curator needs a rule for which one wins
  when a blueprint's planned spec changes are half applied.
