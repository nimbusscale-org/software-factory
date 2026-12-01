# Spec review: decisions

What Joe and Claude agreed for each topic in `checked.md`. No spec changes until every topic is
done. Then check this list for conflicts, write a plan for the spec changes, and make them.

## Where it stands

- All 15 topics are done, as of 2026-11-30. Next: check this list for conflicts, then write a plan
  for the spec changes. Read the specs from `origin/main`, not the shared checkout.
- 2026-11-30: the conflict check is done, against `origin/main` at `1ccf05e`. No spec changed since
  the snapshot but the notes' links. The conflicts are in "Conflicts to settle" at the end, and all
  eight are agreed. Where a conflict's agreement changes a topic, the conflict wins. Next: write
  the plan for the spec changes.
- 2026-11-30: the plan is in `plan.md`, approved, with Joe's answers at its end. A fresh session
  carries it out by hand, starting at its "Start here".
- 2026-11-30: carrying out the plan raised C9, C10 and C11, all agreed, at the end of "Conflicts
  to settle". They win over the topics they change. `plan.md`'s "Where it stands" says where the
  work is.
- How the review went: one topic at a time, each opened with its full background. Joe moved us on
  to the next topic or part.
- The plan: imperative phases, each with its own check. Make the changes on a branch in a worktree,
  and open a PR. With it, open two issues that cite the new FRs' IDs: deleting run branches on
  GitHub (topic 9) and moving a parent issue (topic 13). Read `github.md` first.

## Topic 1. The review command is left out of many rules written for a run

Agreed 2026-11-30. Fix it with terms, not by naming each command in each rule.

New and changed terms:

- **Workflow:** the code that carries out runs. Stays a technical spec term.
- **Run:** the jobs the factory does, in order, from one start to its end. It no longer means only
  a use of the implementation loop. A review of a PR is a run that does only the reviewers' jobs.
  Defined without naming a command, since later something other than the owner may start runs,
  such as the board.
- **Job:** one piece of a run's work, with a set input and output, done by a role (agentic) or by
  code (deterministic). Examples: the implementer making changes, a reviewer's review, project
  setup, the project checks. The workflow passing one job's output to the next isn't a job.
  "Job", not "step", since the specs already use "step" for one thing an agent does (the
  Transcript term, FR-40) and for part of a role's task (TR-29).
- **Implementation loop:** the jobs in a run that make an issue's changes and review them, in
  rounds. It's a part of a run, not a kind of run. Today a run on an issue is project setup, the
  implementation loop, then opening the PR. Later there will be more jobs before and after it.

What follows for the items:

- Rules for every run say "run" and cover the review command as written. TR-29's "the run, or
  the review command's review" becomes "the run". Same for the terms that list both today: Role,
  SFE, Run folder, Workflow, Quality reviewer, Doc reviewer.
- Rules for rounds belong to the implementation loop. Rules for opening a PR and moving the issue
  on the board belong to a run on an issue.
- FRs that say "the implementation loop shall" for something every run does say "the factory
  shall".
- Items that only fit one kind of run keep saying which. TR-15 has to leave out the reply to the
  review command posting its own comment: the code prints the review instead of ending it
  (`review.py:139`).
- The twelve items from the finding: FR-6, FR-7, FR-26, FR-39, FR-40, FR-44, FR-45, FR-46, AD-12,
  TR-2, TR-15, TR-18. IDs stay if the meaning for a run on an issue is unchanged, since the code
  already does the same for the review command.

For the plan:

- Check every use of "run" in both specs, the blueprints and code comments, for which kind of run
  it means.
- FR-1 and others use "the implementation loop's command". Decide what to call the command that
  starts a run on an issue, now that the implementation loop is only part of it.

## Topic 2. TR-24 and TR-27 are one rule

Agreed 2026-11-30. Delete TR-27. TR-24 becomes: "When the project setup fails in the quality
reviewer's review copy, the workflow shall end the run." It keeps its ID. With topic 1's terms, a
review of a PR is a run, so one item covers both. It names the quality reviewer's copy, since only
that copy runs project setup (TR-23).

Why it happened: the technical spec was written while the review command was seen as something
apart from the workflow. Now both are runs made of jobs.

Then, agreed: go further and make one rule. TR-29, TR-2, TR-15, TR-18, TR-24 and FR-7 all say "a
job couldn't finish, so end the run". They become one rule: when a job can't finish, the factory
ends the run and says why.

For the plan:

- Say what "can't finish" means: the job can't hand back its output. Examples: an agent reaches
  its turn cap, a role hands back no result or one that doesn't fit its schema, a git command
  fails, a GitHub reply doesn't fit its schema, project setup fails, a role's tool call is refused.
  The rule has to be buildable, so each case is stated somewhere, not left to "can't finish".
- A job that finishes with bad news hasn't failed. The project checks failing during the rounds,
  a reviewer's findings and a failing acceptance test are outputs the run acts on.
- Where "why" goes depends on the kind of run: the issue and the board for a run on an issue
  (FR-13, FR-14), the review command's output for a review (FR-64).
- TR-15's exception: when posting the review command's own comment fails, the review is printed
  instead (`review.py:139`). It still ends the run and says why, through another place.
- A refused run isn't a failed job. See topic 3: admission jobs refuse, they don't fail.

## Topic 3. Nothing says when a run "starts", or what a refused run does

Agreed 2026-11-30. Keep two things apart: when a run is refused, and how a refusal is told to
someone.

- The refusal items (FR-5, FR-26, FR-35, FR-36, FR-37, FR-38, FR-65, FR-66) say only when the
  run is refused. They drop "and say why" and "and say which file".
- One item says how a refusal is told: today, the reason goes to whoever started the run, and the
  issue and the board stay as they were. FR-66's "which file" goes in its reason.
- FR-13, FR-14 and FR-34 must not fire on a refused run. Their trigger, "a run ends without
  opening a PR", has to leave refused runs out, or a refused run needs its own clear meaning.
- Fix the testing-a-run blueprint, which says a refused run goes to Needs attention (its flow
  chart at line 125, and the text under step 2).

Why kept apart: today the owner starts each run from a terminal and sees the reason there. Once
the factory picks up ready issues from the board itself, nobody will see a terminal. Then the
refusal will move the issue to Needs attention and comment on it instead. Keeping the "how" in one
item means that later change touches only that item. The spec says only what's true today.

Also settles part of topic 8: a1#2's "and say why" and its point that no item says where the
reason goes.

Then, agreed: refusing a run isn't the same as a run failing. Jobs come in categories, and a
category decides how a job's outcome is handled.

- **Admission job:** a job that checks that the issue, the repo and the project contract are in
  order before any work starts. It doesn't work on the issue. Examples: the specs exist (FR-35),
  project setup works (FR-36), the project checks pass (FR-37), the settings are valid (FR-26).
- **Production job:** a job that works on the issue. Examples: the implementer making changes, a
  reviewer's review.
- A run does every admission job before any production job. Admission is inside the run, so a
  refused run is still a run, with its run folder and SFE.
- Words: an admission job that finds something out of order *refuses* the run. A job *fails* only
  when it can't finish (topic 2). An admission job can fail too, such as a git command failing
  during a check.
- The category comes from the job's purpose in the run, not its code. Project setup before any
  change is an admission job (FR-36). Project setup in the quality reviewer's copy is a production
  job (TR-24).
- More categories may come. The jobs that hand over the result may be one: when posting the
  review command's own comment fails, the review is printed instead (TR-15's exception). Not named
  now.

For the plan:

- FR-13, FR-14 and FR-34 fire on "a run ends without opening a PR". A refused run is now such a
  run, so their trigger narrows, such as "when a production job fails".
- Today a refusal tells whoever started the run and changes nothing on GitHub. Later it will move
  the issue from Ready to Needs attention and comment on it. Only the "how it's told" item changes.
- What happens when an admission job fails, rather than refuses: is that a refusal or a failed
  run? Nothing has changed on GitHub yet.
- Does a review of a PR have admission jobs too, such as a setting that isn't valid (FR-26)?

## Topic 4. The terms for the marks don't match the rubric

Agreed 2026-11-30. The rubric holds requirements, and they move to the functional spec. The rubric
keeps only the labels and how to apply them, and cites the FRs for the rest.

- The table that turns a label into a mark becomes an FR, in the spec's own words, without label
  names:

  | | The work caused it | It was there before |
  |---|---|---|
  | A problem, not a minor one | Important finding | Pre-existing finding |
  | A minor problem | Nit | Left out |
  | Only the owner can settle it | Finding to check | Finding to check |

- The spec says what "caused" means: the work added the problem, made it worse, or exposed it
  again. The rubric keeps how to spot it, such as a problem in an untouched line being older.
- "Minor" means a note label in the rubric. The rubric owns that judgment (AD-15). The spec needs
  a clear way to point to it.
- The four mark terms just name each mark and point to the FR. They stop restating the rule.
  Today the Nit term misses a minor problem the work makes worse, and the Pre-existing finding term
  covers minor older problems that the rubric drops.
- Two more requirements in the rubric move to the functional spec: a reviewer drops a candidate an
  earlier round already raised (`review-rubric.md` line 255), and a dropped finding goes in the
  result's list of dropped candidates with its reason, so the owner can check the call (lines 89
  to 90). Check whether any item already holds the second.

Not settled here: the rubric's opening describes a purpose reviewer that checks acceptance criteria
and missing tests, as if it exists. It's planned in #141 and the notes, not built. Today nothing
checks those things. Raise with topic 15, or leave to #141.

## Topic 5. What the roles may read is out of step with what they get

Agreed 2026-11-30.

- Add a term **factory standards**, defined without saying how they reach a role, since that has
  changed several times. Draft: "The rules the factory holds a project's work to, such as how its
  docs, tests and PRs are written and checked." Use it in TR-21, TR-22, AD-12, AD-13, AD-14 and the
  Factory plugin term, in place of "the factory's doc standards", "the factory's standards",
  "standards" and "the GitHub standards".
- Keep "doc standards" only where it means the rules for docs.
- Add a TD: every role gets all of the factory standards. "Every role", not a list of roles, since
  all three get them today. AD-14 still says how they reach a role (a skill in the factory plugin).
- Add FR-70's failing acceptance test output to TR-22's list.

For the plan:

- The new TD's Why, agreed: "reading the standards and comparing its work against them helps a
  role's consistency and quality, and nothing so far shows that having all of them hurts. Each
  role's prompt says which ones to read for its task, but the task may need more."
- Check it against CS-9 ("a role gets only the tools its task needs"), which topic 9 may move.

## Topic 6. Behavior the owner sees, written only in the code or outside the specs

Agreed 2026-11-30.

New FRs:

- Project setup and the project checks have a time limit, and one that runs longer counts as
  failed. The FR doesn't state the 10 minutes: the value is a setting, not a requirement. No new
  behavior: it stays one value set by the factory, not per project. Today it's
  `TIME_LIMIT_SECONDS` in `loop/contract.py`, and `project-contract.md` line 35 states the 10
  minutes to projects.
- The issue's comment, when a run ends without a PR, names the run branch.
- The review command's comment names the commit it reviewed, the factory version and the run
  folder.
- Both PR comments name every reviewer, so one that found nothing still shows it ran.
- Only the owner can read a run folder. Why: a transcript can hold a secret. Today a test checks
  the folder's `0o700` under FR-39, whose text doesn't hold the rule. Retarget the test and the
  code comment to the new item. Check that FR-39's accepted gap still reads right without
  carrying the rule.
- When the init script can't set up a repo, it says why. Same split as topic 3: this is the "how
  it's told" item.

New TR:

- The init script refuses a repo with no commits, since its PR needs a branch to merge into. A TR,
  not an FR: Joe sees it as technical. It sits under the FR above.

Technical spec fixes:

- Rewrite TD-9 to cover the commit made when a run ends with no result, which has its own fixed
  message.
- Rewrite TD-14 to say the board code also sets each linked repo's labels.
- Add a code standard for the factory plugin's scripts: Python 3.10 or newer, standard library
  only. CS-7 says only that the other code standards don't apply. Topic 9 also looks at CS-7.

## Topic 7. Items that state two facts, or two items that state one

### Part 1: architecture decisions

Agreed 2026-11-30:

- AD-4 keeps "Python". Strict type checking becomes a code standard. TD-10 and `mypy.ini` cite
  AD-4 for it today, and move to the new CS. AD-4's Why loses its history (topic 10).
- AD-3 keeps only its second sentence: a role may start agents for its own task, but never one
  that does another role's task. AD-2 and AD-3 get rewritten anyway for topic 1's terms.

- Replace AD-11 with a broader AD: each role's task comes from a prompt the factory gives it. No
  role runs one of Claude Code's built-in commands, such as its code review. Not "a prompt the
  factory writes", which reads oddly. Careful: each role runs on Claude Code's own system prompt
  with the factory's prompt added after it (`roles/definition.py`, kept on purpose for Claude
  Code's guidance on its tools), so the AD can't say "no stock prompts". Why: a new version of
  Claude Code can't change what a role does.
- AD-11's other content goes. Road-trip-agent and the move away from the stock review are history
  for the research doc. The rubric labels belong to AD-15. Checking a claim by running code is in
  the rubric. "One review process, not one tuned to each project" is dropped: the rubric already
  says it works for any project.
- AD-15 becomes a TD, since it shapes only the reviewers. It meets FR-27 and topic 4's marking FR.
  It takes AD-11's reason for labels: "a reviewer with a rule for each label marks findings more
  consistently than one that only picks among the marks."

For the plan: AD-2 is where the job term lives, since its "step" is a job. But AD-2 counts the
workflow's own code as a step, and Joe said passing results between jobs isn't a job.

### Part 2: design decisions

Agreed 2026-11-30:

- TD-22 says the reviewers in a round run at the same time. Its Why stays. "No reviewer uses
  another's result" already follows from TR-21's list.
- Split TD-2 into two TDs. One: each review copy has no git history; Why: the implementer's commit
  messages stay out. Two: the review diff is left as changes not yet committed; Why: both
  reviewers' prompts already review the changes not yet committed (`git diff HEAD`), the same case
  as a person checking their own work before a commit, so one prompt covers both.
- Split TD-14 into two TDs. One: the board is set by the factory's own code, not Terraform or
  Pulumi; Why: neither has resources for this kind of board. Two: a board file plus a check mode
  that lists how GitHub differs; Why: the file is what's intended and the board is what's set up,
  so the check can tell them apart. Topic 6 also adds the repo labels.
- Split TD-21 into two TDs, matching the code. One: when none of the init script's PRs is open, it
  makes a new branch named for the time it started, so it never force pushes; Why as today. Two:
  while one of its PRs is open, a second run adds its commits to that PR's branch, not a new PR.
  The second gets no Why at all, and no guessed one: Joe doesn't remember making that choice, and
  there may be no strong reason. A missing Why shows that when he looks at it again, which tells
  him he's free to change it. `specs.md` already says a decision with no Why is one whose reason is
  unknown. Keep the code as it is until something needs it to change.

### Part 3: requirements and standards

Agreed 2026-11-30:

- TR-6 stays. A builder could meet TR-21's list and still resume a session, so it doesn't follow
  from TR-21. Give it a Why, so it isn't flagged again. Draft from Joe: "each round's review looks
  at the work fresh. A reviewer still gets its earlier findings (TR-21), but not the thinking behind
  them. In a resumed session it would remember how it expected a finding to be fixed, and may
  reject a fix that works but isn't the one it had in mind."
- Drop FR-5. FR-26 covers settings from the command as well as the project. "At least 1 round"
  is stated as part of what makes the rounds setting valid, next to FR-32 (how many rounds a run
  gets). Without that, a builder could read 0 rounds as "skip the review".
- FR-54 names the set, not the items: "When the init script runs on a project's repo, it shall add
  each file the repo lacks that the project contract needs." The project contract is the one list
  of what a repo must hold, so a new check needs no edit to FR-54. It gives the "Project contract"
  term its first user (topic 15), and the term may need to move to the functional spec.
- Cut CS-8's sentence about result schemas. The rule covers every tool the factory defines; the
  sentence only names the one where the rule came up. Joe's call.
- FR-28 and FR-29 stay. GEARS writes two branches this way, each with its own While.

## Topic 8. When is a second verb a second behavior?

Agreed 2026-11-30.

- The seven refusals' "and say why": settled in topic 3.
- FR-57 stays as it is. "Change nothing" is what makes it a check mode, so it can't change apart
  from the listing.
- One FR says that when a run opens its PR, the factory posts one comment on it. FR-25, FR-30,
  FR-72, FR-73 and FR-75 each become "the PR's comment shall list ...", the way FR-18 and FR-74
  write lists in the PR's description. Today they read as five comments; the code posts one with
  FR-25's and FR-30's lists.
- Standards: add a test to the GEARS rules in `specs.md`. A second verb is a second behavior when
  it could change on its own, as "say why" did in topic 3. It's part of the same behavior when it
  only limits how the first verb is done, as "change nothing" does in FR-57.

## Topic 9. Items that are the wrong kind, or belong somewhere other than the spec

### Part 1: AD-8, CS-7, CS-9

Agreed 2026-11-30.

- AD-8 stays an AD: picking the model for every role is like picking the language, and as a TD it
  would meet no requirement. Its Why becomes today's reason: "Opus gives the best results, and the
  factory puts results ahead of cost." Today's Why ("made to work before it's made cheaper") is a
  plan.
- Topic 6's new code standard for plugin scripts (Python 3.10 or newer, standard library only)
  replaces CS-7 and takes its Why: the scripts run on other people's machines, with whatever Python
  they have. The other code standards say they're about the workflow's code, so no exception is
  needed.
- CS-9 becomes a TD: a role gets only the tools its task needs. Why: "a shorter list of tools
  means fewer choices for the agent, so it's less likely to be confused, and it can't use a tool it
  doesn't need." Check which requirement it meets.
- No clash with topic 5's TD that every role gets all the factory standards. The standards tell an
  agent how to work as part of the factory. Tools let it act. No standard depends on a tool only
  some roles get, since people's own sessions use the standards too, without the roles' tools.
  Checked: the standards mention only the Read tool's size limit, and "through a tool" as one way a
  task might ask for a report.

### Part 2: decisions carried out in one place in the code

Agreed 2026-11-30.

- Move six TDs into code comments at the one place every case goes through, keeping their Whys.
  The requirements they meet (TR-1, FR-51, FR-58, FR-1) stay in the spec.
  - TD-1 and TD-11: `role_options` in `roles/definition.py`.
  - TD-13: the `Dockerfile`.
  - TD-15 and TD-16: the `WORKFLOW` text in `repo_init/files.py`.
  - TD-21: the init script's PR branch choice in `repo_init/command.py`. Topic 7's split happens
    in the comment, and the second part still gets no Why.
- TD-13 must not name Dust Law, in the spec or in the comment. Its "meets FR-1 for Dust Law and the
  factory's own repo" and its Why get rewritten without naming a project. Its Why also loses its
  plans (topic 10).
- TD-6 stays as it is: the implementer could read the issue number from the run branch's name, so
  the workflow writing the line is a real choice.

### Part 3: TR-16 and TR-19

Agreed 2026-11-30.

- TR-16 and TR-19 become FRs, with new IDs, since the owner sees run branches on GitHub and both
  Whys are about the owner still needing a branch.
- TR-19's FR covers only the branches on GitHub, when the issue is closed. Drop "and on the machine
  the workflow runs on". TR-8 already covers the branch on the machine: removing the working copy
  at the end of the run removes its branch, whether the SFE is a container or plain processes.
  Today, throwing the container away is how TR-8 is met. Agents keep flagging TR-19 because it
  ties the local deletion to the issue closing, when it really happens at the end of the run.
- Nothing deletes run branches on GitHub today. GitHub's "automatically delete head branches"
  setting covers only a merged PR's branch, not a run that ended without a PR or a PR closed
  without merging. Keep the FR, and open a follow-up issue to work out how the factory does it.
  Open it with the spec changes, so it can cite the new FR's ID.

## Topic 10. History and plans in a Why

Agreed 2026-11-30:

- AD-4, AD-8 and AD-11: settled in topics 7 and 9.
- TD-13's comment in the `Dockerfile` (topic 9) gives only the reason: "The projects the factory
  runs on need Node 24 and Python 3.14." It replaces the "(TD-13)" pointer at line 21, which
  already says Debian's nodejs package isn't Node 24. "Sooner" and "later" go.
- TD-16's comment (topic 9) cuts "A token from the App adds an issue to the board, and the issue
  lands in Backlog." It keeps: the token expires within an hour, and no personal token gets copied
  into the repos.
- FR-44's Why becomes: "comparing two runs' transcripts needs the factory version each one ran,
  even for a run that ends early." It drops the claim that the version is named nowhere else.
- TR-28 is deleted. It's the TD from CS-9 (topic 9) applied to one role. That TD says "the tools
  and commands its task needs", so it covers the doc reviewer's shell limit.
- New CS: each tool and permission rule a role gets has a comment that says what part of its task
  needs it. For example, `Bash(git diff:*)`: "reads the review diff". An audit can then check
  each line, and a line with no reason goes.
- FR-58's Why, from Joe: "A PR works on any repo, whether or not its default branch is protected,
  so the init script has one way to add its files. A PR also shows the owner exactly what the init
  script changes."

For the plan:

- Retarget what cites TR-28: the comment in `roles/doc_reviewer.py`, four tests in
  `roles/test_doc_reviewer.py`, and `docs/blueprints/doc-reviewer.md`.
- Add the new comments to every role's tools and permission rules.

## Topic 11. Whys with a part missing

### Part 1: AD-1, AD-7's gap, TD-20

Agreed 2026-11-30:

- AD-1's Why keeps its shell sentence and adds Joe's reason for the SDK: "The owner uses Claude
  Code every day, through a subscription with a set price and a built-in limit. The Agent SDK runs
  Claude Code, so runs use that subscription, and the roles work the way the owner already knows."
- AD-7's accepted gap: "This is accepted while the owner starts each run by hand, since the owner
  then watches each run as it happens." No contrast with runs started some other way, since that
  would describe the future. `running-on-a-project.md` deletes the gap later anyway.
- TD-20's Why: "the board and its owner's issue types belong to the organization, and every repo
  shares them, so they aren't any one repo's setup."

### Part 2: TD-21, TR-10, FR-9

Agreed 2026-11-30:

- TD-21's first part, in its comment: "Force pushing isn't good practice. With a new branch for
  each of its PRs, nothing is ever overwritten, so no force push is needed." "Very sparingly" goes,
  since the item says never.
- TR-10's Why adds: "The implementer's reason is left out, since the author's reasons sway a
  review (TR-21)."
- FR-9's Why loses its third sentence, the advice on weighing a finding against a decision made on
  purpose. The implementer's prompt holds it at "Answering findings", step 2.

## Topic 12. Wording that could be built two ways

The specs read during this topic come from `origin/main`, since the shared checkout is on an older
branch. FR-76 exists only on main.

### Part 1: AD-7, FR-19, FR-51, TR-12

Agreed 2026-11-30:

- AD-7 becomes: "Only the workflow can use the factory's access to GitHub." Reading the public web
  isn't what it's about. What each role may read stays with TR-21 and TR-22.
- FR-19: "each disagreement between a doc and the code that the implementer found and left as it
  was."
- FR-51's condition: "Where the init script's changes to a project's repo have been merged". Issues
  are only added once the init PR merges.
- TR-12: "the implementer shall run the project's checks, and the checks the factory standards give
  for its change." Uses topic 5's term.

### Part 2: TD-12, FR-55

Agreed 2026-11-30:

- TD-12's line becomes "This meets FR-18, FR-63 and FR-76." FR-18 stays, since the code matches
  each declined finding by its ID.
- FR-55 is deleted. A new FR, a limit: "The factory shall add to the board only the issues opened
  in a project's repo after the init script's changes to it are merged, not the issues the repo
  already had." FR-55's Why moves to it. The subject widens from the init script to the factory,
  so it takes a new ID.

## Topic 13. Names and terms

Split into four parts: terms whose definitions are off; terms the functional spec uses but doesn't
define; words that mean two things; facts with no home of their own.

### Part 1: terms whose definitions are off

Agreed 2026-11-30:

- "Owner" means only the person. TD-14 and TD-20 say "the issue types of the organization that owns
  the board". Topic 11's TD-20 Why becomes: "the board and its issue types belong to the
  organization, and every repo shares them, so they aren't any one repo's setup."
- The "Factory version" term is deleted. FR-33 and the other uses mean the same without it.
- New FR: "The factory shall give each run a factory version that names the factory code the run
  used." Why: comparing two runs' transcripts needs the factory each one ran (FR-44's reason).
- New TD: "The factory version is the first 12 characters of the commit of the factory's repo that
  the run's factory comes from." It meets the new FR. Why, from Joe: "the commit says exactly what
  state the factory's code was in when it was built." Carried out in `build-sfe.sh` and
  `run-sfe.sh`. FR-45's Why cites it.
- A second TD: "When a run uses a checkout of the factory's repo, its factory version ends in
  `-local`." Why, agreed with Joe from how the code works: "a run from a checkout may use changes
  not committed, so its commit alone may not name the code it ran. FR-45 keeps those changes."
  (`run-sfe.sh --factory` mounts the checkout as it stands, and adds the suffix every time.)
- "Role": settled by topic 7, which cuts "The workflow starts every role" from AD-3.
- "SFE" becomes "The container a run happens in." "It holds the factory, and the copies of the
  project's repo" goes: a part's term gives only its main job. Topic 1's run term covers the
  review command.
- "Round" becomes: "Each reviewer's review of a run's work, and any answer the implementer gives to
  their findings."
- "Candidate": settled. Main has a "Dropped candidate" term, and topic 4 adds the item that uses it.

### Part 2: terms the functional spec uses but doesn't define

Agreed 2026-11-30:

- "Session" moves to the functional spec's Terms. FR-46 uses it, and the owner knows the word.
- "Run branch" moves to the functional spec's Terms. Topic 6's FR names it in the issue comment.
  FR-34 says "the run branch" in place of "a branch on GitHub".
- "Working copy" stays in the technical spec. FR-38's Why keeps "its copy of the repo".
- New functional spec term: "Docs. A project's specs, blueprints and code comments." Code comments
  count as docs, as the rubric says. The Doc reviewer term becomes "the agent that checks a run's
  docs", or a PR's for the review command.
- New functional spec term: "Blueprint. A plan for building a change to a project, written before
  the code." "Spec" gets no term.

### Part 3: words that mean two things

Agreed 2026-11-30:

- A term's word used in another sense gets named for whose it is, under `project-docs.md`'s "set
  phrase" exception: CS-4 "one test run to the next", TD-16 "each GitHub Actions run" (in its code
  comment), TD-17 "GitHub's Projects permission", FR-51 "GitHub Actions workflows", CS-6 "a person
  reading the PR". The short terms stay. Add to the rule in `project-docs.md`: "A qualified phrase,
  such as 'a GitHub Actions run', counts as a different word."
- No term for the command. FR-1: "When the owner gives the factory a project's repo and an issue
  number, the factory shall start a run on that issue." FR-44 records "what the run was started
  with". FR-1 is the item that changes when something else starts runs. "Review command" stays.
- Two new terms: "Issue label. A GitHub label on an issue or PR." "Finding label. The rubric's name
  for the kind of problem a finding is." Every use says which, such as FR-52's "the factory's issue
  labels". No plain "label".
- TR-10 and TR-20 don't say "mark": "say of each declined finding that it was declined", and the
  same for "not given". Their Whys say "without that".
- FR-28 and FR-76 say "the run's PR", not "the issue's PR".

### Part 4: facts with no home of their own

Agreed 2026-11-30:

- New AD, from the notes entry at `factory-spec-notes.md` line 1343: the factory's repos and its
  board belong to the GitHub organization nimbusscale-org, on GitHub Free. Its Why from the entry:
  GitHub's API lets an App reach only a board an organization owns, and an App's token expires
  within an hour and reaches only the repos it's given. TD-15 and TD-19 cite it instead of each
  restating the plan.
- The functional spec can't cite the AD. FR-51's accepted gap keeps "on GitHub Free", its one
  mention in the functional spec. FR-60 points to the gap: "shall warn the owner that issues opened
  in the repo won't be added to the board, for the reason FR-51's accepted gap gives."
- New AD, from the notes entry at line 1355: one board holds the issues of every project the factory
  runs on. Why, Joe's from the entry: one place to see what's being worked on in every repo, and
  each issue on one board, not two. The `factory` label and the board's views stay in the notes.
- New FR, from the notes entry at line 1422, Joe's wording: "When a run starts on an issue whose
  parent is in Backlog or Ready, the factory shall move the parent to In development." Draft Why:
  "Working on a child is working on its parent, so the parent is in development while any child
  is. It moves only from Backlog or Ready, since a later status, such as Done, is the owner's to
  set." No "first child" condition: the owner may park a parent back in Backlog when no child is
  in progress, and the next child moves it again. A person's session moving the parent goes to
  `github.md`, not the spec. No code does this yet.
- Dust Law and road-trip-agent: settled ("Across topics").

For the plan:

- Delete each notes entry as it moves into the spec, as the notes blueprint says. Line 1422's entry
  keeps only the part about a person's session, until `github.md` holds it.
- When a run counts as started for the parent FR, given topic 3's admission jobs, which leave the
  board alone.
- Open an issue to build the parent move, with the spec changes, citing the new FR's ID. Read
  `github.md` first.

## Topic 14. Section layout

Agreed 2026-11-30. Joe has no strong view: sections are there so agents find the items.

- Functional spec: move FR-26 to F-SEC-2 with the other refusals. Move FR-42 to F-SEC-5 with the
  PR's description. Move FR-43 next to FR-14 in F-SEC-4. FR-5 is dropped (topic 7).
- Technical spec: add a section, "The working copy and run branch", for TR-8, TD-7, TD-8 and TD-9.
  Adding a section changes no section ID. TR-16, TR-18 and TR-19 are already moved or replaced
  (topics 2 and 9).
- No init script section. After topic 9's moves, T-SEC-8 holds only board items (TD-14, TD-17 to
  TD-20), and a new section there would be a split.

For the plan:

- Place each new item from this review by the same rule: the section whose readers need it.

## Topic 15. Copies outside the specs

### Part 1: `project-contract.md`, the README, `board/manual-settings.md`

Agreed 2026-11-30:

- `project-contract.md` keeps its copy, since its readers get the plugin but not the factory's
  specs. It names the items it restates in one HTML comment at its top, not inline:
  `<!-- Restates FR-26, FR-36, FR-37, FR-38, TR-23 and TR-24 for projects, which can't read the
  factory's specs. -->`. The second check found it restates FR-26 and TR-23 too. GitHub doesn't
  render it, and the doc check still finds the IDs, since it scans every file git tracks. Update
  the list for this review's changes, such as topic 6's time limit FR and FR-5's removal.
- Add to the standards: a doc for readers who can't see the specs may restate spec items, and names
  the items it restates in a comment at its top.
- The Project contract term's user: settled by topic 7 (FR-54).
- The README: `run-sfe.sh --review` runs every reviewer on a PR, not "one quality review".
- `board/manual-settings.md`: "Auto-add to project isn't used, since each repo's own GitHub Actions
  workflow adds its issues (TD-15's comment on `WORKFLOW` in `repo_init/files.py`)."

### Part 2: partly built blueprints, the purpose reviewer, FR-74

Agreed 2026-11-30:

- No rule about phases, since a blueprint needn't have them. Joe's idea instead: a blueprint's
  front matter gets an `issues` field listing each issue that follows it, such as
  `issues: [116, 160]`. `blueprints.md` describes the field. `github.md` says whoever opens an
  issue that follows a blueprint adds its number there. Where a blueprint stands is then in its
  issues' states, not in the doc. Retiring can check that every listed issue is closed.
- Fill in the field for each active blueprint.
- The field shows where a blueprint stands. It doesn't stop a built part's text from reading as a
  plan, or copying what's now in the specs. Left as it is: each blueprint says the spec wins. A
  blueprint may only describe something, not the order to build it. The order comes from issues.
  Revisit if stale blueprint text causes a problem.
- Cut the two stale lines as plain fixes, since the blueprint rules already rule out status and
  history: `running-on-a-project.md` line 110 ("Until phase 2 is built ...") and
  `testing-a-run.md` line 78 ("from 3 to 2").
- The rubric's opening keeps the purpose reviewer. #141 builds it soon.
- FR-74's list comes from the implementer's last result. Add FR-74 to TD-4's list. Example: a test
  flagged as wrong in round 1 that passes after a fix in round 2 shouldn't stay in the PR.

## Across topics

- The factory's specs, and its code comments, never name another project, such as Dust Law or
  road-trip-agent. This settles a6#17 in topic 13: they don't get terms, they get cut. Places
  known so far: AD-11 (topic 7), TD-13. Search for others in the plan.

## Eval ideas

Cases worth testing a doc reviewer, the doc curator, or the doc standards skill on:

- FR-28 and FR-29: two branches with one condition turned around are not one fact in two items.
- FR-54: an item that lists other items' IDs instead of naming the set they belong to. The list
  then goes stale when the set grows, as FR-54 did when FR-65 was added. `project-docs.md` says to
  cite a section ID for a group of items, but says nothing for a set that isn't one section. That
  may be a gap in the standards too.
- TR-6: a requirement that looks like it follows from another (TR-21) but doesn't. Its Why should
  stop a reviewer flagging it.
- TD-1, TD-11, TD-13, TD-15, TD-16, TD-21: decisions carried out in one place in the code, which
  belong in a comment there, not in the technical spec.
- AD-11, TD-13: a spec item that names another project.
- TR-28: a requirement that is only a general rule applied to one role, with a Why that just says
  "these are what it needs". Nothing ties each allowed tool to the task that needs it.

## Conflicts to settle

Found 2026-11-30, checking the decisions against each other and against the specs on `origin/main`.
Each needs Joe's call before the plan.

### C1. "When a run starts" now fires on a refused run

Topic 3 puts the admission jobs inside the run, so a refused run has started. Then FR-11 moves the
issue to In development on a refused run, which breaks topic 3's "the issue and the board stay as
they were". The same trigger is on FR-2 (the implementer does the work), FR-67 (the first commit
holds the acceptance tests), TR-16's new FR (a new run branch) and topic 13's parent FR. Topic 13
noted this only for the parent FR. FR-44 (record the factory version and start time) should still
fire at the real start, so a refused run has its record. The refusal items say "refuse to start the
run", which no longer fits a refused run that is still a run.

Also: the testing-a-run blueprint commits the acceptance tests (step 1) before it checks the
acceptance branch (step 2). Topic 3 says every admission job comes first.

**Agreed 2026-11-30: phases.** This changes topics 1 and 3.

- Terms: a **run** is its phases, in order. A **phase** is a set of jobs that do one thing. A
  **job** stays the smallest unit. The spec names only today's phases: admission and
  implementation. Later ones, such as CI or an issue checker, go in when they're built. The idea
  comes from the lanes in the ideation doc's flow.
- Admission ends when the issue moves to In development. A job before that move is admission. A
  job after it isn't. So a future issue checker isn't admission: its open questions are an outcome
  that sends the issue to Needs attention, not a refusal. Today's admission checks are quick and
  done by code, so admission needs no status of its own.
- Topic 3's "admission job" and "production job" go. The admission phase comes first, and a phase
  decides what its jobs' outcomes do. In admission, something out of order refuses the run, and so
  does a job that can't finish. That settles topic 3's open question, and matches `loop/run.py`.
- Topic 1's "Implementation loop" term becomes the **implementation phase**: the implementer's
  work, the rounds and opening the PR. The old term goes. "Round" already names the loop.
- Triggers: FR-44 keeps "when a run starts", so a refused run still records its start. FR-2,
  FR-11, FR-67, TR-16's new FR and topic 13's parent FR fire when the implementation phase starts.
  The refusal items say "refuse the run", not "refuse to start the run". The blueprint checks the
  acceptance branch before it commits the tests.

### C2. Topic 2's one rule bundles two behaviors, and topic 1 keeps IDs it deletes

Topic 2's rule is "when a job can't finish, the factory ends the run and says why". Topic 8's new
test says "say why" is a second behavior, since it can change on its own. Topic 3 split it out of
the refusals for that reason. FR-13, FR-14 and FR-64 already say how an ended run is told.

Topic 1 says FR-7, TR-2, TR-15 and TR-18 keep their IDs. Topic 2 merges them, with TR-24 and TR-29,
into one rule. Still open: is the one rule an FR or a TR, and where do the "can't finish" cases live
so the rule can be built?

**Agreed 2026-11-30: split the rule from its cases.** This changes topics 1 and 2.

- One new FR: "When a job after the admission phase can't finish, the factory shall end the run."
  It doesn't say why it ended. FR-13, FR-14 and FR-64 hold how an ended run is told. In admission,
  a job that can't finish refuses the run (C1).
- One item for each case, saying when a job can't finish. For example: "When a role hands back no
  result, or one that doesn't fit its result schema, the role's job can't finish." Each keeps its
  own Why and can change on its own. The turn cap case is an FR, since the owner sets turn caps.
  The others are TRs.
- The cases replace FR-7, TR-2, TR-15, TR-18, TR-24 and TR-29, and each gets a new ID, since the
  meaning changes (`specs.md`: a changed meaning gets a new ID). Topic 1's "IDs stay" doesn't apply
  to these.
- No single list of cases in one item, since it would go stale when a case is added, as FR-54 did.

### C3. "Fail" means two things

Topic 3 keeps "fails" for a job that can't finish. FR-36 and FR-37 ("the project setup fails", "the
project checks fail"), TR-24, and topic 6's time limit FR ("counts as failed") use it for a command
that exits with an error. In admission that is a refusal. During the rounds a failing check is news
the run acts on (topic 2). Only in the quality reviewer's copy is it a job that can't finish.

**Agreed 2026-11-30: a job aborts, a command fails.** This changes topics 2 and 3, and C2's wording.

- New functional spec term: "**Abort.** A job aborts when it can't hand back its output." C2's FR
  becomes "When a job after the admission phase aborts, the factory shall end the run." Each case
  says when a job aborts, such as "... the role's job aborts."
- "Fail" is only for commands and tests. A command fails when it exits with an error or runs past
  its time limit. What that means depends on the phase: in admission it refuses the run (FR-36,
  FR-37), during the rounds it's output for the implementer, and in the quality reviewer's copy
  the reviewer's job aborts (TR-24's case). FR-36, FR-37 and topic 6's time limit FR keep "fail".
- A job stopped on purpose, such as by the owner, is cancelled, not aborted. Nothing does that
  today, so the spec doesn't say it.
- FR-13, FR-14 and FR-34 fire "when a run ends after the admission phase without opening a PR".

### C4. Topic 13's Doc reviewer term keeps the review command

Topic 13 writes "the agent that checks a run's docs, or a PR's for the review command". Topic 1
drops that clause from every term, since a review of a PR is a run.

**Agreed 2026-11-30:** "**Doc reviewer.** The agent that checks a run's docs." The Quality reviewer
term matches: "The agent that checks whether a run's code works."

### C5. Moving TD-15 and TD-16 to a comment leaves TD-17 to TD-19 pointing at nothing

Topic 9 moves TD-15 and TD-16 into the comment on `WORKFLOW`. TD-17 starts "The App whose token
TD-16 calls for", and TD-18 and TD-19 build on TD-17. Those three are GitHub settings made by hand,
not code, so they can't move into the same comment.

**Agreed 2026-11-30: TD-17 to TD-19 move to the how-to doc.** No exception to topic 9's rule.

- Add a section to `board/manual-settings.md` on the App that adds issues to the board, with what
  TD-17 to TD-19 say and their Whys: the App and its permissions, its install on all the
  organization's repos, and its client ID and key as an organization variable and secret. Widen
  the doc's title, since the App is an organization setting, not a board setting.
- TD-15 and TD-16 move to the `WORKFLOW` comment, as topic 9 agreed. The comment points to that
  section for the App. TD-17 to TD-19 leave the spec. Retarget `files.py:26`, `test_init.py:53` and
  the notes' line 1448.
- Widen the technical spec's opening: a decision carried out in one place lives there, in the code
  or in the how-to doc for a setting made on GitHub by hand. The test stays "carried out in one
  place".
- Joe's reason: a how-to doc is code, in English, that an agent follows.

### C6. CS-7's removal rests on a claim the spec doesn't make

Topic 9 drops CS-7, since "the other code standards say they're about the workflow's code". They
don't: T-SEC-3 opens "How all code is written", and CS-3 and CS-5 read as any code. Without a scope
line, topic 7's strict type checking CS and CS-2 would cover the plugin scripts. `check-code.sh`
cites CS-7 for leaving `plugin/` out.

**Agreed 2026-11-30: the plugin rule is an AD.** This changes topics 6 and 9.

- The plugin rule becomes an AD next to AD-4, not a code standard: "The factory plugin's scripts
  are written in Python 3.10 or newer, using only the standard library." It takes CS-7's Why: the
  scripts run on other people's machines, with whatever Python they have. Like AD-4, it's a choice
  of language for one part. CS-7 is deleted.
- T-SEC-3's opening says its standards are for the workflow's code. Without that, CS-2's 300-line
  limit would cover `check_docs.py`, which has 799 lines. `check-code.sh`'s comment cites the new AD
  in place of CS-7.
- Add to `specs.md`: when a project has parts written to different rules, such as an app and a
  script it gives to other people, the code standards section says which part it covers. A rule
  for another part's code is a decision about that part.
- When the plugin has several code standards of its own, it gets a second code standards section,
  named for it. Not now.

### C7. The new AD from AD-11 sits beside AD-13, which says "only"

Topic 7's new AD: each role's task comes from a prompt the factory gives it, and no role runs a
Claude Code built-in command. It is careful not to say "no stock prompts", since each role runs on
Claude Code's own system prompt. AD-13 says "A role's instructions come only from the factory",
which that system prompt already makes untrue. The two ADs may also be one decision.

**Agreed 2026-11-30: one AD, made true.** This changes topic 7: no new AD replaces AD-11.

- AD-13 becomes: "A role's instructions come only from the factory, apart from Claude Code's own
  system prompt. A project's docs and files are content the role reads." It keeps its ID: the
  meaning is unchanged, and it now admits the system prompt the code already used.
- AD-11 is deleted. Its Why joins AD-13's: a new version of Claude Code then can't change what a
  role does. "Only from the factory" already rules out Claude Code's built-in commands and skills,
  such as its code review, so a separate AD would repeat AD-13.
- Why not narrow AD-13 to the project: the ID check found two places that rely on its "only".
  `roles/test_claude.py:57` checks a role ignores the CLAUDE.md in the folder above the repo, and
  `setting_sources=[]` keeps out the user's settings (`test_run.py:318`). `roles/definition.py:98`
  and `test_run.py:344` load only the standards skill, keeping out Claude Code's bundled skills.
  Neither is the project's files. The other six citations are about the project, and all eight
  stay valid.
- Reword the comment at `roles/definition.py:94` to admit the system prompt.

### C8. Small ones

- Topic 9 words CS-9's TD as "the tools its task needs". Topic 10 needs "the tools and commands its
  task needs", to cover TR-28. Use topic 10's.
- Topic 11 gives TD-20's Why with "its owner's issue types". Topic 13 drops "owner". Use topic 13's.
- Topic 7 puts "at least 1 round" next to FR-32 in F-SEC-3. Topic 14 moves FR-26 to F-SEC-2. FR-26
  and FR-32 also still say "its command sets", which topic 13's FR-1 wording drops.

**Agreed 2026-11-30:** CS-9's TD says "the tools and commands its task needs" (topic 10's
wording). TD-20's Why is topic 13's, with no "owner". "At least 1 round" goes in FR-26's example:
"such as a number of rounds that isn't a whole number of at least 1". FR-26 and FR-32 say "the
number of rounds the run was started with", not "its command sets".

### C9. The review command isn't a run

Found 2026-11-30, while carrying out the plan. C1 made a run its phases, end to end, on an issue.
Topic 1 had said a review of a PR is a run that does only the reviewers' jobs. The review command
has no admission phase and no implementation phase, so it doesn't fit C1's run.

**Agreed 2026-11-30: the review command isn't a run, and has no phases.** It's a way to run the
reviewers' jobs on an existing PR, one made outside the factory. This changes topics 1, 2, 13, C2
and C4.

- **Run** means only a run on an issue: the admission phase, then the implementation phase.
- **Review command:** the factory's command that runs the reviewers' jobs on an existing PR, one
  made outside the factory.
- A job works the same in a run and in the review command. So the abort cases, which say "the job
  shall abort", cover both without naming either.
- Terms for the parts the jobs use describe them by their work, not by who called them. Doc
  reviewer: "The agent that checks the docs in the work it reviews." Quality reviewer: "The agent
  that checks whether the code in the work it reviews works." This replaces C4. SFE, Run folder,
  Role and Workflow keep covering the review command, in their own words.
- Four items name the review command where it does the same as a run, as FR-63 already does:
  FR-44 (record the factory version, what it was started with, and when), FR-45 (keep a factory
  checkout's changes not committed), AD-12 (its own SFE, thrown away at the end), and topic 13's
  factory version FR. TR-26 stays as it is.
- The review command gets its own items for ending early: a setting that isn't valid ends it
  without a review, and so does a job that aborts (replacing TR-27). FR-26 stays for runs. FR-64
  says how the review command tells why.
- Joe's idea, not for now: a name for running jobs outside a run, so any such use is governed the
  same way. Only if a second case comes up.

### C10. An implementer that's done with no change

Found 2026-11-30, while carrying out the plan. When the implementer's first result says it's done
but changes no file, the code ends the run (`NothingToReviewError` in `loop/rounds.py`). No spec
item says so, and none of the abort cases covers it.

**Agreed 2026-11-30: it's one more abort case, a TR with a new ID.** "When the implementer hands
back its result as done without changing any file, the implementer's job shall abort." Its Why,
from Joe: the implementer's whole job is to change files, so a result that says it's done with no
change means it didn't do the work. No new FR: the abort FR ends the run, and FR-13 and FR-14 tell
the owner.

### C11. CS-9 becomes a TR, not a TD

Found 2026-11-30, while carrying out the plan. Topic 9 made CS-9 a TD, and the plan said to cite
the requirement it meets. TR-21 and TR-22 don't fit: they're about what text a role may read, not
what it can do.

**Agreed 2026-11-30: it's a TR, with a new ID, in T-SEC-4.** "The roles shall each have only the
tools and commands their task needs." It states a goal and leaves the how open, so it's a
requirement, and a check of each role's tools against its task tests it. It keeps topic 9's Why. It
cites no FR. A role's result tool is one its task needs, so no special case. TR-28 is deleted, and
what cited TR-28 cites the new TR. This changes topic 9, topic 10 and C8.

### For the plan, not a conflict

Topic 3 asks what an admission job that fails, rather than refuses, does. The code already treats it
as a refusal: a failed clone, or a GitHub error reading the issue, raises `RunRefusedError`
(`loop/run.py`, `run` and `run_in`).
