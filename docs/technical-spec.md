# Technical spec

The technical spec: what the system must achieve that a user wouldn't see (`TR`, in GEARS), the
architecture (`AD`) and design (`TD`) decisions, each with its reason, and the code standards
(`CS`), that new code could follow or break from anywhere. A decision carried out in one place
lives in that place instead: in the code, as a comment, or, for a setting made on GitHub by hand,
in the how-to doc for that setting.

## T-SEC-1. Terms

- **Doc check script.** The factory's script that checks a project's docs for the problems in the
  doc standards that code can find.
- **Doc standards.** The rules a project's docs are written and checked by.
- **Result schema.** The shape of a role's result.
- **Review copy.** The copy of the reviewed work that a reviewer works in.
- **Review diff.** The part of the reviewed work that the reviewers review (TR-3, TR-4, TR-25).
- **Role.** An agent that does one task in a run or in the review command.
- **SFE.** The container a run, or a use of the review command, happens in.
- **Workflow.** The code that carries out runs and the review command.
- **Working copy.** The checkout of the project's repo that a run works in.

## T-SEC-2. Architecture decisions

**AD-1.** The workflow is a Claude Agent SDK app.

*Why:* rounds and checked results are too much logic for shell commands around `claude -p`, the
way a shell pipeline grows into a real program. The owner uses Claude Code every day, through a
subscription with a set price and a built-in limit. The Agent SDK runs Claude Code, so runs use
that subscription, and the roles work the way the owner already knows.

**AD-2.** The jobs of a run and of the review command, and the order they go in, are written in the
workflow's code. Each job is done by a role or by the workflow's code. A role does its one task on
its own and hands back its result, and the workflow's code picks the next job from that result.
Passing one job's output to the next isn't a job of its own.

*Why:* an agent may skip a job, do one out of order or stop early, and code can't. Keeping
judgment inside a role's task leaves the models doing the work they're good at, and keeps the rest
of the run predictable.

**AD-3.** A role may start agents for its own task, but never one that does another role's task.

*Why:* an agent can skip a review it's told to start, and the workflow's code can't. An implementer
that briefs its own quality reviewer also tends to explain what it did and why, so the review isn't
fresh.

**AD-4.** The workflow is written in Python.

*Why:* the workflow has no client to share code with, and building it in Python shows the owner
how such a workflow looks in that language.

**AD-16.** The factory plugin's scripts are written in Python 3.10 or newer, using only the
standard library.

*Why:* a plugin script runs on the machine of each person who loads the plugin, with whatever
Python they have, which may be older than the factory's own.

**AD-6.** The workflow is a plain process that any machine can host, such as the owner's computer
or a cloud VM.

*Why:* a local process is quicker to change and try again than a workflow in GitHub Actions.

**AD-7.** Only the workflow can use the factory's access to GitHub.

*Why:* the workflow then decides what each role sees. Keeping text from a role, such as the
author's account from the quality reviewer, is a choice of what the workflow passes in, not a rule
the role has to follow.

**AD-8.** Every role uses Opus.

*Why:* Opus gives the best results, and the factory puts results ahead of cost.

**AD-19.** Every explore agent (TD-35) uses Opus.

*Why:* the reason AD-8 gives for the roles holds for the agents they start. In people's own Claude
Code sessions, the Explore agents that find where a change goes also run on Opus.

**AD-12.** Each run, and each use of the review command, happens in its own SFE, which is thrown
away when it ends.

*Why:* the factory in the SFE stays the same the whole time, so nothing in a project's repo can
change how the factory works, even when the project is the factory's own repo. A project's setup
can install whatever the project needs, and none of it outlives the SFE. The factory standards and
the code that uses them also come in one version.

**AD-13.** A role's instructions come only from the factory, apart from Claude Code's own system
prompt. A project's docs and files are content the role reads.

*Why:* the factory controls how work is done, so a run follows a known version of its prompts and
the factory standards. If a project's files could put instructions into a role's prompt, a team
using the factory could tell the role how to work, not just what to build. The project's CLAUDE.md
also keeps one use, for people working in the repo. Giving each role the factory's own prompt for
its task, not one of Claude Code's built-in commands such as its code review, keeps a new version
of Claude Code from changing the task. Claude Code's system prompt is kept for its guidance on
Claude Code's tools.

**AD-14.** The factory standards reach the roles, and a person's own session in any repo but the
factory's own, as a skill in the factory plugin.

*Why:* a run and a person's session then follow the same standards, found the same way, on any
machine. The factory's own repo is left out because the standards are changed there. A session
there has to read the version on its branch, and an installed factory plugin would be a second copy
that could be older.

**AD-17.** The factory's repos and its board belong to the GitHub organization nimbusscale-org, on
GitHub Free.

*Why:* GitHub's API lets a GitHub App reach only a board an organization owns, and an App's token
expires within an hour and reaches only the repos it's given.

**AD-18.** One board holds the issues of every project the factory runs on, both the ones the
factory works and the ones the owner works by hand.

*Why:* the owner has one place to see what's being worked on in every repo, and each issue is on
one board, not two.

## T-SEC-3. Code standards

How the factory's code is written, apart from the factory plugin's scripts, which follow AD-16.
Examples are given where they help. A standard gets a Why only when its reason isn't clear from it.

**CS-2.** When code goes over a size limit that a check sets, it's split into smaller parts, and
the limit stays the same.

*Why:* the limits keep the code modular. Raising one to fit the code takes that pressure away.

*Examples:*

- A function with too many branches becomes two functions with clear names.
- A file over the line limit becomes two modules, each with one job.

**CS-3.** A fix for a bug comes with a test that fails without the fix and passes with it.

**CS-4.** A test calls an outside service, such as Claude or GitHub, only when it's kept apart
from the tests that run on every commit. The others replace each outside service with a fake.

*Why:* a test that calls Claude costs tokens every time it runs, and its result can change from
one test run to the next.

**CS-5.** Names in code use the specs' terms, such as `ReviewDiff` or `review_diff` for a review
diff.

*Why:* a reader finds the code that carries out a spec item by searching for the item's terms.

**CS-6.** Each role has a view file in the repo that shows the role's model, effort, prompt,
tools, permission rules, turn cap and result schema, and a test fails when the file doesn't match
the code.

*Why:* a change to what a role is given then shows in the PR's diff as text a person reading the
PR can read. In the code, such a change is easy to miss.

**CS-8.** Every field in the input schema of a tool the factory defines for an agent is required,
though a field may allow `null`.

*Why:* an optional field is a sign that a tool is serving two different actions. A tool built for
one action needs everything it asks for, so the agent fills in every field rather than judging
which ones apply. A `null` is still an answer, such as having no reason to suggest.

*Examples:*

- A tool that would need an optional field becomes a tool for each action.
- A result that holds more than one kind of thing gets a list for each kind, which can be empty,
  such as the doc reviewer's findings and its findings to check.

**CS-10.** The code passes a strict type check.

**CS-11.** Each tool and permission rule a role gets has a comment that says what part of the
role's task needs it.

*Why:* a check of a role's tools against its task (TR-36) can then go line by line, and a line with
no reason goes.

*Examples:*

- `Bash(git diff:*)`: reads the review diff.

**CS-12.** A test that needs an SFE built from the change skips unless the environment variable
`FACTORY_CONTAINER_TESTS` is `1`. It carries no pytest marker for that.

*Why:* a run can't build the SFE's image, so its project checks and acceptance tests pass such a
test without running it. When pytest is given one file and a marker leaves out every test in it,
pytest finds no test to run and fails. So an acceptance test file of such tests would fail for the
whole run.

## T-SEC-4. A run's rounds and roles

**TR-1.** The workflow shall act on a role's result only after checking it against that role's
result schema.

**TR-30.** When a role hands back no result, or a result that doesn't fit its result schema, the
role's job shall abort.

**TR-31.** When a role can't do a step its task needs because the factory or the SFE doesn't work
as expected, such as a tool call its permission rules refuse or a command it's told to run failing
to run, the role's job shall abort.

*Why:* a problem that's only logged or written in a PR is seldom seen, so the work would go on as
if the role had done its task. Ending a run shows on the board that the issue needs the owner
(FR-13), and ending the review command says why (FR-64), so the work stops until someone finds out
what's wrong.

**TR-35.** When the implementer hands back its result for the work the issue asks for as done
without changing any file other than the acceptance test files that FR-68 puts back, the
implementer's job shall abort.

*Why:* the implementer's whole job is to change files, so a result that says it's done with no
change means it didn't do the work.

**TR-36.** The roles shall each have only the tools and commands their task needs.

*Why:* a shorter list of tools means fewer choices for the agent, so it's less likely to be
confused, and it can't use a tool it doesn't need.

**TD-26.** Every role gets all of the factory standards. This meets TR-21 and TR-22.

*Why:* reading the standards and comparing its work against them helps a role's consistency and
quality, and nothing so far shows that having all of them hurts. Each role's prompt says which ones
to read for its task, but the task may need more.

**TD-35.** The implementer can start explore agents, which search the working copy and hand back
what they found. This meets TR-36.

*Why:* the implementer starts in a repo it hasn't read, and in people's own Claude Code sessions,
explore agents are how a session in a new repo finds where a change goes. A reviewer starts from
the review diff, which tells it what changed and what to look at. An explore agent hands back a
summary, not the files it read, so a wrong summary could cost a reviewer a finding.

**TR-3.** While a run is in its first round, the review diff shall be the work the implementer did
before that round.

**TR-4.** While a run is in a round after its first, the review diff shall be the changes in the
implementer's answer to the previous round's findings.

*Why:* the first round reviews all the work, so what it doesn't flag needs no more review.

**TR-5.** When the implementer's answer to a round's findings changes no file other than the
acceptance test files that FR-68 puts back, the workflow shall make that round the run's last.

**TR-6.** The reviewers shall each start every round in a new session.

*Why:* each round's review looks at the work fresh. A reviewer still gets its earlier findings
(TR-21), but not the thinking behind them. In a resumed session it would remember how it expected a
finding to be fixed, and may reject a fix that works but isn't the one it had in mind.

**TR-21.** The reviewers shall each have access only to the body of the run's issue, the docs and
code as they stand when the round starts, the round's review diff, its own findings from the run's
earlier rounds, the names of the run's acceptance test files, and the factory standards.

*Why:* the author's reasons sway a review, such as in commit messages, the PR's description or the
implementer's account of its work. A reviewer that reads them may accept a choice because it's
explained, or look only where the author points. A fresh reviewer that couldn't see them has found
bugs the author missed. A reviewer gets only its own earlier findings, since another reviewer's
findings are about what it doesn't check.

**TR-23.** When the quality reviewer's review starts, its review copy shall hold the environment the
project setup builds.

*Why:* the quality reviewer runs the project's code to check a candidate, and the code needs its
environment to run.

**TR-34.** When the project setup fails in the quality reviewer's review copy, the quality
reviewer's job shall abort.

**TD-28.** Each review copy is a git repo with one commit, which holds the docs and code as they
stood before the round's review diff, so it has none of the run's history. This meets TR-21.

*Why:* the implementer's commit messages stay out of the review copy.

**TD-29.** Each review copy holds the round's review diff as changes not yet committed. This meets
TR-21.

*Why:* both reviewers' prompts review the changes not yet committed, the same case as a person
checking their own work before a commit, so one prompt covers both.

**TD-22.** The reviewers in a round run at the same time. This meets FR-61.

*Why:* a round then takes only as long as its slowest reviewer.

**TD-23.** Each reviewer works in a review copy of its own. This meets TR-21.

*Why:* what one reviewer's commands leave in its review copy, such as files the quality reviewer's
tests write, then can't reach another reviewer's review copy. There, `git diff` and the doc check
script would take them for part of the review diff.

**TD-27.** Every reviewer labels its findings with one set of finding labels, each defined once, by
the kind of problem it names. This meets FR-82.

*Why:* a reviewer with a rule for each finding label marks findings more consistently than one that
only picks among the marks. A kind of finding then has one definition, and one way to say why it
was raised, whatever reviewer raises it. Which reviewer checks what is then a matter of which
finding labels each one looks for, so a check can move from one reviewer to another, or to a new
reviewer, without changing what its finding label means.

**TD-34.** The review rubric, which defines the finding labels and how a reviewer picks one, is
part of each reviewer's prompt, not of the factory standards. This meets FR-82.

*Why:* the factory standards are in the factory plugin for the agents in people's sessions too,
and those agents never label or mark findings. A reviewer can also skip a file its prompt tells it
to read, but it can't skip text in its prompt.

**TR-10.** The findings from earlier rounds that a reviewer gets shall say of each declined finding
that it was declined, with no reason.

*Why:* without that, the reviewer raises a declined finding again in every round. The implementer's
reason is left out, since the author's reasons sway a review (TR-21).

**TR-20.** The findings from earlier rounds that a reviewer gets shall say of each finding the
implementer didn't get that it wasn't given to the implementer.

*Why:* without that, the reviewer takes a finding nobody was asked to fix, such as a pre-existing
finding, for one whose fix didn't work. It raises the finding again under a new ID, so the PR's
comment lists the same problem twice.

**TD-12.** The workflow gives each finding an ID made of its round and its place among the round's
findings from every reviewer, such as `R2-3` for the third finding of round 2. This meets FR-18,
FR-63 and FR-76.

*Why:* a reviewer that numbers its own findings starts from 1 again each round, so the same ID
names different findings in the earlier findings the reviewer gets and in the PR's list of
declined findings. The workflow knows the round, so no agent has to keep count. The ID doesn't say
which reviewer a finding came from, since the implementer has no need to know. It has no letter
before the number, so it can't be taken for a finding label.

**TR-22.** The implementer shall have access only to the body of the run's issue, the working copy,
the factory standards, the findings the workflow gives it, each failing acceptance test file with
its output (FR-70), and the web through web search and web fetch.

*Why:* an agent in a run is short-lived and may work on any machine, so anything it needs has to be
written where every agent can read it, not in Claude Code's memory.

**TR-12.** When the implementer finishes the work the issue asks for, or its changes in answer to a
round's findings, the implementer shall run the project's checks, and the checks the factory
standards give for its change.

**TR-13.** When the checks TR-12 calls for find a problem the implementer's change caused, the
implementer shall fix it before it hands back its result, unless the factory standards say the problem isn't the
implementer's to fix.

**TD-3.** The implementer keeps one session for the whole run, and resumes it in each round. This
meets FR-9.

*Why:* handling a finding needs the implementer's own reasons, such as why it made a choice the
finding questions. Without them, a fix can undo a decision.

## T-SEC-10. The working copy and run branch

**TR-8.** When a run ends, the workflow shall remove the run's working copy.

**TR-32.** When a git command the workflow runs fails, the job it runs in shall abort.

**TD-7.** The workflow commits the implementer's changes to the run branch in the working copy.
This meets FR-15.

*Why:* a commit needs no judgment, so the workflow's code makes it (AD-2).

**TD-8.** The workflow makes the commits TD-7 calls for each time the implementer hands back its
result. This meets TR-3 and TR-4.

*Why:* each review diff is then the difference between two commits.

**TD-9.** The message of each commit TD-7 makes is the one the implementer's result holds, except
for the commit of changes that no result holds when a run ends, which has a fixed message that says
so. This meets FR-15 and FR-34.

*Why:* the doc standards put a change's history in its commit message, and only the implementer
knows that history. A run that ends without a result has no message from the implementer to use.

## T-SEC-5. GitHub and the PR

**TD-4.** The implementer's last result holds the text that FR-17, FR-19, FR-20, FR-21 and FR-74
call for, which the workflow puts in the PR's description. So each of the implementer's results
holds that text for its whole change so far, not just for its latest round.

*Why:* only the implementer knows what it changed. A later round can undo an earlier decision,
settle a disagreement, or make an acceptance test the implementer thought was wrong pass, and only
the implementer knows when it has.

**TD-5.** The workflow keeps each declined finding and its reason from every one of the
implementer's results, and lists them in the PR's description. This meets FR-18.

*Why:* a finding declined in an early round isn't in the implementer's last result.

**TD-6.** The workflow writes the line of the PR's description that FR-16 calls for.

*Why:* the workflow already has the issue number.

## T-SEC-6. Outside data

**TR-14.** When the workflow reads outside data other than a role's result, such as a reply from
GitHub or a project's settings, the workflow shall check it against a schema for that data before
acting on it.

**TR-33.** Where a request to GitHub isn't the review command posting its comment (FR-96), when
GitHub's reply to the request doesn't fit its schema, the job that made the request shall abort.

**TD-10.** The schemas that TR-1 and TR-14 call for are Pydantic models.

*Why:* one definition gives both the check and the type the code uses, so the strict type check
(CS-10) knows every field of the data.

## T-SEC-7. The SFE

**TD-24.** The factory version is the first 12 characters of the commit of the factory's repo that
the SFE's factory comes from. This meets FR-92.

*Why:* the commit says exactly what state the factory's code was in when it was built.

**TD-25.** When a run or the review command uses a checkout of the factory's repo, its factory
version ends in `-local`. This meets FR-92.

*Why:* a run from a checkout may use changes not committed, so its commit alone may not name the
code it ran. FR-45 keeps those changes.

**TD-32.** Each role runs as a Linux user of its own in the SFE, and the workflow as another. This
meets AD-7, TR-21 and TR-22.

*Why:* a role's shell can run any command its tool permissions allow. The operating system's file
and process permissions are what stop it reading or changing what isn't its own, such as the
GitHub token in the workflow's process, or another role's working copy or review copy.

**TD-33.** The workflow runs the project's code only as the user of the role whose copy it runs
in, such as the project setup, the project checks, and every git command in the working copy,
since git runs the hooks, filters and other commands that the working copy's git config names.
This meets AD-7 and TR-22.

*Why:* the implementer can change the project's code. Run as the workflow's user, that code could
read the GitHub token from the workflow's process.

## T-SEC-8. The board and the init script

**TD-30.** The board's settings that GitHub's API can set, the organization's issue types and each
linked repo's issue labels are set by the factory's own code, not by Terraform or Pulumi. This
meets FR-11, FR-13, FR-29, FR-85, FR-104 and FR-105, which need the statuses on the board, and
FR-52.

*Why:* neither the Terraform GitHub provider nor the Pulumi one built from it has resources for
this kind of board, so a tool like Pulumi would need custom code making the same API calls, plus
its own state to keep.

**TD-31.** The code TD-30 names sets them from a board file and the statuses, issue types and issue
labels in the factory's config. It's safe to run again, and has a check mode that lists how GitHub
differs without changing anything. This meets FR-11, FR-13, FR-29, FR-52, FR-85, FR-104 and
FR-105.

*Why:* the file is what's intended and committed, and the board is what's set up, so the check can
tell the two apart.

**TD-20.** The init script sets up only the repo it runs on, and leaves the board's own settings
and the organization's issue types to the code TD-30 names. This meets FR-52 and FR-53.

*Why:* the board and its issue types belong to the organization, and every repo shares them, so
they aren't any one repo's setup.

**TR-37.** When the init script runs on a project's repo that has no commits, the init script shall
leave the repo as it is.

*Why:* the init script's PR (FR-58) needs a branch to merge into.

## T-SEC-9. The review command

**TR-25.** While the review command runs, the review diff shall be the PR's changes since its head
branch branched off its base branch.

*Why:* that's the diff GitHub shows for the PR, so the review covers the work the PR would merge.

**TR-26.** While the review command runs, each reviewer shall have access only to what TR-21 lets
it have in a run's first round, with the body of the issue the PR closes in place of the
body of the run's issue, or no issue's body when the PR closes no issue or more than one.
