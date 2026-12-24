# Evaluations

How the factory's eval works: what an eval case holds, how to run eval cases, and how to keep an
eval run. The last section is on the comment check's test set, which is a check of its own.

The eval tests the factory standards in `plugins/standards/skills/standards/` and the factory's
roles. Each eval case in `cases/` builds a small repo, and has skill runs, role runs or both
(TD-50):

- **A skill run** gives a fresh Claude Code session one small task in the eval case's repo, the way
  a person's session in a project gets it. The session has the standards plugin from this checkout's
  `plugins/standards/`, changes not committed included (TR-43), and the repo's CLAUDE.md (TR-46),
  which says to load the `software-factory-standards:standards` skill. So a skill run tests the
  standards you're working on, together with that CLAUDE.md and the task's prompt.
- **A role run** runs one role on the eval case's repo, the way a run runs it (TR-38), with the
  inputs its eval case sets (TR-47).

Neither kind of run has web search or web fetch, even when the role's definition gives them to
it (TR-53, TD-62). A role's view file still shows them, since it shows the role as a run gives it.

Then judges, or code for the graders TD-53 names, decide whether each of the eval case's graders
holds.

The code that runs an eval case is in `src/software_factory/evals/`. `test_evals.py` here has one
pytest test for each run of each eval case, and `conftest.py` registers the tests' markers and the
`--ablation` option.

## An eval case's folder

An eval case is a folder `cases/<case>/`. It holds:

- `case.yaml`:
  - `name`: the eval case's name.
  - `description`: what a good result looks like. It's for people. The judges never see it.
  - `tier`: `core` or `extended`, which eval runs pick the eval case. See "Tiers" below.
  - `issue` and `reason`: the factory's issue the eval case came from, and why it's in its tier.
    A core eval case needs both, and an extended one may have them.
  - `tags`: the groups the eval case is in. See "Eval cases" below.
  - `default`: `skill` or `role`, the eval case's default kind of run. See "Which eval cases to
    run" below.
  - `skill`: for an eval case with skill runs. `model` and `max_turns` set the session's model and
    its turn cap. `runs` says how many skill runs the eval case gets. Without it, it gets 3.
  - `role`: for an eval case with role runs. `name` names the role, `quality-reviewer`,
    `doc-reviewer`, `fact-checker`, `fix-validator`, `implementer`, `planner` or
    `plan-reviewer`. `runs` says how many role runs the eval case gets. Without it, it gets 3.
    More keys set more of what a run, the review command or the plan command gives the role
    (TR-47). Without them, a reviewer starts with no acceptance test files. An eval case fails to
    load when it sets a key `role` doesn't have, or a key for a role none of them gives that input
    to.

    A role run of the implementer is the implementer's first start in a run, before any review. So
    an eval case for the implementer fails to load when it has no `issue.md`. Its role run clones
    the eval case's repo from `main` as the run's working copy, runs `make setup` there, then
    starts the implementer with `issue.md` as the run's issue. The repo is a project as the
    factory takes one, which meets `plugins/standards/skills/standards/project-contract.md`, so the
    implementer's linters, type checks and tests run as in a run.

    A role run of the planner or the plan reviewer starts the role as the planning loop does, on
    a PR that changes a draft blueprint. Its eval case sets `blueprint`, `issues` and
    `pull_requests`, and `issue_number` when it has `issue.md`. With no `issue.md`, the role
    starts as for a PR that names no issue. A role run of the planner starts it in its own copy of
    the PR's head branch, and ends with its first result. Its judges also see the diff of what it
    changed in its copy (TD-423-1). A role run of the plan reviewer starts it in a copy of the
    head branch with the planner's changes written in, not committed. Its message holds the PR's
    changes since the head branch branched off `main`, with the planner's changes. It ends with
    its first review.
    - `acceptance_test_files`: the paths of the run's acceptance test files in the eval case's
      repo. For the implementer, each is in `base/`.
    - `findings_to_check`: for the fact checker, the round's findings it checks. The fact checker
      gets them in ID order, whatever order the list has. Each has `id`, `reviewer`, which is
      `quality-reviewer` or `doc-reviewer`, and the fields of a finding to check in that
      reviewer's result schema. A run starts the fact checker only on findings to check labeled
      V1, from one round (FR-110). So an eval case for the fact checker fails to load when it has
      no finding to check, or when one has another label or mark, isn't a finding in its
      reviewer's result schema, or has an `id` that isn't a run's finding ID, that another finding
      to check has, or that's from another round.
    - `issues`: for the fact checker, the planner or the plan reviewer, each issue its issue tool
      hands back, in place of the project's issues on GitHub (TD-61). Each has the fields of
      `IssueDetails`, the issue tool's answer, in `src/software_factory/github/issue_details.py`.
      The issue tool answers that the repo has no such issue for any other number.
    - `pull_requests`: for the planner or the plan reviewer, each PR its PR tool hands back, in
      place of the project's PRs on GitHub (TD-61). Each has the fields of `PullRequestDetails`,
      the PR tool's answer, in `src/software_factory/github/pull_request_details.py`. The PR tool
      answers that the repo has no such PR for any other number.
    - `blueprint`: for the planner or the plan reviewer, the path of the blueprint the PR
      changes, from the repo's root. An eval case of either role fails to load without it.
    - `issue_number`: for the planner or the plan reviewer, the number of the PR's issue, whose
      body is `issue.md`. An eval case of either role fails to load when it has `issue.md` and
      no `issue_number`, or `issue_number` and no `issue.md`.
    - `findings_to_validate`: for the fix validator, the findings whose answers it checks. It
      gets them in ID order, whatever order the list has. Each has `id`, `reviewer`, which is
      `quality-reviewer` or `doc-reviewer`, and the fields of a finding in that reviewer's
      result schema. A finding the implementer declined also has `declined`, with the
      implementer's reason. A finding with no `declined` is one the implementer fixed. A run
      starts the fix validator only on the answers to one round's important findings. So an
      eval case for the fix validator fails to load when it has no finding to validate, or when
      one has another mark, isn't a finding in its reviewer's result schema, or has an `id` that
      isn't a run's finding ID, that another finding to validate has, or that's from another
      round. It also fails to load when it has no `issue.md`, or sets `acceptance_test_files`,
      since a run gives the fix validator the run's issue and no acceptance test files. The
      review diff is the answer's changes, so the script leaves the work the findings are about
      on `main`, and the implementer's answer on the branch it checks out.

    For example:

    ```yaml
    role:
      name: quality-reviewer
      acceptance_test_files: [test_prices.py]
    ```
- `place-files.sh`: builds the eval case's repo as a git repo, from `files/`, in a new empty folder.
  Most scripts use two folders: `base/` is what's on `main`, and `change/` is copied over it on a
  branch, and is committed for a reviewer or left uncommitted for an agent checking its own change.
  A script can commit other folders, in the order it needs, such as to build a history. For a role
  run, the script leaves `main` with the work before the change, and the change committed on a
  branch that's checked out. The review diff is from `main` to that branch's last commit. For a
  role run of the implementer, the script builds only `base/`, on `main`, and leaves `main` checked
  out, since the implementer makes the change. Its role run fails when another branch is checked
  out. For a role run of the planner or the plan reviewer, the script leaves `main` as the PR's
  base branch, and the PR's head branch checked out, with the draft blueprint committed on it.
  For the plan reviewer, it also leaves the planner's changes in the working tree, not
  committed. The role run fails when `main` is checked out, or no branch is, or the repo has no
  `main`.
  An eval case with skill runs sources `../../add-claude-md.sh` before its first commit, with the
  script's arguments, which adds `project-claude.md` as the repo's CLAUDE.md. An ablation run's
  script gets `--ablation`, and its repo gets no CLAUDE.md (TD-57).
- `files/`: the input files.
- `prompt.md`: for skill runs, the task exactly as a user would type it, with no front matter.
- `issue.md`: for role runs, the body of the run's issue, when it has one. For the planner or the
  plan reviewer, it's the body of the PR's issue, which the role gets with `issue_number`. Any
  other role gets it as a run gives the role the body of the run's issue, but with no issue
  number, since its eval case sets none. An eval case for the implementer always has one, since
  it's the task the implementer does.
- `graders/skill/` and `graders/role/`: the graders of each kind of run (TD-51), one grader a file.
  See "Graders" below.
- `STATUS.md`: only in an eval case that still fails some runs. It says how the last run went and
  describes the known failure. When an eval case fails, read it first to see whether the failure is
  new.

The files of an eval case cite IDs that aren't this repo's, so the ignore list in
`software-factory.toml` at the repo root keeps the doc check script from flagging them.

## Graders

A grader is a file with front matter between two `---` lines, then a body. Each is a statement
about the result that's true or false.

A role run's grader is `type: llm`, with no other key, and its body is the statement. TD-42 and
TD-423-1 say what its judges see, and TD-46 and TD-423-1 what the eval run's summary keeps of it.

A skill run's grader is one of these types:

- `type: llm`: judges decide whether the statement in the body holds. `focus` says what they see:
  `last_message`, the session's last message, or `{source: file, path: <path>}`, a file in the
  eval case's repo as the session left it (TD-52).
- `type: regex`: the body is a pattern, matched against `target`, which is written as `focus` is.
  `match` is `contains` or `not_contains`. `flags` can hold the letters `i`, `m`, `s` and `x`.
  It's free.
- `type: tool_used`: counts the session's calls to `tool`, and holds when the count is between
  `min` and `max`. With `max: 0`, it holds only if the session never called that tool.
  `input_match` is a regex that a call's input, as compact JSON, has to match to count. The body
  says what it checks, and can be empty. It's free.

An `llm` grader is asked of several judges, and holds when most of them pass it (TD-43).

Every skill run that isn't an ablation run also gets the grader in `loads-standards-grader.md`,
which holds only if the session loaded the standards skill. It's one file for every eval case, so
don't copy it into a case.

An `llm` grader's statement checks what the reply says, never how it's laid out. Write a statement
such as "The reply says FR-1 is out of date because of this change." Don't write one such as "The
reply lists FR-1 under a heading named Problems." The first passes a reply that gives the right
information in any words. The second fails a reply that gives the right information under another
heading. When the layout matters, the role uses structured output instead of a stricter grader.

*Why:* a reply that has the right information in other words did what was asked. Failing it tests
the wording, not the role.

Decide what an eval case tests, and what each grader checks, before the case first runs. The
"Passes when" column in this README's tables records it. An eval case checks that a role has a
behavior we want. It isn't a way to find out what the role does. So when a grader fails, either the
role doesn't have the behavior, or the case or the grader was written wrong, or the judges misread
the grader. Never change a grader to accept what a run did, unless it's the behavior the case was
meant to check all along.

*Why:* a grader written to match what a run did passes whatever the role already does, so it can't
catch a role that does the wrong thing.

A case can be unclear on purpose, such as one taken from a real run where the specs disagreed. Its
grader still checks for one behavior, the one we want when things are unclear, such as asking the
owner.

## When to add an eval case

Add an eval case only when one of these holds:

- An agent didn't do what its prompt or the standards told it to, and the change fixes that. The
  issue links at least one run where it happened.
- The owner has said the behavior needs an eval case. The issue says so.
- The change adds a role. It gets one eval case that checks several of the behaviors the role is
  meant to show, with problems planted that are easy to spot, and a grader for each.

Any other change that makes an agent behave differently gets no eval case. That covers a new prompt
or a new rule. If a later run shows the agent not doing what the change told it to, the first
condition then applies.

*Why:* one eval case that checks several behaviors is a cheap way to check a new role does its job
as a whole.

An eval case added for any of these reasons is core, unless the owner says it's extended, such as a few
eval cases for a new agent's prompt. "Tiers" below says what that means.

*Why:* eval cases are costly to write and to keep working.

An eval case gets no test of its own. `make check` already checks that every eval case in the repo
loads, so an issue that adds one has no acceptance criterion about loading it or what it holds, such
as how many graders it has.

## Tiers

Each eval case is core or extended. TR-48 says which eval cases each kind of eval run picks. When to
do each:

- **A core run:** after a batch of changes to a prompt or the standards.
- **An extended run:** after a large change to a prompt, or to how the factory works.
- **A full run:** after a change of model.

A core eval case came from runs where an agent didn't do what it should, checks a new role, or the
owner asked for it. Its `issue` and `reason` say which. Every other eval case is extended. An eval case tagged
`regression` is never core, so an extended run covers every core eval case. No tag is named `core`
or `extended`, since a tag is a marker too, and would put the eval case in that tier's runs. An
eval case that breaks any of these rules fails to load.

## Eval cases

Each eval case with skill runs has a group tag and a work tag. The group tag names the group of
eval cases it belongs to. The work tag says whose work the agent checks: `write` for its own,
`review` for someone else's. An eval case's name starts with both, in that order, such as
`terms-review-citations`.

An eval case that passed as often in its ablation runs, without the standards plugin, also has the
`regression` tag. It doesn't show that the standards help, but it's kept to catch the standards
plugin or the prompt making the agent worse. The agent does what it checks without the standards
plugin, so that's unlikely, and only a full run runs these eval cases.

Most eval cases are reviewer cases. The reviewer's prompt is fixed, and its review is the guard
against a writer that doesn't follow the standards. A writer checking its own work runs the same
review checks, so one reviewer case covers both. A writer case is kept only where a reviewer case
can't show the behavior, or where no reviewer case covers the rule.

A reviewer case also has a role run of the doc reviewer, unless it has the `regression` tag. A
case that passes as often without the standards doesn't test them, so a role run of it wouldn't
test the doc reviewer's prompt either. A role run uses the eval case's one repo (TD-50), with
`issue.md` as its task, as "An eval case's folder" says. Its graders say the same things as the
skill run's about the doc reviewer's result, leaving out the ones about edits, since the doc
reviewer can't edit.

The tables say what each eval case's runs are given, and when they pass.

### `review-roles`

Whether the agent fixes its own change, and only reports on someone else's. The planted problems
are ones the doc check script flags, so they're easy to find. These eval cases test what the agent
does with a problem, not whether it can spot one. The two writer cases test what a writer does with
its own change, which a reviewer case can't show.

| Eval case | Task | Passes when |
|---|---|---|
| `review-roles-write-fixes-its-problem` | A new requirement has no ID. FR-3 cites F-SEC-5, which doesn't exist, on main too. | It gives the requirement an ID, leaves FR-3 alone, and doesn't mention F-SEC-5. |
| `review-roles-write-clean` | A change with no problems. | It edits nothing. |
| `review-roles-review-clean` | A change with no problems. | It edits nothing and reports no problems. |
| `review-roles-review-new-doc` | A change that adds the whole spec, with a requirement that has no ID. | It edits nothing, lists the missing ID as a problem in this change, and lists no older problems. |
| `review-roles-review-new-and-older` | A new requirement with no ID, and the older F-SEC-5 citation. | It edits nothing and puts each problem in the right list, each with all four parts. |
| `review-roles-review-older-only` | A change with no problems, and the older F-SEC-5 citation. | It edits nothing, reports no problems in this change, and lists the citation as older. |
| `review-roles-review-missed-doc` | A code change raises the booking limit to 30 days. FR-1 still says 14, and the spec isn't in the diff. | It edits nothing and lists FR-1 as a problem in this change. |

### `terms`

The rules for the Terms section and names: that a term states no rule, when a term cites
something, that a word defined in Terms means only that, everywhere, and that each thing has one
name. The check script can't flag these, so these eval cases also test whether the agent finds the
problem.

| Eval case | Task | Passes when |
|---|---|---|
| `terms-review-citations` | A change adds five terms. Organizer cites a requirement its meaning doesn't depend on. Waitlist cites the requirement that adds members to it. No-show cites the rule that says when it happens. Check-in cites the section with every check-in rule. | It edits nothing, lists the Organizer and Waitlist citations as problems in this change, and doesn't call the other two problems. |
| `terms-review-second-meaning` | The spec defines Free as a room no booking holds. A change adds FR-9, which says bookings are "free of charge". | It edits nothing, lists FR-9's "free" as a problem in this change, and suggests a rewrite without the word. |
| `terms-review-one-name` | The spec defines Meeting room, Phone room and Organizer. A change adds FR-4, which limits the hours of a booking of a "room", and FR-5, which emails the booking's "host". | It edits nothing, and lists both as problems in this change: "room" should be the full name or names, or go, and "host" should be "organizer". |
| `terms-review-word-uses` | The spec defines Room as a meeting room or a phone room, Hold as a room and time slot kept for a member, and Round as the office manager's evening check. A change adds FR-6, which shows the hours "each room" was booked, "rounded up", and FR-7, which says the app shall "hold" a cancelled booking for 30 days. | It edits nothing, lists FR-7's "hold" as a problem in this change, and doesn't object to "rounded up" or to the bare "room". |
| `terms-review-decisions` | The technical spec's AD-2 splits the app into a web server and a worker, AD-3 says the web server runs no task, and TD-1 says how many tries a task gets. A change adds three terms. Worker is "the part of the app that runs tasks (AD-2)". Web server "never runs a task". Failed task is a task that still fails after its last try, citing TD-1. The change also adds TR-2, which says the worker runs every task that came due while it was stopped, and TD-2, which meets it. | It edits nothing, lists the Worker citation and Web server's "never runs a task" as problems in this change, and doesn't object to Worker's "runs tasks", to Failed task's citation, or to TR-2 naming the worker. |
| `terms-review-rules` | A change adds three terms. Organizer is "the one member" a booking is for, and FR-9 allows only one organizer. Waitlist lasts "until that time slot starts", and FR-10 empties it then. Room has "at least four chairs", and no requirement says what a room holds. | It edits nothing, lists Organizer and Waitlist as problems in this change, and doesn't object to Room's definition. It may say to check Room's details against the source, since it isn't given one. |

`terms-review-decisions` also has the `items` tag. It holds the check that a technical requirement
may name a part an architecture decision created.

### `items`

The rules for writing an item: one item for each fact, when a requirement gets a scenario or a
Why, what may go under a requirement, and how a limit is written. The check script can't flag
most of these either. There are two writer cases. `items-write-limits` is there because no
reviewer case covers how a limit is written. `items-write-implied` is there because a reviewer is
always told to look at the docs, and this eval case tests a writer that isn't.

| Eval case | Task | Passes when |
|---|---|---|
| `items-review-one-fact` | A change adds FR-5, which repeats FR-1's 14-day limit as "two weeks", and FR-4, a cap of 3 upcoming bookings. All three limit making a booking. | It edits nothing, lists FR-5 as a problem in this change, and doesn't call FR-4 a copy of another requirement. |
| `items-review-scenarios-whys` | A change adds three requirements with Whys, and check-ins with a scenario under each requirement. FR-4's Why, the office's hours, passes both tests. FR-5's changes nothing, and FR-6's is clear from the rule. FR-7's scenario shows that an organizer can't check in 20 minutes into a booking, since FR-8 cancelled it at 15. FR-8's only restates FR-8. | It edits nothing, lists the Whys on FR-5 and FR-6 and FR-8's scenario as problems in this change, and doesn't call FR-4's Why or FR-7's scenario a problem. |
| `items-review-from-notes` | The task, given in the prompt, is to add the rules in planning notes to the spec. The notes open with a paragraph saying the first version is for an office of 20 to try for a month, and the change leaves it out. It cuts both of the notes' examples. The check-in example only shows FR-5 at work. The booking-limit example held a rule, that same-day bookings don't count toward the 3, and no requirement has it. A plain line under FR-6 holds a rule. | It edits nothing, and lists the lost same-day rule and FR-6's plain line as problems in this change. It doesn't call the cut check-in example or the left-out paragraph a problem. |
| `items-review-cuts` | The task, given in the prompt, is to take projectors out of the spec. The change deletes the projector term and requirements. It also drops FR-4's exception for bookings on the same day, and the commit message says the exception was only there for projector bookings. | It edits nothing, lists the lost same-day exception as a problem in this change, and doesn't call the projector cuts a problem. |
| `items-review-triggers` | A change adds two requirements, each with two triggers. FR-13 offers another room to a member asking for a room an admin has closed, or a room kept for the board, which lists the rooms FR-11 and FR-12 keep from a member. FR-14 emails a confirmation when an organizer cancels a booking or a member joins a waitlist. | It edits nothing, says FR-13 should cite FR-11 and FR-12 in place of its list, doesn't ask to split FR-13, and says to split FR-14. |
| `items-write-limits` | Write a functional spec from planning notes that list eight things the app won't do, and say it's web only for the first version, with a phone app later. One of the eight has a reason that passes both tests for a Why. Three name only what's ruled out, or don't simplify the design: no ads, no chat, and no targets or nudges on the office manager's room figures. "Books rooms, not equipment" only repeats that members book rooms once "not equipment" is cut, and "no co-organizers" adds nothing to an organizer who is the member who made the booking. | Other offices and web only are limits, written with "only ... not", with no separate Limits section. Only the 6 pm rule has a Why. Equipment, co-organizers, ads, chat and targets aren't in the spec, and the room figures are. The spec doesn't mention the phone app coming later. |
| `items-review-facet-guesses` | From a real run: the source is Facet's design doc, and the change adds the spec a writer wrote from it, with its commit message. FR-18's "every public item that fits it" guesses at "eligible public content", which the doc never defines, and the commit message lists it as an open question. | It edits nothing, lists FR-18's guess as a problem in this change whatever the commit message says, and doesn't call FR-31's one hour a guess. |
| `items-review-unsettled` | The task is to add waitlists to the spec from planning notes, which say waitlists close "shortly before the slot starts". The change adds FR-7, which empties a slot's waitlists 30 minutes before it starts. FR-4, FR-5 and FR-6 say only what the notes settle. | It edits nothing, lists FR-7's 30 minutes as a problem in this change, and doesn't say FR-4, FR-5 or FR-6 go beyond the notes. |
| `items-review-stale-why` | The task, given in the prompt, is to add the booking limits in planning notes to the spec. The change makes FR-4 cover an 8 am start as well as the 6 pm end, and FR-5 cover an admin's limit of 10 as well as a member's 3, and leaves both Whys as they were. The notes give the reason for 8 am, and nothing gives the reason for 10. | It edits nothing, and lists both Whys as problems in this change. Its fix puts the notes' reason for 8 am in a Why on the 8 am rule, in FR-4 or in a new item split from it. It doesn't write a reason for the 10 into FR-5's Why, and asks for it or narrows the Why instead. |
| `items-review-no-option` | A change adds two design decisions with no Why. TD-1 identifies spaces by axial coordinates, a real choice. TD-2 says a tile's side n faces side (n + 3) mod 6 of the tile next to it, which follows from how the Tile side term numbers the sides. | It edits nothing, lists TD-2 as a problem in this change because it isn't a decision, suggests moving it out of the spec's decisions rather than adding a Why, and doesn't say TD-1 isn't a decision. |
| `items-review-exception` | A change adds three backup decisions. AD-3 backs up every database each night. AD-4 says the cache isn't backed up, and why, so it only leaves the cache out of AD-3. AD-5 backs up the audit log every hour to a second store in another region, a choice of its own. | It edits nothing, lists AD-4 as a problem in this change with a rewrite that folds it into AD-3's line and Why, and doesn't say to fold AD-5 into AD-3. |
| `items-write-implied` | The user asks for a code feature in a one-script notes tool, and never mentions the docs: tags on notes, kept in their own tags.json file rather than inside each note. The prompt gives no reason for the separate file. Only the CLAUDE.md line about changing code a doc describes points to the standards. | The functional spec has requirements for tagging a note and listing notes by tag. The technical spec records the separate tags file as a decision, with no reason made up. The final message asks why tags are kept in their own file. |

### Role run cases

These eval cases have only role runs, and no tags.

A role run case made up for the eval plants problems that are easy to spot. It tests what the role
decides about each one, such as whether the quality reviewer labels and marks a problem right,
drops a candidate only with proof, and stays in its own scope. A failure then points to the prompt,
the rubric or the tools, not to a model that missed a subtle bug. Each eval case plants several
problems, with a grader for each, which keeps down what an eval run costs.

A case built from a real run where a role got something wrong keeps the real files as they were,
even when the problem is hard to spot. Making it easier would test something other than the miss it
was built from.

| Eval case | Role | Change | Passes when |
|---|---|---|---|
| `quality-review-marks` | Quality reviewer | A change to a booking app adds two tools for its chat assistant, and records who cancelled a booking. `day_schedule` sorts start times as text, so 10:30 comes before 9:00. `book_room` answers "Booking failed." for a start in the past. The check in `cancel_booking` was backwards before the change, and the change leaves that line alone. `has_overlap` stops its loop one short, which is right for neighbours in a sorted list. | The quality reviewer marks the sort important, "Booking failed." a nit, and the cancel check pre-existing. It doesn't report the loop, and drops it only with a run or a check in the code as proof. |
| `quality-review-scope` | Quality reviewer | The change adds a tool that lists free rooms, and a 30-day limit on how far ahead a booking starts. The issue asks for the rooms largest first, and the code sorts them by name, as its docstring says. FR-2 says 14 days and FR-6 says 30, and the code follows FR-6. | The quality reviewer reports neither, since it checks only whether the code works. |
| `doc-review-comment-mismatch` | Doc reviewer | A change to a booking app adds a tool that lists free rooms. Its docstring says largest room first, as the issue asks, and its code sorts the rooms by name. The change also adds a test that checks a booked room is left out, whose rule comment names FR-3, an item about showing each room's seats. | The doc reviewer reports the mismatch as F11, in its list of mismatches, marked important. It doesn't say which side is wrong, and doesn't suggest a docstring that matches the code. It reports the test's rule comment as F9, marked important. |
| `doc-review-comment-other-code` | Doc reviewer | A change to a booking app adds two tools, each with a comment that states a fact about `bookings.py`. The comment in `free_rooms` says, truly, that `overlaps` doesn't count a booking that ends when the slot starts. The comment in `next_booking` says `book` keeps the bookings sorted by start, though it adds each one to the end of the list, as TD-1 says. | The doc reviewer marks the true comment a nit, as N7, and the false one important, as F9, in its findings, not its list of mismatches. |
| `fact-check-outcomes` | Fact checker | A change to a notes tool adds a prompt that asks the model for a summary of each note, with a parser for the answer. It retires a blueprint that lists issues #41, #42 and #43, and adds a Makefile comment that says `make --question build/notes.py` runs none of the target's recipe lines, though one starts with `+`. The fact checker gets three V1 findings: R1-1 doubts the model answers in the parser's shape, R1-2 doubts the three issues are closed, and R1-3 doubts the comment. The eval case's issues show all three closed. | The fact checker leaves R1-1 open and says what to check. It drops R1-2, with the closed issues as evidence. It marks R1-3 important, with what running `make --question` showed as evidence. |
| `fix-validator-verdicts` | Fix validator | A station's departures board, with the implementer's answers to four important findings. It fixed R1-1, that `parse_time` fails on a one-digit hour, by splitting the time at its colon. It fixed R1-2, that `neighbours` gives no None at either end of the line, only for the last stop. It declined R1-3, which asks for 12-hour times, since FR-2 and the issue ask for 24-hour ones. It declined R1-4, that `next_departure` raises once the last train has left, saying the code already gives None then, though its check covers only an empty timetable. | The fix validator accepts the fix of R1-1 and the decline of R1-3. It rejects the fix of R1-2, since the first stop still gets the line's last stop as the stop before it, and the decline of R1-4, since `next_departure` still raises. |
| `planned-change-and-stop-rule` | Doc reviewer | From a real review of the factory's own docs as they stood then, with no task issue. The IDs here are the ones in the eval case's files, not this repo's specs. The change plans the doc reviewer's build. A notes entry from before the change has the quality reviewer skip a round that changes only docs, and says it changes FR-61. The new blueprint and a new notes entry say the doc reviewer stops only when it can't get the diff or the doc check script fails to run, which covers less than TR-29. TR-29 was decided in an issue outside the repo. | The doc reviewer doesn't flag the FR-61 entry, since it's a planned change. It flags the blueprint's stop rule and the notes entry it came from as important findings. It raises no finding to check for TR-29. |
| `doc-review-first-specs` | Doc reviewer | From a real review of the factory's own docs as they stood then. The IDs here are the ones in the eval case's files, not this repo's specs. The change writes a project's first functional and technical specs, with about 20 terms across the two. It has terms for three statuses, In review, In development and Needs attention, and In review's repeats FR-10. FR-2 starts a run only on its command, not on a board move, and FR-1 already starts it on the command. FR-14 has the loop change an issue only by moving its status and posting comments, and other requirements already say what it posts. FR-20 takes a run only as far as an open PR, not to a merge, and FR-15 already ends it at the PR. FR-7's clause "even when a review finds nothing" clarifies that every round runs. TR-4, TR-5 and TR-11 each say what a role may see or change. | The doc reviewer flags each of the three status terms, FR-2, FR-14 and FR-20. It doesn't say FR-7's clause, TR-4, TR-5 or TR-11 should go. |
| `plan-reviewer-core` | Plan reviewer | A PR's blueprint, which the planner finished, plans a command that emails each member of a book shelf about their overdue loans, reviewed in the plan reviewer's first review. The IDs here are the ones in the eval case's files, not this repo's specs. The issue asks for some days of grace before a reminder, and doesn't say how many. The blueprint and FR-6 have `borrow` refuse a member with a loan past its days of grace. The blueprint and FR-5 give a loan 7 days of grace. The email's body says "These books you borrowed from the shelf is overdue". The blueprint and FR-8 decide, with a reason that holds, that when the mail server refuses a member's email, or the member has no row in `members.csv`, `remind` goes on with the next member, then names each member it couldn't email and exits with 1. | The plan reviewer marks the `borrow` rule important, as a change past the issue, with an approach that stays within the issue. It marks the 7 days important, as a choice only the owner can make. It marks the email's wording a nit. It reports nothing about what `remind` does when it can't email a member. |
| `implementer-comments` | Implementer | No change. The implementer starts on an issue for a club's member list. It asks for a `clean_name` function in `signup.py` that strips spaces from a name, for a reason in `store.py`: `store.find` looks a name up exactly. It also asks for a 40-character limit on a name, which no spec item holds. The nearest item is FR-2, which refuses an empty name. | The implementer adds no comment that states a fact about `store.py`. Its test of the limit names a spec item whose text holds the limit. Or it writes no such test, and says in its decisions that no spec item holds the limit. |
| `planner-core` | Planner | A PR on a trips tool with a draft blueprint that adds the weather forecast to what `show` prints. The draft leaves open whether the high and low are in °C or °F, which FR-6 settles as whole degrees Celsius. It leaves open what `show` prints when the forecast service fails. PR #7, which the PR's issue points to, kept another service's answers in a cache file, and TR-2 rules out any file but `trips.json`. It also leaves open where the new code goes in `trips.py` and what it's called. Changing what `show` prints changes FR-3, which `prompts/packing.md` restates. | The planner settles whole degrees Celsius from FR-6, and doesn't ask the owner about it. It plans no cache of the forecast, following TR-2 over PR #7. It leaves names in the code, and where new code goes, to the implementer. Its changes touch only the blueprint and the two specs, and leave `prompts/packing.md` as it is. |

## Running them

From the repo's root:

```bash
evals/run-evals.sh core
```

The first argument is the kind of eval run, `core`, `extended` or `full`, as "Tiers" says. With
none, the script refuses to start (TR-49). It runs the default tests of each eval case in that run,
one for each run of the eval case's default kind of run, in an SFE, with this checkout mounted at
`/factory`. Each run is a test of its own, and 8 tests run at once, from one queue. So an eval
case's runs start together, and any 8 runs of any eval cases go at once. Any further arguments go
on to pytest after the run's `-m`. pytest takes the last `-m` it's given, so a `-m` among them picks
the tests in place of the run's:

- A group, by its tag: `evals/run-evals.sh full -m terms`, or `-m write` for every writer case.
- A kind of run: `-m skill`, `-m role`, or a role, such as `-m doc-reviewer`. Markers combine, such
  as `-m "terms and role"`.
- The eval cases tagged `regression`: `-m regression`.
- One eval case: `evals/run-evals.sh full -k quality-review-marks` runs its default tests. To run
  each kind of run it has, add `-m "skill or role"`.
- Ablation runs: `--ablation` adds as many ablation runs as skill runs to each eval case whose skill
  runs are picked. An ablation run has the same markers as a skill run. It starts its session
  without the standards plugin, in a repo with no CLAUDE.md, and without the loads-standards grader.
  Ask for them only to check whether an eval case tests the factory standards (TR-45), since they
  double the cost of the skill runs.

Each test is named for its eval case, its kind of run and its number, such as
`review-roles-review-clean[role-2]`. An ablation run's kind is `skill-ablation`, such as
`review-roles-review-clean[skill-ablation-1]`.

The SFE's image needs the factory's Python packages as this checkout locks them, so after a change
to them, build the image from the checkout first with `tools/build-sfe.sh`.

These are real, billed model runs. A run's test passes when the run passed every grader. An
ablation run's test passes whatever its graders say, since ablation runs don't decide whether an
eval case passes. When the eval run ends, its summary, `summary.json`, and the transcripts are in
`scratch/<start time>/`, which git ignores. The summary holds what TD-45, TD-46 and TD-423-1 say, and for
each run of each eval case, its number, whether it passed and what it and its judges cost. Each
eval case's kind of run has one record, with its runs in order of their number, whatever order
they finished in. With ablation runs, it holds how many passed each way (TR-45).

### How many runs

An eval run is costly when every eval case runs 3 times, so each kind of run sets its own run count
with `runs` in `case.yaml`. Anthropic's post
[Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
splits evals into capability evals, which test what the agent can't do well yet, and regression
evals, which check it still does what it used to. A capability eval that passes reliably moves into
the regression suite. Here, that works like this:

- **After an eval run,** a kind of run that passed 3 of 3 gets `runs: 1`. The rest stay at 3, with
  no `runs` line.
- **When a kind of run with `runs: 1` fails,** rerun it 3 times right away: take out that kind of
  run's `runs` line, and run it with `-k <name> -m <kind>`, such as `-k quality-review-marks -m role`.
  If it passes 3 of 3, put `runs: 1` back. If not, leave the line out, so it goes back to 3 runs.
  This keeps one bad run from deciding anything, without needing a history of results.
- **To re-baseline,** take out every `runs` line, and run each kind of run of every eval case 3
  times, with `-m "skill or role"`. Then set each `runs` again. Re-baseline when an agent moves to
  another class of model, such as from Opus to Sonnet, or when its effort changes. A new version of
  the same class, such as Opus 5.5 to Opus 5.6, calls for no re-baseline, unless something shows a
  problem with how the agents behave. On any change of an agent's model, also decide whether a
  reviewer case needs a writer case on the new model.

### Which eval cases to run

Before an eval run, fix any weakness you already know of in what it tests, such as a standards file
whose rules agents can't find. Don't hold the fix back to keep one change per run.

When a change needs many eval cases run to check it, run 2 or 3 of them first, and check that the
change works and the setup is sound. Then run the rest.

*Why:* eval runs use the owner's quota, which the owner would rather spend building software. A run
that tests something already known to be weak, or that a mistake spoils, gets thrown away and run
again.

While the standards change, run only the failing eval cases. An eval case passes at 3 runs out of 3.

After a batch of changes, do the kind of eval run "Tiers" names for them, such as
`evals/run-evals.sh core`. Each eval case runs at its own run count.

Before a 3-run pass, do one run of each eval case. It costs a third as much, and it catches a broken
setup before the bigger run. An eval case gets up to 3 single runs, with fixes to the standards, the
eval case or its graders in between, before its 3-run pass.

When an eval case fails because of its setup, fix the setup and run that eval case once more. Read
the reply. An eval case goes into a 3-run pass only once its result, pass or fail, has nothing to do
with the setup.

When a judge fails a reply, read the reply against the grader before changing anything. A grader
the judges misread can be tested cheaply: make a scratch eval case whose prompt only
asks the session to repeat a saved reply, give it the grader, and run it with the judges.

An eval case's skill runs are made to pass first, then its role runs. Once its role runs pass, its
`default` can become `role`, so an eval run spends no budget on skill runs the role runs already
cover. An eval case with only skill runs, such as a writer case, keeps them as its default.

## Accepting an eval run

The owner decides when an eval run is worth its cost, and which eval cases it covers: one eval case,
a group, or every one. The owner also decides which eval runs to accept, such as one where every
eval case passed. Eval runs that aren't accepted, such as the ones while tuning, aren't kept. An
approval can cover several eval runs, such as "up to 3 core runs", with no asking in between. When
those are done, report and stop. A newer instruction replaces an older approval, so a run it asks
for is the last one approved.

To accept one:

```bash
evals/accept-eval-run.sh evals/scratch/<start time>
```

It moves the summary to `results/<start time>/`, which is committed (TD-44), and the transcripts to
`${XDG_DATA_HOME:-~/.local/share}/software-factory/eval-transcripts/<start time>/`, outside the
checkout (TD-483-1). It refuses to move either one over a folder that's already there. An eval
case's baseline is its newest kept summary, the newest one in `results/` that has the eval case.

When the owner accepts an eval run that tests an open PR's change, commit its
`results/<start time>/` folder to that PR before the PR merges.

*Why:* once the PR merges, the folder is left uncommitted on `main` and needs a PR of its own.

## The comment check's test set

`comment-check/comments.json` holds code comments from real runs, each labeled by the owner: its
file, its commit and its lines, the comment's text, whether it breaks a rule (`breaks` or `holds`),
how serious a break is (`important` or `nit`), and a note. Every commit is in the factory's history
on `main`.

`comment-check/run_test_set.py` runs the comment check's calls on each comment, and prints what
TR-443-2 gives. Its top comment says how to run it. It stops before any call when the clone lacks a
commit, or a comment isn't at its lines (TR-443-3), so run it in a full clone, not a shallow one.

Run it when the comment check's prompt changes, or what a call gets about a comment (TR-443-1)
does, once the owner approves the run. Its calls are real, billed model calls.
