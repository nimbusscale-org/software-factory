# Functional spec

The functional spec: what the app should do, in the user's terms. Requirements are in GEARS, with
`FR` IDs. It never links to other docs. Other docs, prompts and code point to its IDs.

## F-SEC-1. Terms

- **Abort.** A job aborts when it ends without an output the factory can use.
- **Acceptance branch.** The branch on GitHub that holds an issue's acceptance tests.
- **Acceptance test.** A test of one of an issue's acceptance criteria, written before the
  implementation phase of a run on the issue starts.
- **Acceptance test feedback.** A sign from a run that one of its acceptance tests may be wrong: a
  finding to check about an acceptance test, an acceptance test file the factory put back
  (FR-597-1), an acceptance test the implementer thinks is wrong, or a run refused because an
  acceptance test already passes on the default branch (FR-126).
- **Acceptance test file.** A file on an issue's acceptance branch that holds acceptance tests.
- **Acceptance test writer.** The agent that writes an issue's acceptance tests and pushes them to
  the issue's acceptance branch.
- **Admission phase.** The phase of a run that checks that the issue and the project's repo are in
  order for the run, before the run's other phases.
- **App server.** The owner's server that runs the deployed apps.
- **Blueprint.** A plan for building a change to a project, written before the code.
- **Board.** The factory's GitHub project board.
- **Bug.** Something that would make the system do the wrong thing, or a doc that would lead a
  person or an agent to do the wrong thing. Wording, naming, or a break of a standard that changes
  nothing when the system runs isn't a bug.
- **Check step.** The checks that the factory runs on one of the implementer's results (FR-162).
- **Checks job.** The job in a project's checks workflow with the name the init script gives the
  job that runs the project checks.
- **Checks workflow.** The GitHub Actions workflow in a project's repo at the path where the init
  script adds the workflow that runs the project checks.
- **Clean PR.** A run's PR, where none of FR-29, FR-597-2 and FR-120 applies to the run.
- **Comment line.** A line of a file that holds a comment and nothing else. A line that changes how
  the file is built or run, such as `//go:build ignore`, isn't one, though it starts with a comment
  marker.
- **Compaction window.** The size of context, in tokens, that Claude Code goes by to decide when to
  replace a session's context with a short summary.
- **Context budget.** The tokens of context that an issue's work is sized to fit in the implementer's
  first start.
- **Context used.** The largest input, in tokens, of any one of an agent's own replies in one start or
  resume, with what the reply read from the prompt cache and wrote to it. A reply of a subagent isn't
  one of the agent's own.
- **Continuation.** A resume of a run that opened its PR, to change the run's work as a fix request
  asks.
- **Decision reviewer.** The agent that checks the decisions listed with the work it reviews, and
  the work's changes to protected files.
- **Declined finding.** A finding that the implementer chose not to fix.
- **Deploy workflow.** The GitHub Actions workflow that puts a deployed project's app on the app
  server.
- **Deployed app.** The copy of a project's app that runs on the app server.
- **Deployed project.** A project whose settings file says that its app runs on the app server
  (FR-774-1).
- **Design session.** A session in which the owner settles how a project's UI will look.
- **Doc check script.** The factory's script that checks a project's docs for the problems in the
  factory standards that code can find, and reports each one as a broken rule or as only worth a
  look.
- **Doc reviewer.** The agent that checks the docs in the work it reviews.
- **Docs.** A project's specs, blueprints and code comments.
- **Dropped candidate.** A possible problem that a reviewer or the fact checker looked into and
  didn't keep as a finding, such as one whose claim turned out to be false.
- **End-to-end test.** A test that uses a project's app in a real browser, as a user would.
- **Fact checker.** The agent that finds out the facts outside a project's repo that findings to
  check turn on.
- **Factory.** The app this spec describes, which does a project's work from its issues and docs.
- **Factory standards.** The rules the factory holds a project's work to, such as how its docs,
  tests and PRs are written and checked.
- **Finding.** A problem that a reviewer or the plan reviewer reports in a review.
- **Finding label.** The factory's name for the kind of problem a finding is.
- **Finding to check.** A finding marked as one to check (FR-596-1).
- **Fix request.** What whoever asks for a continuation wants fixed in the run's work, which can be
  more than one problem.
- **Fix validator.** The agent that checks the implementer's answers to important findings and to fix
  requests.
- **Fluke.** A passing failure of a call to an outside service, such as an API error or a network
  drop, other than a usage limit.
- **Implementation phase.** The phase of a run that does the work the issue asks for: the
  implementer's work, the round, the decision reviewer's review with the checks and the answer that
  follow it, opening the PR, and the work of each continuation.
- **Implementer.** The agent that makes a run's changes and handles the findings.
- **Implementer's first start.** The start that begins the implementer's session for the issue's work,
  not a resume or a start for a fix request (FR-806-7).
- **Important finding.** A finding marked as important (FR-596-1, FR-406-30).
- **Init script.** The factory's script that sets up a project's repo for the factory.
- **Issue.** A GitHub issue in a project's repo.
- **Issue label.** A GitHub label on an issue or PR.
- **Issue orchestrator.** A session the owner gives a list of issues to run through the factory.
- **Issue type.** The GitHub issue type an issue has, such as Task or Bug.
- **Job.** One piece of the factory's work, with a set input and output, done by an agent or by
  code, such as the implementer's work on the issue, a reviewer's review or the project setup.
- **Label command.** The factory's command that adds one of the factory's issue labels to a repo.
- **Main session.** A session that isn't a subagent's, such as one the owner starts.
- **Merge queue.** GitHub's queue that tests each PR in it with the latest commits of the branch
  the PR merges into, and merges the PR once its required checks pass.
- **Mockup.** A picture of how a project's UI will look, drawn before the UI is built.
- **Nit.** A finding marked as a nit (FR-596-1, FR-406-30).
- **Operations plugin.** The Claude Code plugin that holds what a person's session uses to operate
  the factory in a repo, such as agents, hooks and MCP servers.
- **Owner.** The person the factory does a project's work for.
- **Page check.** The check that a deployed app's page works in a real browser.
- **Phase.** A part of a run, made of the jobs that do one thing.
- **Plan command.** The factory's command that finishes a draft blueprint in an existing PR.
- **Plan reviewer.** The agent that checks the planner's work on a blueprint.
- **Planner.** The agent that finishes a draft blueprint.
- **PR.** A GitHub pull request in a project's repo.
- **Pre-existing finding.** A finding marked as pre-existing (FR-596-1).
- **Progress comment.** The comment on a run's issue that shows how far the run has got.
- **Project.** A piece of software the factory builds, with its own GitHub repo.
- **Project checks.** A project's own checks of its code, such as its tests and its linter.
- **Project contract.** What a project's repo must hold for the factory to run on it.
- **Project setup.** The steps that build the environment a project's code runs in, such as
  installing its packages.
- **Project tests.** A project's own tests.
- **Protected file.** A file in a project's repo that the project sets as protected (FR-647-1).
- **Quality reviewer.** The agent that checks whether the code in the work it reviews works.
- **Rerun.** Another try at an issue's run, other than a new continuation, that its run supervisor
  makes after the run ends on a fluke, after a fix to the issue's Design section or to an acceptance
  test, after its check confirms a finding to check on the run's PR when the try is a new run
  (FR-761-7), or after the factory refuses a continuation of the run (FR-760-1).
- **Review command.** The factory's command that reviews an existing PR, one made outside the
  factory.
- **Reviewer.** The quality reviewer, the doc reviewer or the decision reviewer.
- **Round.** The reviews of a run's work that FR-600-1 has the factory make, any check the fact
  checker makes of their findings, any answer the implementer gives to their findings, and any check
  the fix validator makes of those answers.
- **Run.** The factory's work on one issue, from its start to its last end. Its phases, in order, are
  the admission phase and the implementation phase.
- **Run branch.** The git branch that holds a run's work.
- **Run folder.** The folder that holds what the factory keeps from one run, or from one use of the
  review command or the plan command.
- **Run supervisor.** The agent that sees one issue's run, and the run's PR, through to merge, for
  the issue orchestrator.
- **Session.** One agent's conversation, with the context it has built up.
- **Settings file.** The file in a project's repo where the project sets the factory's settings.
- **SFE.** A container that a run, a resume of a run, or a use of the review command or the plan
  command, happens in.
- **Standards plugin.** The Claude Code plugin that holds the factory standards.
- **Status command.** The factory's command that moves an issue to a status on the board.
- **Subagent.** An agent that another agent starts from its own session.
- **Test check script.** The factory's script that finds each of a project's tests that doesn't
  name the rule it checks, as the factory standards ask.
- **Transcript.** The record of what an agent was told, each step it took with what came back, and
  what it wrote.
- **Turn budget.** The number of an agent's turns past which the agent has gone off course, or its
  issue may have been too big.
- **Turn cap.** The most turns an agent may take. A turn is one reply from the agent's model, which
  can make several tool calls.

## F-SEC-2. Starting a run and the admission phase

**FR-1.** When the owner gives the factory a project's repo and an issue number, the factory shall
start a run on that issue.

**FR-428-2.** When a run's issue has no issue type, or an issue type other than Task or Bug, the
factory shall refuse the run.

**FR-428-3.** When a run's issue has a sub-issue, the factory shall refuse the run.

**FR-428-4.** When none of the lines of a run's issue's body is the `##` heading of a section that
the factory standards give the body of an issue of its issue type, the factory shall refuse the
run, naming each such section.

**FR-26.** When a setting the project sets isn't valid, the factory shall refuse the run.

**FR-35.** When a project has no functional spec or no technical spec, the factory shall refuse the
run.

**FR-36.** When the project setup fails in the admission phase, the factory shall refuse the run.

**FR-360-1.** When the doc check script, run against the branch the run's PR merges into, reports
a line that FR-166 counts as failing the check step, the factory shall refuse the run in the
admission phase.

*Why:* the check step runs the doc check script against the same branch (FR-162). So a line already
there that fails it would fail each result of the run that doesn't fix it, and such a run would end
without a PR after doing all its work.

**FR-360-2.** When the factory refuses a run under FR-360-1, the reason that FR-122 calls for shall
give each broken rule the doc check script reported, up to the same set number that FR-122 uses for
files, with how many more broken rules there are.

**FR-79.** When the project setup or the project checks that the factory runs go past the
factory's time limit for them, the factory shall count them as failed.

**FR-801-2.** When the project setup that runs in the admission phase adds or changes a file that
the project's repo doesn't ignore, the factory shall refuse the run.

*Why:* a run commits every change in its copy of the repo, so such a file would be committed with
the run's work.

**FR-801-1.** When a project gives the factory no way to run the project checks, the factory shall
refuse the run.

**FR-65.** When a project gives the factory no way to run the project tests one file at a time, the
factory shall refuse the run.

**FR-801-3.** When the factory's look for a way to run the project checks (FR-801-1) or the project
tests (FR-65) adds or changes a file that the project's repo doesn't ignore, the factory shall
refuse the run.

*Why:* the look runs none of the project's checks or tests, but the tool that does it can still
rebuild a file the project generates. The run would commit that file with its work.

**FR-66.** When an issue's acceptance branch adds, changes or deletes a file that's on the project's
default branch, the factory shall refuse the run.

*Why:* the implementer can change only the comment lines of an acceptance test file (FR-597-1). An
acceptance test in a file the project already has would keep the implementer from changing that
file's other tests.

**FR-126.** When an acceptance test file on an issue's acceptance branch passes on the project's
default branch, the factory shall refuse the run.

*Why:* an acceptance test that passes before the work may not check it.

**FR-78.** When a job in the admission phase aborts, the factory shall refuse the run.

**FR-122.** When the factory refuses a run, the factory shall give whoever started the run the
reason, naming the files the reason is about up to a set number, with how many more there are.

**FR-428-1.** When the factory refuses a run, the factory shall give, in the reason FR-122 calls
for, the reason from each check of the admission phase that can run without each check that
refused the run.

*Why:* whoever started the run can then fix every reason, and start the run again once.

**FR-514-1.** When the factory refuses a run, the factory shall make no change on GitHub.

*Why:* the issue stays where the owner put it, with no comment, so whoever started the run can fix
the reasons and start the run again.

## F-SEC-3. How a run goes

**FR-2.** When the implementation phase starts, the implementer shall do the work the issue asks
for.

**FR-67.** Where an issue has an acceptance branch, when the implementation phase starts, the
factory shall make the run's first commit hold the issue's acceptance test files.

**FR-3.** The reviewers shall each be a different agent from the implementer.

*Why:* an author's own check of its work is thin, so a separate reviewer is the real check. That
check is what lets the owner trust work no person watched.

**FR-458-1.** The factory shall give each run one round.

*Why:* a second round's review costs a large share of a run. Most of the bugs in the code that it
finds are fixes that don't fully answer their finding, and the fix validator checks for those
(FR-440-1).

*Accepted gap:* the fix validator doesn't look for new problems. A fix that answers its finding but
breaks other code goes into the PR unreviewed, and so does a new code comment the implementer
writes while fixing another finding. This is accepted for the reason the Why gives.

**FR-528-1.** The factory shall give each agent it starts a turn cap of 150% of the agent's turn
budget, rounded down, each time it starts or resumes the agent.

*Why:* the turn budget only shows that an agent has gone off course, or that its issue may have been
too big. The turn cap is what stops the agent. A start that goes a little past its budget still
finishes, instead of ending the run with no PR and throwing its work away.

**FR-528-2.** The turn budget of each agent the factory starts shall be the one the project sets for
that agent, else the factory's default for it.

**FR-647-1.** The factory shall let a project set which files in its repo are protected.

**FR-99.** When a run or the review command reads the settings a project sets, the factory shall
read them from the commit the work started from, not from the work.

*Why:* the work then can't change the settings it's reviewed with, such as a PR that raises its own
turn budgets.

**FR-80.** When a job after the admission phase aborts, the factory shall end the run.

**FR-81.** When an agent the factory started reaches its turn cap, that agent's job shall abort.

**FR-645-1.** When something the factory depends on doesn't work as expected, and no requirement
says how the factory handles it, the job that needs it shall abort, with what didn't work and why as
its reason.

*Why:* a problem that's only logged or written in a PR is seldom seen, so the work would go on as if
nothing had gone wrong. Ending the run shows on the board that the issue needs the owner (FR-13),
and ending the review command says why (FR-64), so the work stops until someone finds out what's
wrong. One rule for every part means a new part of the factory needs no item of its own to stop
when something it depends on fails.

**FR-162.** When the implementer hands back a result, the factory shall run the check step on the
result before any review of it and before the run's PR opens: the project checks, each acceptance
test file on its own, the doc check script against the branch the run's PR merges into, the test
check script, the check of new spec items' IDs (FR-468-1), and the check of the reasons for
protected files (FR-647-2).

*Why:* otherwise work that fails a check costs a whole round of reviews before the implementer
hears of the failure. After the last round, the step finds anything in the work that doesn't pass,
and gives it back to the implementer to fix before the PR opens.

**FR-165.** When an acceptance test file fails in the check step, the factory shall count the check
step as failing, whether or not the implementer thinks a test in it is wrong (FR-69).

*Why:* otherwise the implementer could call any test it finds hard wrong, and get past the check
step.

**FR-166.** When the doc check script runs in the check step, the factory shall count the check step
as failing on each broken rule the script reports, and on nothing it reports as only worth a look.

**FR-536-1.** When the doc check script finds a citation of a spec ID whose issue number is 0, such
as `FR-0-1`, the doc check script shall treat it as an example and report nothing for it.

*Why:* GitHub never gives an issue the number 0, so no real item has such an ID. Sample text in a
test, a fake or an example can then hold a spec ID that never fails the check and is never tied to
a real item that can change or be deleted.

**FR-682-1.** When a retired blueprint cites a spec ID that the project's specs don't define, the doc
check script shall report nothing for it.

*Why:* a retired blueprint is frozen. Otherwise it would have to be edited each time a spec item it
cites is deleted.

**FR-642-1.** When a file of the project's, in any folder outside the `.claude` folder at the repo's root, that's named
`Dockerfile`, or whose name starts with `Dockerfile.` or ends in `.yml`, `.yaml`, `.toml` or `.ini`,
and that the project's `[check_docs] ignore` setting doesn't match, cites a spec ID that the
project's specs don't define and that FR-536-1 doesn't treat as an example, the doc check script
shall report it as a broken rule.

**FR-169.** When the test check script runs in the check step, the factory shall count the check
step as failing on each test the script flags.

**FR-468-1.** When the check step runs on one of the implementer's results, the factory shall check
that each spec item the run's work adds has an ID made of its prefix, the run's issue number and a
count.

**FR-647-2.** When the check step runs on one of the implementer's results, the factory shall check
that the result gives a reason for each protected file the run's work changes.

*Why:* the factory finds the changed protected files itself, from the work. So an implementer that
changes one without saying so still has to give a reason, and the decision reviewer, or the fix
validator in a continuation (FR-744-13), has one to check.

**FR-794-1.** When the check step fails on one of the implementer's results, the factory shall give
the implementer what failed, with its output and none of a round's findings, as a try outside the
run's rounds, up to 4 tries after its result for the work the issue asks for, after each answer to a
round's findings, and after its answer to the findings that FR-440-4 or FR-590-11 gives it.

**FR-164.** When the check step still fails after the last try that FR-794-1 gives the implementer,
the factory shall end the run, with what failed and its output as the reason.

**FR-811-1.** When the implementer's result for the work the issue asks for, or a try that FR-794-1
gives it after that result, passes the check step, the factory shall start the run's round.

**FR-600-1.** The factory shall have the quality reviewer and the doc reviewer each review the run's
work in the run's round.

*Why:* the doc reviewer checks code comments as well as the specs, so work that changes only code
still has docs for it to check.

**FR-590-3.** While the implementer's last result lists a disagreement under FR-19 or a decision
under FR-20, when the run's round gives the implementer no finding to answer, or the implementer's
answer to the round's findings passes the check step, the factory shall have the decision reviewer
review the run's work.

*Why:* the implementer lists the decisions it made itself, so checking that each one holds is
what's left of a second look at the run's PR. The implementer's answer to the round's findings
often adds a decision, so the decision reviewer reviews the list as it stands after that answer.
When the implementer lists none, the decision reviewer has none of them to check.

*Accepted gap:* a disagreement or a decision the implementer adds or changes in its answer to the
decision reviewer's findings isn't reviewed, for the reason FR-458-1 gives.

**FR-648-1.** While the work a run did before it opened its PR changes a protected file, the factory
shall have the decision reviewer check that the work the run's issue asks for needs the change: that
the issue asks for the change, or that the work the issue asks for can't be done without it.

*Why:* a protected file holds a project's checks or their settings, such as its linter's rules. A
change to one can make work pass a check it should fail.

**FR-648-2.** While a run's work changes a protected file, when the run reaches the point that
FR-590-3's trigger gives, the factory shall have the decision reviewer review the run's work,
whether or not the implementer's last result lists a disagreement or a decision, in the same review
as each one it lists.

**FR-590-11.** When the decision reviewer reports an important finding, the factory shall give the
implementer each such finding, together with the findings FR-440-4 gives it.

*Why:* a run has one round (FR-458-1), so the decision reviewer's findings get the one more answer
that the fix validator's findings get.

**FR-590-12.** When the implementer answers an important finding of the decision reviewer, the
factory shall have the fix validator check the answer, and, when the fix validator doesn't accept
it, make the finding a finding to check, with the fix validator's reason as what to check.

*Why:* the run supervisor then settles a decision the implementer couldn't fix, as it settles any
other finding to check (FR-641-3).

**FR-590-4.** The decision reviewer shall report a disagreement or a decision it reviews as a
finding only when it breaks something the docs, the factory standards or the owner's decisions in an
issue settle.

*Why:* a written rule says what the work should do, so the implementer can fix a decision that
breaks one. The decision reviewer lets a choice that nothing written settles stand, since passing it
between agents only swaps one agent's guess for another's, and the owner has nearly always kept the
implementer's choice.

**FR-167.** Where the run's issue has a parent issue, the doc reviewer shall raise work the run's
work doesn't do as a problem only when the issue asks for that work, or when the run's work makes a
doc false without it.

*Why:* the doc reviewer of a sub-issue sees only that issue, so it can't tell work that's missing from
work another sub-issue of the same parent issue does. Checking that the sub-issues add up to the
whole change is the parent issue's work. A doc the sub-issue's own work makes false is still the
sub-issue's to fix, since no other sub-issue is set to fix it.

*Accepted gap:* a sub-issue can't point to a rule that another sub-issue hasn't merged yet, so it
writes its docs without the pointer. Nothing adds the pointer back once that sub-issue merges. This
is accepted because the reviewer can check only what's false when the work lands. When a sub-issue
needs another sub-issue's doc change, a blocked-by link on the sub-issue avoids the gap.

**FR-596-1.** Where FR-598-1 doesn't apply, the reviewers shall each mark each problem they find, or
make it a dropped candidate, as this table shows, from the kind of problem its finding label names
and whether the reviewed work caused it.

| The finding label names | The work added the problem, made it worse or exposed it again | The problem was there before, and the work left it as it was |
|---|---|---|
| A problem, not a minor one | Important finding | Pre-existing finding |
| A minor problem | Nit | Dropped candidate |
| A possible problem that turns on a fact outside the project's repo | Finding to check | Finding to check |

*Why:* a choice that nothing written settles stands as the implementer made it, listed with the
work (FR-20), so no finding asks the owner to make it.

**FR-598-1.** Where a problem a reviewer finds is in a line of an acceptance test file that isn't
a comment line the factory can tell is one (FR-597-1), and isn't a minor problem that was there
before the work, the reviewers shall each mark it as a finding to check.

*Why:* the implementer can change only the lines of an acceptance test file that the factory can
tell are comment lines (FR-597-1), so only the owner can fix a problem in its other lines. A comment can't weaken a test, so a problem in
a comment line, such as a rule comment that names the wrong spec item, is marked like any other
problem (FR-596-1), and the implementer fixes it. A minor problem that was there before the work is
still dropped, since it isn't worth stopping the issue for.

**FR-84.** The reviewers shall each hand back each of their dropped candidates, with the reason it
was dropped.

*Why:* each reviewer's calls to drop a candidate can then be checked when the reviewers are tuned,
such as a real bug a reviewer dropped as a false claim. The dropped candidates aren't there for the
owner to read on each PR.

**FR-732-1.** When the factory refuses a tool call of an agent it started because of a command that
TD-732-1 refuses, or a `gh` command such an agent runs fails because it has no login, the agent
shall do the step without that command, and stop only when the step can't be done without it.

*Why:* the factory refuses the whole call when any part of it is such a command, and the refusal
doesn't always say which part. `gh` has no login on purpose (TR-732-1), so a login error doesn't
mean that something is broken. An agent that stopped at either one would end a whole run over a
command its task didn't need.

**FR-732-2.** When the quality reviewer can't settle a suspected problem without a command that
TD-732-1 refuses, or without access to GitHub, the quality reviewer shall mark the problem as a
finding to check, with what to check.

*Why:* the fact checker then checks the problem (FR-601-1), and the rest of the review still counts.
A review that skips a whole step looks clean when it isn't, but a problem marked this way is still
seen.

**FR-601-1.** When a review in a round, or the decision reviewer's review in a run, reports a
finding to check whose finding label names a possible problem that turns on a fact outside the
project's repo, the factory shall have the fact checker check the finding before the factory acts on
any finding of the round or of the decision reviewer's review that reported it.

*Why:* a finding to check stops the work until it's settled after the run (FR-29, FR-641-3). An agent with tools
a reviewer doesn't have can find out many such facts, such as by reading a service's docs or by
running the project's code. The fact checker also reads the project's issues, which the quality
reviewer and the doc reviewer can't.

**FR-111.** When the fact checker finds out the fact a finding to check turns on, the fact checker
shall mark the finding, or make it a dropped candidate, as FR-596-1 and FR-598-1 have a reviewer do
with that fact known.

**FR-112.** When the fact checker can't find out the fact a finding to check turns on, the fact
checker shall leave it a finding to check.

**FR-113.** When the fact checker marks a finding to check as an important finding, a pre-existing
finding or a nit, or makes it a dropped candidate, the factory shall count the finding as its review
reported it with that mark, or as that review's dropped candidate, not as a finding to check.

*Scenario:* Given a run where the only finding is a finding to check, when the fact checker marks
it important, then the implementer gets it, and the fix validator checks its answer.

**FR-114.** When a finding the fact checker marked is given to the implementer or printed by the
review command, the finding shall come with what the fact checker ran or read to find out the fact,
and what that showed.

*Why:* the implementer, or the PR's author, sees what the fact checker found, not only the
reviewer's doubt.

**FR-23.** When a review in a round reports an important finding, the factory shall give the
implementer only the round's important findings and nits, not its pre-existing findings.

*Why:* a pre-existing finding is about code the issue didn't ask to change. Each fix of one widens
the change.

**FR-9.** When the implementer gets findings from a round, the implementer shall fix each one or
decline it with a reason.

*Why:* the implementer owns the work, and a review is feedback to it. A finding can be wrong, and
then the implementer declines it.

**FR-440-1.** When the implementer's answer to the findings of the run's last round passes the
check step, the factory shall have the fix validator check the implementer's answer to each of that
round's important findings.

*Why:* otherwise the answer goes into the PR with nothing checking it, such as a fix that covers
only part of its finding.

**FR-440-2.** The fix validator shall accept a fix only when it solves the problem its finding
raised, in every case the finding covers.

**FR-440-3.** The fix validator shall accept a decline only when its reason holds, such as when the
finding is wrong, or the issue doesn't ask for the work.

**FR-440-4.** When the fix validator's first check doesn't accept the implementer's answer to a
finding, the factory shall give the implementer each finding whose answer it didn't accept, with
the fix validator's reason.

**FR-440-5.** When the implementer's answer to the findings that FR-440-4 gives it passes the check
step, the factory shall have the fix validator check the implementer's answer to each of those
findings again.

**FR-440-6.** When the fix validator's second check doesn't accept the implementer's answer to a
finding, the factory shall make the finding a finding to check, with the fix validator's reason as
what to check.

*Why:* the implementer has had the fix validator's reason once, so a further try is unlikely to
help. An answer the fix validator still doesn't accept can leave a real problem in the PR, so the
owner looks at it before the PR merges (FR-29).

**FR-597-1.** When the implementer changes an acceptance test file, other than by adding, removing
or changing lines that the factory can tell are comment lines in each version of the file that has
them, the factory shall put the whole file back as the run last took it in, from the acceptance
branch (FR-67, FR-744-2) or from a commit on the run branch that the run didn't make.

*Why:* a comment can't weaken a test, so the implementer can fix a wrong comment in an acceptance
test, such as a rule comment that names the wrong spec item. Any other change could weaken the
test, so when the factory can't tell a line is a comment line, the file goes back.

**FR-69.** When the implementer thinks an acceptance test is wrong, the implementer shall say which
test and why.

**FR-108.** When an acceptance test file's run after one of the implementer's results adds or
changes a file that the project's repo doesn't ignore, the factory shall count the acceptance test
file as failing.

*Why:* the implementer's work can be what makes the test leave the file, so the implementer gets a
try to fix it (FR-794-1), where ending the run would give it none.

**FR-109.** When an acceptance test file's run after one of the implementer's results adds or
changes a file that the project's repo doesn't ignore, the factory shall put back each such file as
the run's last commit has it.

*Why:* a run commits every change in its copy of the repo, so the file would otherwise be committed
with the run's work.

## F-SEC-4. The board, the issue and the run branch

**FR-11.** When the implementation phase starts, the factory shall show on the board that the issue
is being worked on.

**FR-157.** When a run's admission phase ends without refusing the run, on an issue whose parent
issue is in Backlog or Ready on the board, the factory shall move the parent issue to In
development.

*Why:* working on a child is working on its parent, so the parent is in development while any child
is. It moves only from Backlog or Ready, since a later status, such as Done, is the owner's to set.

**FR-429-1.** When a run's admission phase ends without refusing the run, the factory shall add the
`factory` issue label to the run's issue.

*Why:* the label marks the issues that have gone through the factory, so the owner sees at a glance
which have and which haven't.

**FR-87.** When the implementation phase starts, the factory shall put the run's work on a new run
branch, not on one an earlier run made.

*Why:* a run then never has to delete or overwrite an earlier run's branch, which might still be
needed.

**FR-603-2.** While none of FR-29, FR-597-2, FR-120 and FR-603-3 applies to a run, when the run
opens its PR, the factory shall show on the board that the run's PR is open with nothing in it for
the owner to settle.

**FR-603-3.** While the description of a run's PR lists a decision under FR-21 or a criterion
under FR-590-2, when the run opens its PR, the factory shall show on the board that the issue
needs the owner before work on it can go on.

**FR-29.** While a run has a finding to check, when the run opens its PR, the factory shall show on
the board that the issue needs the owner before work on it can go on.

**FR-597-2.** While the factory has put back one of a run's acceptance test files (FR-597-1), when
the run opens its PR, the factory shall show on the board that the issue needs the owner before
work on it can go on.

*Why:* the factory threw away a change the implementer made to the file, and only the owner can
make such a change stand. The owner doesn't read every PR, so the list in the PR's comment
(FR-597-3) alone is easy to miss.

**FR-120.** While the implementer thinks one of a run's acceptance tests is wrong (FR-69), when the
run opens its PR, the factory shall show on the board that the issue needs the owner before work on
it can go on.

*Why:* the implementer can change only the comment lines of an acceptance test file (FR-597-1), so
only the owner can fix a test that's wrong. The owner doesn't read every PR, so the list in the PR's
description (FR-74) alone is easy to miss.

**FR-76.** While a run has a finding to check, when the run opens its PR, the factory shall post a
comment on the issue that says the run's PR waits on the owner because of the findings to check,
links the PR, and gives each finding to check by its ID, where it is and what it says.

**FR-590-5.** While the description of a run's PR lists a decision under FR-21 or a criterion under
FR-590-2, when the run opens its PR, the factory shall post a comment on the issue that lists each
such decision and criterion, and links the PR.

*Why:* the owner doesn't read every PR, so what's left for the owner goes on the issue.

**FR-13.** When a run ends after the admission phase without opening a PR, the factory shall show
on the board that the issue needs the owner before work on it can go on.

*Accepted gap:* when the factory itself stops partway, such as when its machine shuts down, the
board still shows the issue as being worked on. This is accepted because whoever started the run
sees when it stops, and the issue's next run supervisor resumes the stopped run (FR-653-2).

**FR-14.** When a run ends after the admission phase without opening a PR, the factory shall post a
comment on the issue that gives the reason.

**FR-43.** When a run ends after the admission phase without opening a PR, the comment that FR-14
calls for shall name the run's run folder.

**FR-597-4.** Where a run has acceptance test files, when the run ends after the admission phase
without opening a PR, the comment that FR-14 calls for shall list each acceptance test file the
factory put back (FR-597-1).

**FR-86.** When a run that ends after the admission phase without opening a PR puts its run branch
on GitHub, the comment that FR-14 calls for shall name the run branch.

**FR-34.** When a run ends in the implementation phase without opening a PR, the factory shall put
the run branch on GitHub.

*Why:* the factory can run on any machine, not only the owner's, so nothing kept on the machine is
sure to be there later.

**FR-100.** When the factory can't put a run's run branch on GitHub, the comment that FR-14 calls
for shall say that the run branch isn't on GitHub, and why.

*Why:* without the run branch on GitHub, the run's work may be lost, for the reason FR-34 gives.
The owner needs to know that, rather than look for the branch.

**FR-160.** When a run ends after the admission phase, the factory shall give whoever started the
run the link to the run's PR, if the run opened one, and the reason, if a problem ended the run.

**FR-161.** When the factory can't post the comment that FR-14 calls for, or can't show on the
board what FR-13 calls for, the reason that FR-160 calls for shall say so, and why.

*Why:* whoever started the run would otherwise look for a comment or a status that isn't there.

**FR-745-1.** When a run's admission phase ends without refusing the run, the factory shall post
the run's progress comment on the run's issue.

*Why:* a run can go for an hour or more, and the Claude mobile app shows no output of the command
that started it. A comment that the factory's code keeps up to date shows the owner how far the run
has got, with no model call.

**FR-745-2.** The progress comment shall list the run's admission phase, and each check step and
agent's job of the run that has started, in the order they started, with when each one started, when
it ended and how it ended, as a few words or a count and never a finding's text.

**FR-745-9.** The progress comment shall name each of the implementer's jobs by what the job
answers: the issue's work, a failed check step, the round's findings, the findings of the fix
validator and the decision reviewer, or a fix request.

**FR-745-10.** While a job that FR-745-2 has the progress comment list is going, when the run stops,
the progress comment shall show the job as stopped, at the latest once the run is resumed.

**FR-745-11.** Where a time in the progress comment, or in a line FR-745-7 calls for, is on a later
day than the run's start, the factory shall give its date too.

**FR-745-3.** When a job that FR-745-2 has the progress comment list starts or ends, the factory
shall update the progress comment.

**FR-745-4.** When a run that has a progress comment ends, the factory shall update the progress
comment to say how the run ended, with a link to the run's PR, or the first line of the reason the
run ended without one, or both when a continuation ended before its change was on the run's PR.

**FR-745-12.** When a run that has a progress comment is stopped with Ctrl-C, the factory shall
update the progress comment to say that the run stopped.

**FR-745-6.** When the factory can't post or update the progress comment, the factory shall carry
on with the run.

**FR-745-7.** When a run's admission phase, or a job that FR-745-2 has the progress comment list,
starts or ends, the factory shall print a line that says so, with the time, for whoever started the
run.

**FR-745-8.** The factory shall give the times in the progress comment, and in the lines FR-745-7
calls for, in the time zone the project sets, else in the factory's default time zone, which a line
printed before the factory has read the project's settings, or when one of them isn't valid, is in
too.

**FR-430-1.** When an issue is closed, the factory shall delete on GitHub each run branch of the
issue's runs and the issue's acceptance branch.

*Why:* the owner closes an issue on purpose. A status can change by mistake, such as an issue moved
out of its status and back, and a branch deleted on that could still be needed.

## F-SEC-5. The PR

**FR-15.** When a run's last round has ended and the implementer's last result has passed the check
step, the factory shall open a PR for the run's work.

**FR-603-1.** The description of a run's PR shall name the run's issue with `Part of #<number>`
when the description lists a decision under FR-21 or a criterion under FR-590-2, and with
`Closes #<number>` otherwise.

*Why:* an issue is done only when nothing it asks for is left open, not when a PR for it merges. The
PR can merge before the owner settles what it lists, and a merge that closed the issue would leave
what it lists unseen.

**FR-590-1.** Where the default branch of the run's project requires the merge queue, when the run
opens a clean PR, the factory shall have GitHub add the PR to the merge queue once the PR's required
checks pass.

*Why:* a run's PR then merges at the least cost. Only what has to be settled before the merge holds
it up, and what the owner can settle after it, such as a decision written with no reason (FR-21),
doesn't. The merge queue tests the PR with the latest commits of the branch it merges into, so two
PRs that each pass their checks can't break that branch once both merge.

**FR-17.** The description of a run's PR shall say in a few plain sentences what the run changed.

**FR-18.** The description of a run's PR shall list each declined finding, with the reason it was
declined.

**FR-19.** The description of a run's PR shall name each disagreement between a doc and the code
that the implementer found and left as it was, by the doc item's ID and the code.

**FR-20.** The description of a run's PR shall list each decision the implementer made on a point
the issue and the docs left open, with the text it's about, what was unclear and the decision.

*Why:* the implementer has no one to ask during a run, so it decides each open point itself, and
the list is what lets those decisions be checked.

**FR-647-3.** The description of a run's PR shall list each protected file the run's work changes,
with the implementer's reason for the change.

**FR-33.** The description of a run's PR shall name the run's factory version (FR-92).

**FR-21.** The description of a run's PR shall list each decision from the issue or the docs that
the implementer wrote into a spec with no reason, as a question for the owner that quotes the
decision and suggests a reason where the implementer has one.

**FR-590-2.** The description of a run's PR shall list each acceptance criterion in the run's issue
that the implementer couldn't meet, or couldn't show it met, with why.

*Why:* the implementer knows where its work fell short, so its own list is how a criterion the run
left reaches the owner.

**FR-74.** The description of a run's PR shall list each acceptance test the implementer thinks is
wrong, with the implementer's reason.

**FR-42.** The description of a run's PR shall name the run's run folder.

**FR-89.** When a run opens its PR, the factory shall post one comment on the PR.

**FR-25.** The comment on a run's PR (FR-89) shall list each nit and pre-existing finding the
implementer didn't get.

**FR-30.** The comment on a run's PR (FR-89) shall list each of the run's findings to check, with
what to check.

**FR-448-1.** The comment on a run's PR (FR-89) shall list each important finding the fix validator
checked, apart from one that FR-440-6 or FR-590-12 makes a finding to check, with whether its last
check accepted the implementer's answer, and its reason.

**FR-597-3.** Where a run has acceptance test files, the comment on the run's PR (FR-89) shall list
each acceptance test file the factory put back (FR-597-1).

**FR-528-3.** The comment on a run's PR (FR-89) shall list each time the factory started or resumed
an agent that took more turns than its turn budget, with the agent, its turn budget and the turns
it took.

*Why:* a start past its turn budget shows that the agent has gone off course, or that its issue may
have been too big. When many runs go past it, the budget or the guidance for sizing an issue needs to
change.

**FR-806-1.** When the implementer's first start used more context than the context budget, the
comment on the run's PR (FR-89) shall say so, with the context budget and the context the start used.

*Why:* an issue is sized to fit the implementer's context, so when many runs go past the context
budget, the guidance for sizing an issue needs to change.

**FR-90.** The comments that the factory posts on a PR, other than the one FR-744-5 calls for, shall
each name every reviewer that reviewed the work.

*Why:* a reviewer that found nothing then still shows that it ran.

**FR-62.** Where a comment that the factory posts on a PR lists a finding, the comment shall name the
reviewer or the plan reviewer it came from.

*Why:* the owner tunes each reviewer from what it reports, and reads the reviews on the PR, often
away from the machine that holds the run folder.

**FR-121.** The factory shall give the finding labels the fact checker gives, and what the fact
checker ran or read and what that showed, only in what it gives the implementer and the fix
validator, in what the review command prints and in the run folder (FR-63), not in any comment it
posts.

*Why:* no one looks for them on GitHub. They're used from the run folder, to check how the agents
behave.

## F-SEC-6. The run folder

**FR-39.** The factory shall make each run's run folder in the folder the owner sets for run
folders, else in the factory's default folder for them.

*Accepted gap:* the run folder is only on the machine the run was started on, unlike the run's work
(FR-34). A transcript holds what each command an agent ran printed, which can include a secret, so
the factory doesn't put it anywhere others could read it.

**FR-91.** The factory shall make each run folder readable only by the owner.

*Why:* a transcript can hold a secret.

**FR-40.** The factory shall write each step of an agent's transcript to the run folder as the
agent takes it.

*Why:* the owner can then read a run that's still going. A run that stops partway, such as when its
machine shuts down, still leaves the transcripts up to where it stopped.

**FR-46.** The factory shall list in the run folder each time it started or resumed an agent, in
order, with which agent it was, its transcript, how it ended, the turns it took, and the tokens its
session had used with each model and what they had cost by the end of that time.

*Why:* the owner compares runs by what they used, such as what a change to the factory did to a
run's cost, or the average cost of a PR. Those comparisons can only be made later if each run's
token and cost detail is kept as it runs.

**FR-528-4.** The factory shall list in the run folder, with each time it started or resumed an
agent (FR-46), that agent's turn budget.

**FR-806-2.** The factory shall list in the run folder, with each time it started or resumed an
agent (FR-46), the context the agent used.

**FR-806-3.** The factory shall list in the run folder, with the implementer's first start (FR-46),
the context budget.

**FR-806-7.** The factory shall count as the implementer's first start the earliest start of the
implementer for the issue's work that has a context used, not an earlier one with none.

*Why:* a resumed run starts the implementer in a new session when the run folder holds no transcript
of the one that stopped, so a run can have more than one such start. One with no context used, such
as one that failed before its first reply, did none of the work, so it says nothing about the issue's
size.

**FR-753-1.** The factory shall list in the run folder, with each time it started or resumed an
agent (FR-46), the fix request the agent worked on, or that it worked on none.

*Why:* a continuation's agents are in the same list as the agents of the issue's work, and the
comment FR-744-14 is about covers the continuation alone.

**FR-709-1.** Where the owner doesn't choose the factory code that a run or the review command uses,
the factory shall use the newest published version of the factory when the run or the review command
starts.

*Why:* otherwise a run uses whatever factory code is on the machine, which can be old without anyone
noticing. Every published version is good to use, so once a run starts, it never waits for a newer
one. The issue orchestrator waits for one before the run starts, only in the case FR-714-1 gives.

**FR-92.** The factory shall give each run, and each use of the review command, a factory version
that names the factory code it uses.

*Why:* comparing two runs' transcripts needs the factory code each one ran.

**FR-44.** When a run or the review command starts, the factory shall record in its run folder its
factory version, what it was started with, and when it started.

*Why:* comparing two runs' transcripts needs the factory version each one ran, even for a run that
ends early.

**FR-429-2.** When a run ends, the factory shall record in its run folder how it ended, the reason if
it was refused or a problem ended it, and whether each change the run's end made on GitHub, such as a
comment or a status, got through. How it ended is one of: refused, ended without a PR, opened its PR,
put a continuation's change on its PR, or ended before a continuation's change was on its PR.

*Why:* whoever started the run, such as an agent that sees the run through to merge, then learns
from one place what happened to it.

**FR-45.** Where a run or the review command uses a checkout of the factory's repo with changes not
committed, the factory shall keep those changes in its run folder.

*Why:* the factory version names only the checkout's commit (TD-24), so without the changes nobody
could tell later what factory code was used.

**FR-63.** The factory shall keep in the run folder of each run, and of each use of the review
command, what each reviewer handed back from each review, and what the fact checker handed back
from each check, with the ID of each finding and the reviewer it came from.

*Why:* the owner uses the reviews to tune the reviewers and for evals, and to see what each
review found.

**FR-448-2.** The factory shall keep in the run folder of each run what the fix validator handed
back from each check.

*Why:* the PR shows only each finding's last verdict (FR-448-1). The owner tunes the fix validator
from both checks.

## F-SEC-11. Resuming a run

**FR-381-1.** When the owner gives the factory a project's repo and an issue number to resume, the
factory shall resume the issue's newest run on the machine the factory runs on.

*Why:* a run that stops partway has already spent time and tokens on its work. A new run would
throw that work away and pay for it again. A resume keeps it.

**FR-381-2.** When the factory resumes a run, the factory shall keep what each of the run's jobs
that finished handed back, and carry on each job that didn't finish, other than one that FR-744-12
has it leave.

**FR-381-3.** When the factory resumes a run, the factory shall put the run's further work on the
run's own run branch.

*Why:* one branch for one run's work keeps a resume simple. No extra branches pile up to be deleted,
and when a resumed run stops again, there's no question of which branch holds its latest work.

**FR-381-12.** When the factory is asked to resume a run that it has resumed before, the factory
shall resume the run as FR-381-2 says.

*Why:* a run can stop more than once, such as on the usage limit and then again when its machine
stops. The work done between the stops is worth keeping as much as the work before the first one.

**FR-381-4.** When the factory is asked to resume a run on an issue that has no run on the machine,
the factory shall refuse the resume.

*Accepted gap:* a run whose machine is lost, or whose run folder is gone, can't be resumed, and a
new run does its work again. This is accepted because a resume on another machine isn't expected to
be needed.

**FR-381-13.** While the issue's newest run on the machine has opened its PR and has no continuation
that stopped partway, when the factory is asked to resume a run on the issue with no fix request, the
factory shall refuse the resume.

**FR-381-5.** While the issue's newest run on the machine is still going, when the factory is asked
to resume a run on the issue, the factory shall refuse the resume.

*Why:* two runs working in the same files would undo each other's changes. Each run's agents would
find changes they didn't make, fight over them, and lose track of their own work.

**FR-381-6.** Where the issue's newest run on the machine used a checkout of the factory's repo,
when the factory is asked to resume a run on the issue, the factory shall refuse the resume.

*Why:* resuming a run that used a checkout would add complexity that isn't worth it. A checkout is
used only to try a change to the factory. The stops worth resuming, most of them on the usage
limit, happen in runs that do a project's work.

**FR-381-7.** When the factory refuses a resume, the factory shall give whoever asked for it every
reason it refused the resume.

**FR-381-8.** When the factory resumes a run, the factory shall use the factory code the run
started with.

*Why:* newer factory code can't be trusted to carry on what older code started. A prompt could
change partway through an agent's session, or the newer code could fail to read what the older
code recorded, and the run would fail or go wrong partway.

**FR-381-14.** When the factory is asked to resume a run whose factory code isn't on the machine,
the factory shall refuse the resume.

**FR-381-9.** While a run hasn't opened its PR, or has a continuation whose change isn't on its PR,
when the factory resumes the run after its admission phase had ended, the factory shall show on the
board that the issue is being worked on.

*Why:* any other run has no work left, so nothing in its resume would move the issue on again.

**FR-744-1.** When the factory is asked for a continuation, the factory shall give the run's
implementer the fix request to answer.

*Why:* a new run for a small fix pays for the whole issue's work again, and loses what the run's
reviews already had fixed.

**FR-744-17.** When the implementer gets a fix request, the implementer shall fix each problem it
gives, or decline the problem with a reason.

**FR-744-2.** Where the issue has an acceptance branch, when a continuation starts, the factory shall
take into the run's work each of the issue's acceptance test files that the acceptance branch has
added, changed or deleted since the run last took them, as the acceptance branch then has it.

*Why:* a wrong acceptance test can be what the continuation is for, and its fix is on the acceptance
branch. A file the acceptance branch hasn't changed is left alone, since the implementer can have
fixed a comment line in it (FR-597-1).

**FR-744-18.** When an acceptance test file that FR-744-2 has the factory take in would add, change
or delete a file that's on the project's default branch, the factory shall end the continuation.

*Why:* the reason FR-66 gives for refusing a run holds here too.

**FR-744-19.** When a continuation takes in an acceptance test file under FR-744-2, or one that a
commit the run didn't make changed on the run branch, the factory shall stop counting the file as one
it put back (FR-597-1).

*Why:* someone has since settled what the file holds, so the change the factory threw away no longer
waits for the owner.

**FR-744-3.** The factory shall handle the implementer's answer to a fix request as it handles the
implementer's answer to one important finding of the run's round (FR-794-1, FR-440-1, FR-440-4,
FR-440-5, FR-440-6).

**FR-744-21.** The fix validator shall accept the implementer's answer to a fix request only when,
for every problem the fix request gives, it would accept the fix under FR-440-2, or the decline under
FR-440-3 for a reason other than that the issue doesn't ask for the work.

*Why:* a fix request can ask for something the issue's body doesn't, such as what the owner found
missing in the PR.

**FR-744-16.** The factory shall have only the fix validator check a continuation's work once it
passes the check step, with no round and no review by the decision reviewer.

*Accepted gap:* nothing reviews a code comment, a disagreement under FR-19 or a decision under FR-20
that a continuation adds, for the reason FR-458-1 gives.

**FR-744-13.** When the changes that a continuation would put on the run's PR change a protected
file, the fix validator shall accept the implementer's answer to the fix request only when what the
fix request asks for needs that change.

*Why:* a change to a protected file can make work pass a check it should fail (FR-648-1), and the
decision reviewer doesn't check a continuation's work (FR-744-16).

**FR-744-15.** When the last check of the implementer's answer to a fix request ends, the factory
shall put the continuation's work on the run's PR, whether or not the fix validator accepted the
answer.

**FR-744-20.** While the run's PR isn't open, when the factory is about to put a continuation's work
on it, the factory shall end the continuation, with that as the reason.

**FR-744-4.** When the last check of the implementer's answer to a fix request ends, the factory
shall bring the description of the run's PR up to date with the implementer's last result.

**FR-744-5.** When the last check of the implementer's answer to a fix request ends, the factory
shall post a new comment on the run's PR that gives the fix request, how the implementer answered
it, and whether the fix validator's last check accepted the answer, with the fix validator's reason.

**FR-744-14.** The comment that FR-744-5 calls for shall list, for the continuation alone, what
FR-597-3 and FR-528-3 have the comment on a run's PR (FR-89) list.

**FR-744-6.** When a continuation has brought the run's PR up to date, the factory shall do what
FR-29, FR-76, FR-120, FR-590-1, FR-590-5, FR-597-2, FR-603-2 and FR-603-3 have it do when a run opens
its PR, by all that the run then has, such as a finding to check from before the continuation.

*Why:* the factory can't tell whether an earlier finding to check still holds. Counting each one keeps
the PR from merging on its own while one of them may.

**FR-758-1.** While the run's PR isn't a clean PR, when a continuation has brought the PR up to date,
the factory shall turn off the PR's auto-merge on GitHub.

*Why:* the PR can have been clean when the run opened it or when an earlier continuation ended, and
GitHub then still merges it on its own once its checks pass (FR-590-1). The owner would have no chance
to settle what the PR waits on.

**FR-744-10.** When a continuation ends before its change is on the run's PR, the factory shall do
what FR-13, FR-14, FR-43, FR-161 and FR-597-4 have it do when a run ends without opening a PR, with a
link to the run's PR in the comment that FR-14 calls for.

**FR-744-11.** When a continuation ends before its change is on the run's PR, the factory shall leave
the run branch on GitHub as it was.

*Why:* the run branch is the PR's branch, so a change put on it that nothing has checked could merge
with the PR.

*Accepted gap:* the unfinished change is only on the machine the run ran on. This is accepted because
only that machine can resume the run (FR-381-4), and a continuation is for a small fix.

**FR-744-12.** While a run has a continuation that stopped partway, when the factory is asked for
another continuation of the run, the factory shall carry on none of the stopped continuation's jobs.

*Why:* a resume can't always finish the stopped one, such as when its work still fails the check step
after the last try (FR-164). The run's PR could then never be continued again.

**FR-744-22.** While a run has a continuation that stopped partway, when the factory is asked for
another continuation of the run, the factory shall count the stopped one's fix request as part of the
latest one, which decides where the two disagree.

*Why:* the stopped one's problem is still there, and its half-done changes can still be in the run's
work, so they're answered and checked too.

**FR-744-7.** While the issue's newest run on the machine has no open PR, when the factory is asked
for a continuation of the run, or to resume one that stopped partway, the factory shall refuse it.

**FR-744-8.** Where the issue's newest run on the machine used factory code that can't carry out a
continuation, when the factory is asked for a continuation of the run, the factory shall refuse it.

*Why:* a continuation uses the factory code the run started with (FR-381-8), so newer factory code on
the machine doesn't help.

**FR-381-10.** When the factory resumes a run, the factory shall record in its run folder when it
resumed the run.

**FR-745-5.** When the factory resumes a run that has a progress comment, the factory shall carry on
the same progress comment, with when it resumed the run, the line of each job from before the resume
as it was when the run stopped, and a new line for each job the resume carries on.

**FR-381-11.** When a run ends because a call the factory made to Claude reached the usage limit of
the owner's Claude subscription, the reason the factory gives for the end shall say which limit it
was and when it resets.

*Why:* whoever started the run decides from it whether to wait and resume. A limit that resets
within hours is worth waiting for, and one that resets days later may not be.

## F-SEC-7. Reviewing a PR outside a run

**FR-600-2.** When the review command is called with a project's repo and a PR's number, and no
reviewer, the review command shall review the PR's work with the quality reviewer and the doc
reviewer.

*Why:* work done outside the factory, such as in the owner's own session, then gets the same review
as a run's work.

**FR-590-6.** Where the PR's description lists a decision under the heading `Decisions on open
points`, when the review command is called with a project's repo and the PR's number, and no
reviewer, the review command shall have the decision reviewer review the PR's work too.

*Why:* the reason FR-600-2 gives holds for the decision reviewer.

**FR-170.** When the review command is called with a project's repo, a PR's number and a reviewer,
the review command shall review the PR's work with only that reviewer.

*Why:* it checks one reviewer's behavior on a real PR without paying for the other reviewers'
reviews.

**FR-168.** While the review command runs, the doc reviewer shall follow FR-167 with the issue the
PR closes in place of the run's issue, and as for an issue with no parent issue when the PR closes
no issue or more than one.

**FR-116.** When a review in the review command reports a finding to check that FR-601-1 would have
the fact checker check in a run, the review command shall have the fact checker check it before the
review command's review ends.

*Why:* it makes the checking automatic. The tokens are spent either way, by the fact checker or by
the PR's author checking it.

**FR-48.** When the review command's review ends, the review command shall print the findings that
FR-23 would give the implementer after a round with the same findings.

*Why:* the PR's author starts the review command, and fixes or declines each of these findings, as
FR-9 has the implementer do.

**FR-377-1.** Where the review command reviews a PR with only one reviewer (FR-170), the review
command shall say that only that reviewer reviewed the PR's work, both in what it prints under FR-48
and in the comment that FR-49 calls for.

*Why:* nobody then reads a review with one reviewer as a full review.

**FR-117.** When the review command's review ends, the review command shall print each finding to
check that the fact checker left a finding to check (FR-112), with what to check.

*Why:* the PR's author can then try to settle it with what the fact checker doesn't have, such as
asking the owner, or a call to Claude the owner approves.

**FR-49.** When the review command's review ends, the review command shall post a comment on the
PR that lists what FR-25 and FR-30 list for a run, from its review, with the findings it printed in
place of the ones the implementer got.

**FR-93.** The comment that FR-49 calls for shall name the commit the review command reviewed, its
factory version (FR-92) and its run folder.

**FR-96.** When the review command can't post the comment that FR-49 calls for, the review command
shall print the comment, with the reason it couldn't be posted.

*Why:* the review took minutes, so its findings are kept even when GitHub fails.

**FR-94.** When a setting the project sets isn't valid, the review command shall end without a
review.

**FR-95.** When a job in the review command aborts, the review command shall end without a review.

**FR-64.** When the review command ends without a review, the review command shall say why.

## F-SEC-10. Planning a blueprint

**FR-406-1.** When the plan command is called with a project's repo and a PR's number, the plan
command shall have the planner finish the draft blueprint the PR changes, in the PR.

*Why:* most issues are either small and clear, or large and already follow a blueprint, so planning
each issue costs more than it saves the implementer. Planning a blueprint once is spread over every
issue that builds it.

**FR-406-2.** When the PR the plan command is called with changes no blueprint, or more than one,
the plan command shall end without planning.

*Why:* the planner has to know which blueprint to finish.

**FR-406-31.** When a setting the project sets isn't valid, the plan command shall end without
planning.

**FR-406-3.** The planner shall change only the blueprint the PR changes and the project's specs.

*Why:* the factory standards put some of the decisions a plan makes in the specs, such as a
requirement, which goes in a spec before the code exists.

**FR-406-4.** The planner shall settle each point the draft blueprint leaves open.

**FR-406-28.** The planner shall make the technical decisions the blueprint's build needs.

**FR-406-29.** The planner shall rewrite each part of the draft blueprint that isn't clear.

**FR-406-5.** The planner and the plan reviewer shall each count a choice as settled only where the
docs as the PR's head branch holds them before the planner's changes, the factory standards or the
owner's decisions in an issue settle it.

*Why:* an issue, a PR or a comment on GitHub can hold an approach the owner later turned down.

**FR-406-6.** When the planner lacks something it needs to finish the blueprint, such as a choice
only the owner can make, the plan command shall end.

**FR-406-7.** The plan reviewer shall be a different agent from the planner.

*Why:* the reason FR-3 gives for the reviewers holds for the plan reviewer.

**FR-406-8.** When the planner hands back the blueprint as finished, the plan reviewer shall review
the PR's changes to the blueprint and the specs against what FR-406-5 counts as settled.

**FR-406-9.** When the plan reviewer reviews the PR's changes, the doc reviewer shall review them
as it reviews a round's work.

*Why:* the doc reviewer already checks the docs against the factory standards, so the plan reviewer
can keep to the plan itself.

**FR-406-10.** When the plan reviewer reviews the PR's changes, the plan reviewer shall report each
problem it finds as a finding, with its reasons and any approach it suggests in its place.

**FR-406-30.** The plan reviewer shall mark each finding it reports as important or as a nit.

*Why:* the same marks as the reviewers' give one language for both kinds of review.

**FR-406-11.** While the plan command hasn't ended under FR-406-15, when the plan reviewer reports a
finding, or the doc reviewer reports an important finding or a finding to check, the factory shall
give the planner each finding from both reviews, other than the doc reviewer's pre-existing
findings.

*Why:* a plan is cheap to change, so the planner sees the plan reviewer's nits too, and decides
what to do with each one. A pre-existing finding is about doc text the PR didn't change.

**FR-406-12.** When the planner gets findings, the planner shall take or decline each one, with a
reason for each important finding and each finding to check it declines.

**FR-406-13.** When the planner answers the findings from the first review, the plan reviewer and
the doc reviewer shall each review the PR's changes a second time.

**FR-406-14.** When the plan reviewer reviews the PR's changes a second time, the plan reviewer
shall pass them, unless they break or leave out something that FR-406-5 counts as settled, other
than in a nit, or hold a choice that only the owner can make.

*Why:* the planner owns the plan. Where two choices are both reasonable, passing them back and
forth between two agents only swaps one agent's guess for the other's, so the planner's choice
stands. A nit isn't worth stopping the plan for.

**FR-406-15.** When the plan reviewer doesn't pass the PR's changes the second time it reviews
them, the plan command shall end.

**FR-406-16.** When the plan reviewer and the doc reviewer report no finding in the first review
that FR-406-11 gives the planner, the factory shall count the blueprint as ready.

*Scenario:* Given a first review in which the plan reviewer reports no finding, when the doc
reviewer reports two nits, then the planner doesn't run again, the blueprint is ready, and the
comment that FR-406-18 calls for lists the two nits.

**FR-406-17.** When the plan reviewer passes the PR's changes the second time it reviews them, and
the planner has answered each finding it got from that review, the factory shall count the
blueprint as ready.

**FR-406-32.** When the plan command ends after the planner has handed back a result, the plan
command shall push the planner's changes to the PR's head branch.

*Why:* the owner sees how far the blueprint got even when it isn't ready, and runs the plan command
again once the owner has answered.

**FR-406-18.** When the plan command ends after the planner has handed back a result, the plan
command shall post a comment on the PR.

**FR-406-19.** The comment that FR-406-18 calls for shall say whether the blueprint is ready.

**FR-406-33.** The comment that FR-406-18 calls for shall list each of the planner's decisions on
the blueprint's open points, with the text it's about, what was unclear and the decision.

**FR-406-20.** Where the plan command ended under FR-406-6, the comment that FR-406-18 calls for
shall give the planner's questions for the owner.

**FR-406-21.** Where the plan command ended under FR-406-15, the comment that FR-406-18 calls for
shall give the plan reviewer's reasons.

**FR-406-22.** The comment that FR-406-18 calls for shall list each finding the planner declined,
with its reason.

**FR-406-34.** The comment that FR-406-18 calls for shall list each finding the planner didn't get.

**FR-406-23.** When the plan command can't post the comment that FR-406-18 calls for, the plan
command shall print the comment, with the reason it couldn't be posted.

**FR-406-24.** When a job in the plan command aborts, the plan command shall end.

**FR-406-25.** When the plan command ends, the plan command shall say whether the blueprint is
ready, and why not when it isn't.

**FR-406-26.** The factory shall do for each use of the plan command what FR-39, FR-40, FR-44,
FR-45, FR-46, FR-91, FR-92, FR-99 and FR-709-1 call for in a run.

**FR-406-27.** The factory shall keep in the run folder of each use of the plan command what the
planner, the plan reviewer and the doc reviewer each handed back.

*Why:* the owner tunes the plan reviewer from what it raised and which blueprints it didn't pass,
such as a plan reviewer that sends the owner choices the planner had already made with a reason.

## F-SEC-8. Joining a repo to the factory

**FR-50.** When the init script runs on a project's repo, the init script shall add the standards
plugin to the repo's `.claude/settings.json`.

*Why:* the owner sets a repo up in one step, not by adding the standards plugin and then doing the
rest. A Claude Code plugin can't run anything when it's installed, so the standards plugin alone
can't set the repo up. A hook that checks at the start of every session would run in every session
in every repo, for a step that happens once.

**FR-689-8.** When the init script runs on a project's repo, the init script shall add the
operations plugin to the repo's `.claude/settings.json`.

**FR-689-9.** When the init script runs on a project's repo, the init script shall set the repo's
`.claude/settings.json` to update the factory's plugins automatically.

*Why:* a run uses the newest published version of the factory. Instructions from an old plugin could
use the factory in a way that version doesn't support.

**FR-689-10.** When the init script runs on a project's repo, the init script shall set the repo's
`.claude/settings.json` to allow an agent to run `gh pr merge`.

*Why:* an agent often knows the code better than the owner, and one that stops to ask holds up the
work while the owner is away.

**FR-689-11.** When the init script runs on a project's repo, the init script shall set the repo's
`.claude/settings.json` to have Claude Code ask the owner before an edit to that file or to a file
in `.claude/hooks/`.

*Why:* a change to one of these files can affect sessions on the machine before any PR merges.

**FR-51.** Where the init script's changes to a project's repo have been merged, when an issue is
opened in the repo, the factory shall add the issue to the board.

*Accepted gap:* on GitHub Free, a private repo's GitHub Actions workflows can't read the
organization's secrets, so the factory can't add the repo's issues to the board. This is accepted
because the init script warns the owner when it sets up a private repo (FR-60).

**FR-97.** The factory shall add to the board only the issues opened in a project's repo after the
init script's changes to it are merged, not the issues the repo already had.

*Why:* the init script is meant for a new repo. In a repo that already has issues, nobody knows what
state they're in, and they may need other work before the factory can take them, such as being
rewritten in the shapes the factory standards give. Sorting them out is done in an interactive
session.

**FR-52.** When the init script runs on a project's repo, the init script shall give the repo the
factory's issue labels, in place of GitHub's default issue labels.

**FR-53.** When the init script runs on a project's repo, the init script shall link the repo to
the board.

**FR-54.** When the init script runs on a project's repo, the init script shall add each file the
repo lacks that the project contract needs.

**FR-56.** Where a part of a project's repo is already set up as F-SEC-8 asks, when the init script
runs on the repo, the init script shall leave that part as it is, without failing on it.

**FR-721-1.** When the init script changes a project's `.claude/settings.json`, the init script
shall leave each line it doesn't have to change as it is.

*Why:* a project's formatting check can fail on a line whose layout the init script changed, and the
init script's PR then can't merge until someone puts the line back. The PR also shows the owner only
what the init script set up.

**FR-721-2.** When the init script adds text to a project's `.claude/settings.json`, or adds the
file, the init script shall lay out the text it adds as Prettier's default format does, in the
file's own indent if it has one.

*Why:* a project's formatting check can fail on a line the init script added, and the init script's
PR then can't merge until someone lays the line out again.

*Accepted gap:* a line that was already there, and gets only a comma after it, can become too wide
for Prettier's default format. This is accepted because the init script changes no more of such a
line than it has to (FR-721-1).

**FR-57.** When the init script runs in its check mode, the init script shall list each part of the
repo it would set up, and change nothing.

**FR-58.** When the init script adds or changes a file in a project's repo, the init script shall do
it through a PR.

*Why:* a PR works on any repo, whether or not its default branch is protected, so the init script
has one way to add its files. A PR also shows the owner exactly what the init script changes.

**FR-102.** When the init script adds a `Makefile` to a project's repo, the init script shall tell
the owner that the `Makefile`'s `check` target does nothing until the project gives it its checks,
and that its `test` target does nothing until the project gives it its tests.

**FR-60.** Where a project's repo is private, when the init script runs on the repo, the init script
shall warn the owner that issues opened in the repo won't be added to the board, for the reason
FR-51's accepted gap gives.

**FR-590-7.** When the init script runs on a project's repo that has no checks workflow, the init
script shall add a checks workflow that runs the project's `make setup` and `make check` on each PR
and in the merge queue.

*Why:* the merge queue tests a PR with the latest commits of the default branch only through the
checks it requires.

**FR-590-8.** Where a project's repo is public, and its checks workflow on the default branch
runs the checks job on each PR and in the merge queue, when the init script runs on the repo,
the init script shall have the repo's default branch require the merge queue, with the checks job
as a required check.

*Why:* a run's PR on the repo then merges through the merge queue (FR-590-1). The checks
workflow has to be on the default branch first, since an open PR whose branch doesn't have it can't
report the required check.

**FR-623-1.** Where a project's repo is public, and its default branch requires the merge queue or
the init script has it require the merge queue (FR-590-8), when the init script runs on the repo,
the init script shall turn on the repo's setting that allows auto-merge.

*Why:* a PR joins the merge queue through auto-merge, and GitHub refuses auto-merge while the
setting is off, even on a branch that requires the merge queue. With the setting off, a request to
merge a PR whose checks had all passed failed with "Auto merge is not allowed for this repository",
and the same request worked once the setting was on.

**FR-590-9.** When the init script runs on a project's repo whose checks workflow doesn't run the
checks job on each PR and in the merge queue, the init script shall tell the owner what the checks
workflow lacks.

*Why:* the merge queue removes a PR whose required check never reports, so the init script doesn't
require the merge queue for such a repo (FR-590-8), and the owner fixes the checks workflow.

**FR-690-1.** Where a project's Lefthook config has a pre-commit or pre-push hook that doesn't skip
acceptance branches, when the init script runs on the project's repo, the init script shall tell the
owner that the hook can refuse an issue's acceptance tests.

*Why:* an issue's acceptance tests fail until the issue's work is done, so a hook that runs the
project tests refuses to commit or push them to their acceptance branch. The init script only tells
the owner, and changes no hook, since not every project uses Lefthook.

**FR-690-4.** When the init script can't read a project's Lefthook config, the init script shall
tell the owner that it can't tell whether the config's pre-commit and pre-push hooks skip acceptance
branches.

**FR-690-2.** When the init script runs on a project's repo that has no settings file, the init
script shall add one that sets the `Makefile`, the checks workflow, `.claude/settings.json` and the
settings file itself as protected files.

*Why:* where a project sets no protected files, a run can change its checks without giving a reason.
The settings file is on its own list, since a PR that empties the list could otherwise merge without
the owner being asked.

**FR-690-3.** When the init script adds a settings file to a project's repo, the init script shall
tell the owner to add the project's other files that hold its checks or their settings.

*Why:* a run could otherwise change one of those files, such as the linter's config, without giving a
reason.

**FR-590-10.** Where a project's repo is private, when the init script runs on the repo, the init
script shall warn the owner that a run's PR there merges without the merge queue's test against the
latest commits of the default branch.

*Why:* on GitHub Free, a private repo can have no merge queue (AD-17).

**FR-774-1.** The factory shall let a project set, in its settings file, that it's deployed.

*Why:* a `Dockerfile` in the repo can't be the sign, since a project can have one for something else.

**FR-791-2.** The factory shall let a project turn the page check off in its settings file.

*Why:* a deployed app can have no page, such as one that only serves data to other programs.

**FR-774-2.** Where a project is deployed, when the init script runs on the project's repo, the init
script shall add the deploy workflow to the repo.

**FR-774-6.** Where a project isn't deployed, when the init script runs on the project's repo, the
init script shall leave the repo's `.github/workflows/deploy.yml` as it is, so a deploy workflow there
goes on deploying the app.

*Why:* a project that isn't deployed can have a workflow of its own at the same path, which the init
script would otherwise delete.

**FR-774-3.** When a commit lands on a deployed project's default branch, the deploy workflow shall
have the app server run the app as it is on that branch, in place of the version it ran before.

*Why:* the owner tries the work at one address that never changes, with no step by a session. A
broken version is undone by reverting its commit, which deploys again.

*Accepted gap:* where the project's repo is private, each deploy fails, for the reason FR-51's
accepted gap gives. This is accepted because the init script warns the owner (FR-774-5).

**FR-774-7.** When the app server can't run the new version, the deploy workflow shall fail.

**FR-774-4.** Where a deployed project has no `Dockerfile` at its repo's root, when the init script
runs on the repo, the init script shall tell the owner that the project can't be deployed without
one.

**FR-774-5.** Where a deployed project's repo is private, when the init script runs on the repo, the
init script shall warn the owner that the deploy workflow can't read the organization's secrets.

**FR-98.** When the init script can't set up a project's repo, the init script shall tell the owner
why.

## F-SEC-12. The issue orchestrator

**FR-630-1.** The factory shall let the owner set, on each machine, how many SFEs may run on it at
once, with a limit of 4 on a machine where the owner sets none.

*Why:* the limit keeps the SFEs from overloading the machine, keeps the runs from being throttled
by the Anthropic API, and keeps them from using up the subscription's quota too fast.

**FR-630-2.** The issue orchestrator shall start a run supervisor only when its machine has a free
slot. A machine has a free slot when the SFEs running on it, from any session, and the run
supervisors given a slot that haven't started their SFE yet, number fewer than its limit (FR-630-1).

**FR-630-3.** When more SFEs run on its machine than its limit (FR-630-1), the issue orchestrator
shall stop no SFE or run supervisor.

**FR-630-4.** The run supervisor shall start and resume its run without checking the limit
(FR-630-1).

*Why:* with the check only in the issue orchestrator, a change to how SFEs are limited is made in
one place, and two checks can't disagree.

**FR-652-1.** When the owner gives the issue orchestrator a parent issue, the issue orchestrator
shall take the parent's open sub-issues as its list.

**FR-652-2.** The issue orchestrator shall start a run supervisor for each issue on its list, even
when the list has one issue.

*Why:* starting an issue's run and seeing it through is a set process, written down as the run
supervisor's instructions. So it goes the same way whether the list has one issue or many. Left to
the issue orchestrator, the run would follow the issue orchestrator's instructions and its
back-and-forth with the owner instead. A run supervisor also keeps each issue's work out of the
issue orchestrator's context.

**FR-714-1.** When every issue on its list that blocks an issue has merged, and the newest published
version of the factory has each merged change to the factory that the issue orchestrator knows the
issue's run would fail without, the issue orchestrator shall start that issue's run supervisor as
soon as its machine has a free slot (FR-630-2).

**FR-652-4.** When an issue on its list fixes a problem that the issue orchestrator knows could fail
the run or the checks of another issue on its list, the issue orchestrator shall mark that other
issue on GitHub as blocked by the fix, with a comment saying which problem it waits on.

*Why:* a run costs money and time, and a run that fails on a known problem loses both. So the other
issue's run waits until the fix has merged.

**FR-652-5.** When a run supervisor splits its issue into smaller issues, the issue orchestrator
shall add the smaller issues to its list.

**FR-652-6.** When a run supervisor hands back that its issue needs the owner, the issue
orchestrator shall show on the board that the issue needs the owner before work on it can go on.

**FR-652-7.** When a run supervisor hands back that its issue needs the owner, the issue
orchestrator shall bring the owner the question or the failure report, with its evidence.

**FR-762-1.** When the owner allows another continuation of an issue's run, the issue orchestrator
shall start a run supervisor on the issue, and give it the owner's permission and what to fix.

**FR-762-10.** When the issue orchestrator starts a run supervisor with the owner's permission for a
continuation (FR-762-1), the issue orchestrator shall give it each other point on the run's PR that
the owner has decided, with what they decided.

*Why:* the run supervisor can't ask the owner, so it would otherwise hand the same point back again.

**FR-762-11.** While an issue's run can be continued, when a run supervisor hands back that the
issue needs the owner, and the run's PR is open with a problem left to fix, the issue orchestrator
shall tell the owner that they can allow another continuation.

**FR-762-12.** When a run supervisor hands back that its issue's run can't be continued (FR-654-4,
FR-760-3), the issue orchestrator shall tell the owner so, with the factory's reasons.

**FR-691-1.** When no issue on its list can go on, the issue orchestrator shall retire each blueprint
that an issue on its list follows and that meets the factory standards' conditions for retiring,
without waiting for the owner to ask.

**FR-691-2.** While every issue that follows a blueprint is closed, except the issue the blueprint is
retired under, when the issue orchestrator finds that the default branch lacks something the factory
standards' conditions for retiring the blueprint ask for, such as a thing the blueprint plans, the
issue orchestrator shall add a new issue for it to its list, without asking the owner, if all of
these hold: the docs and the owner's decisions make clear what to build, nothing suggests it was left
out on purpose, and the issue orchestrator hasn't already added an issue for it.

*Why:* asking the owner about work that clearly should be done only holds it up.

**FR-691-3.** When every required check on the PR that retires a blueprint passes, the issue
orchestrator shall merge the PR without waiting for the owner.

**FR-691-6.** When every required check passes on a PR that only adds an issue the issue orchestrator
opened (FR-691-2) to a blueprint's list of issues, the issue orchestrator shall merge the PR without
waiting for the owner.

**FR-688-4.** When the issue orchestrator finds, after its wait on a PR that FR-691-3, FR-691-6 or
FR-770-9 has it merge ran out of time (TR-688-1), that nothing is wrong with the PR and the PR is
still on its way to merge, such as in the merge queue with its checks running, the issue
orchestrator shall wait again, at most once for each PR.

*Why:* the PR usually merges on its own soon after, so the owner has nothing to do yet.

**FR-688-5.** When the issue orchestrator's wait on a PR runs out of time (TR-688-1) after it has
already waited again for that PR (FR-688-4), and the issue orchestrator finds nothing wrong, the
issue orchestrator shall leave the PR open and tell the owner that it hasn't merged yet, with what
it found.

**FR-691-5.** When no issue on its list can go on, and each blueprint that an issue on its list
follows is retired or can't be retired yet (FR-691-1), the issue orchestrator shall give the owner a
final report that lists each issue that merged, with its PR; each issue that waits on the owner, with
why, and each issue those ones hold; each agent start or resume that went past its turn budget, with
its issue and the turns it took; each continuation and each rerun a run supervisor's summary names
under FR-656-6, with its issue and what FR-656-6 gives for it; and follow-up work the run supervisors
found that no issue covers.

**FR-806-6.** The issue orchestrator's final report (FR-691-5) shall list each issue whose run
supervisor's summary says the implementer's first start used more context than the context budget
(FR-806-5), with the context it used.

**FR-691-4.** The issue orchestrator's final report (FR-691-5) shall list each blueprint that an issue
on its list follows, with the PR that retired it, or with what keeps it active: each issue that's
still open, and each thing the owner has to decide or do first.

**FR-694-1.** Where the owner has a local checkout of the repo that holds the issues on the issue
orchestrator's list, while that checkout is on the repo's default branch, has no uncommitted changes
to tracked files, and has no commits on that branch that GitHub's copy of it lacks, when the issue
orchestrator is about to give its final report (FR-691-5), the issue orchestrator shall bring that
branch in the checkout up to date with GitHub's.

**FR-694-2.** Where the owner has a local checkout of the repo that holds the issues on the issue
orchestrator's list, when the issue orchestrator doesn't bring the checkout up to date before its
final report (FR-691-5), such as because a condition in FR-694-1 doesn't hold or because the update
fails, the final report shall say why.

**FR-770-1.** Where a project is deployed, when the issue orchestrator is about to give its final
report (FR-691-5) on work that merged, the issue orchestrator shall check that the newest commit on
the project's default branch has been deployed and that the deployed app answers at its address.

*Why:* the owner tries the work in the deployed app, and would otherwise try an older version
without knowing it.

**FR-770-2.** When the check in FR-770-1 finds that the deploy failed, the issue orchestrator shall
have the deploy workflow try the deploy again, at most once.

*Why:* a deploy can fail on a fluke, such as GitHub's container registry refusing the image.

**FR-791-1.** Where a project is deployed and hasn't turned the page check off, when the check in
FR-770-1 finds that the deployed app answers at its address, the issue orchestrator shall make the
page check.

**FR-791-3.** When the page check fails, the issue orchestrator shall make it once more before it
counts the app as broken.

*Why:* a page can fail to load on a fluke.

**FR-791-14.** When the page check can't check the page (FR-791-10) on its first try, the issue
orchestrator shall make it once more.

*Why:* what kept it from checking can be a fluke too, such as a download that failed.

**FR-791-11.** When the page check can't check the page (FR-791-10) on a try that FR-791-3 or
FR-791-14 calls for, the issue orchestrator's final report (FR-691-5) shall say that the page wasn't
checked, with the reason.

*Why:* a check that never opened the page says nothing about the app, so there's nothing in the app
to fix.

**FR-791-4.** While fewer than two fixes that this requirement calls for have merged since the issue
orchestrator's checks last found the app working, when the issue orchestrator finds that the newest
commit on the project's default branch isn't up, after FR-770-2's second try if its deploy failed, that
the deployed app doesn't answer, or that its page is broken (FR-791-3), the issue orchestrator shall
find the cause and have it fixed, without waiting for the owner.

**FR-791-5.** When a fix that FR-791-4 calls for is a small change whose cause is clear, the issue
orchestrator shall make the change itself, in a PR. A small change is one of a few lines.

**FR-791-12.** Where a project's tests can show the problem that a change FR-791-5 calls for fixes,
the change's PR shall hold a test that fails without the change.

**FR-791-6.** When a fix that FR-791-4 calls for isn't one that FR-791-5 covers, the issue
orchestrator shall add a new bug issue for it to its list.

**FR-791-13.** When a fix that FR-791-4 calls for has merged, the issue orchestrator shall make the
check in FR-770-1 again.

**FR-791-7.** When two fixes that FR-791-4 calls for have merged and the app is still broken, or a fix
needs something only the owner can do, the issue orchestrator's final report (FR-691-5) shall say
what's broken, with the cause if it's known, and what was tried.

**FR-770-4.** While each sub-issue of the parent issue that the issue orchestrator was given, if it
was given one, is closed, when work that meets a functional requirement has merged for an issue on
its list, and the owner hasn't declined to try the work, the issue orchestrator's final report
(FR-691-5) shall say what's new and how the owner can try it.

**FR-770-12.** Where the parent issue that the issue orchestrator was given says there's nothing the
owner can try yet, when each of its sub-issues is closed, the issue orchestrator's final report
(FR-691-5) shall give the parent issue's reason in place of what FR-770-4 asks for.

**FR-770-5.** While the owner has declined to try the work of the parent issue that the issue
orchestrator was given, for that issue or for the whole project, when the parent issue's last open
sub-issue has closed, the issue orchestrator shall try the work itself where it can, and post on the
parent issue what it saw, or why it couldn't try it.

**FR-770-11.** While the owner has declined to try the work, for the issue or for the whole project,
when work that meets a functional requirement has merged for an issue on its list that has no parent
issue, the issue orchestrator shall try the work itself where it can, and post on that issue what it
saw, or why it couldn't try it.

**FR-770-13.** When the issue orchestrator finds a problem as it tries the work itself (FR-770-5,
FR-770-11), the issue orchestrator shall have the problem fixed as FR-770-7 and FR-770-8 say for the
owner's feedback.

**FR-770-6.** While every sub-issue of the parent issue that the issue orchestrator was given is
closed, each fix that FR-770-7, FR-770-8 and FR-770-13 call for has merged, each of the parent
issue's acceptance criteria is met, and no active blueprint is to be retired under it, when the
owner has tried the work or declined to, or the parent issue asks the owner to try nothing, the
issue orchestrator shall close the parent issue without waiting for the owner to ask.

**FR-770-7.** When the owner's feedback on work that merged asks for a change to what the specs say
or how the app behaves, and the owner doesn't put the change off, the issue orchestrator shall add a
new issue for the change to its list.

*Why:* the owner is looking at the work at that moment, and the issue orchestrator is already
running, so nothing is gained by waiting.

**FR-770-8.** When the owner's feedback on work that merged asks for a change that alters neither
what the specs say nor how the app behaves, such as a color or some wording, and the owner doesn't
put the change off, the issue orchestrator shall make the change itself, in a PR.

*Why:* a run costs more than a change that small is worth.

**FR-770-9.** When every required check on a PR that FR-770-8 or FR-791-5 calls for passes, and
neither FR-664-1 nor FR-664-3 has the owner allow the merge, the issue orchestrator shall merge the
PR without waiting for the owner.

**FR-770-10.** When the owner puts off a change that their feedback asks for, the issue orchestrator
shall add the change to an open issue that covers it, or to a new issue when none does.

## F-SEC-13. The run supervisor

**FR-653-1.** When a comment on its issue changes what the run builds, such as a name that differs
from the blueprint, the run supervisor shall write the change into the issue's Design section before
the run starts.

*Why:* a run's implementer and reviewers read the issue's body, but not its comments. A change left
only in a comment never reaches them. The implementer would then build to what the body says, such
as a name an earlier issue's work has since changed, and the run would fail or build the wrong
thing.

**FR-653-2.** When the run supervisor starts on an issue that shows on the board as being worked
on, and the issue's newest run on this machine has no record of how it ended and isn't going, the
run supervisor shall resume that run in place of starting a new one.

**FR-653-3.** Where the run supervisor doesn't have the owner's permission for a continuation, when
it starts on an issue that shows on the board as being worked on, and the issue has no run that
FR-653-2 resumes, the run supervisor shall hand back that the issue needs the owner.

*Why:* a person may be working on the issue, or its run may be going on another machine. When the
issue's newest run is still going on this machine, someone else started it, such as a person or
another session, and sees it through. A second run supervisor would act on the same run.

**FR-653-4.** The run supervisor shall have the acceptance test writer write and fix its issue's
acceptance tests, and write or fix none itself.

*Why:* writing a test means reading the code it calls. That reading would stay in the run
supervisor's context, and each later call would pay to read it again while it waits on the run and
settles the PR.

**FR-653-5.** When the acceptance test writer hands back a failure that needs the owner, the run
supervisor shall hand back that the issue needs the owner, with the failure.

**FR-654-1.** The run supervisor shall make at most one rerun of its issue.

**FR-761-4.** The run supervisor shall make at most one continuation on its own judgment, counted
across all of its issue's runs.

**FR-762-2.** When the run supervisor starts with the owner's permission for a continuation, the run
supervisor shall continue the issue's run with no new acceptance tests and no new run first.

**FR-762-3.** Where the run supervisor has the owner's permission for a continuation, the run
supervisor shall make only the one continuation the owner allowed.

**FR-762-4.** Where the run supervisor has the owner's permission for a continuation, when that
continuation is refused for good or leaves a real problem that the run's work caused, the run
supervisor shall hand back that the issue needs the owner, with the reasons or the problem. A refusal
is for good when neither FR-760-2 nor FR-760-7 has the run supervisor ask again.

**FR-762-5.** Where the run supervisor has the owner's permission for a continuation, when another
requirement would have it split its issue or make a new run, the run supervisor shall instead hand
back that the issue needs the owner, with what it found.

*Why:* the owner chose to keep the run's work and its PR, and a new run or a split would give them up.

**FR-762-6.** Where the run supervisor has the owner's permission for a continuation, when a run
that FR-653-2 had it resume, and that wasn't yet carrying on that continuation, ends with its PR
open, other than on a usage limit (FR-654-2, FR-654-3) or a fluke (FR-654-5), the run supervisor
shall ask for the continuation the owner allowed before it acts on what the run left.

*Why:* the owner has already said what to fix, so handing back what the run left would only ask the
owner again.

**FR-762-7.** Where the run supervisor has the owner's permission for a continuation, the run
supervisor shall count each point on the run's PR that the owner has already decided, such as a
finding to check on a protected file, as settled the way the owner decided it, in place of handing
it back.

**FR-762-8.** Where the run supervisor has the owner's permission for a continuation, when the
factory refuses to resume a run under FR-653-2 only for reasons that wouldn't have it refuse a
continuation, such as that the run has opened its PR and has nothing to carry on (FR-381-13), and
the run hadn't been carrying on that continuation, the run supervisor shall ask for the continuation
the owner allowed.

*Why:* such reasons hold only for a resume with no fix request.

**FR-762-9.** Where the run supervisor has the owner's permission for a continuation, while GitHub
is set to merge the run's PR on its own, when the run supervisor is about to have a test fixed for
that continuation or to ask for it, whichever comes first, the run supervisor shall first turn off
the PR's auto-merge and take the PR out of the merge queue.

*Why:* the PR could otherwise merge without the fix the owner asked for.

**FR-762-13.** Where the run supervisor has the owner's permission for a continuation, the run
supervisor shall count toward its one rerun (FR-654-1) only a rerun it made itself, not one an
earlier run supervisor made.

*Why:* a fluke (FR-654-5) would otherwise use up the owner's permission.

**FR-654-2.** When its issue's run ends on the 5-hour usage limit, the run supervisor shall resume
the run.

**FR-654-3.** When its issue's run ends on any other usage limit, such as a weekly one, the run
supervisor shall hand back that the issue needs the owner, with the limit and when it resets.

*Why:* the reset can be days away.

**FR-654-4.** When the factory refuses a resume asked for with no fix request, such as one that
carries on a continuation that stopped partway, and FR-762-8 doesn't have the run supervisor ask for
a continuation, the run supervisor shall hand back that the issue needs the owner, with every reason
the factory gave, and whether they mean that the run can't be continued.

**FR-760-1.** Where the run supervisor doesn't have the owner's permission for a continuation, while
it hasn't made its rerun of its issue, when the factory refuses a continuation because the run can't
be continued, such as under one of these items (FR-381-6, FR-381-14, FR-744-8, TR-381-5, TR-525-3,
TR-744-1), and gives no other reason but a failed request to GitHub or Docker, the run supervisor
shall rerun the issue with a new run.

*Why:* a new run would be wrong while another reason holds, such as a PR that has merged (FR-744-7)
or a run that's still going (FR-381-5), even when the run can't be continued either.

**FR-760-2.** When the factory refuses a continuation only because a request to GitHub or Docker
failed, the run supervisor shall ask for the same continuation once more.

**FR-760-7.** When the factory refuses a continuation because it can't use the fix request's file,
such as a blank one, the run supervisor shall put the file right and ask for the continuation again.

**FR-760-3.** When the factory refuses a continuation, and none of FR-760-1, FR-760-2 and FR-760-7
says what the run supervisor does next, the run supervisor shall hand back that the issue needs the
owner, with every reason the factory gave, and whether they mean that the run can't be continued.

**FR-654-5.** When its issue's run ends on a fluke, the run supervisor shall make its rerun a resume
of the run, not a new run.

**FR-806-4.** While the run supervisor hasn't made its rerun of its issue, when, other than in a
continuation, an agent in the issue's run reaches its turn cap, or the run ends without a PR, other
than on a usage limit (FR-654-2, FR-654-3) or on a fluke (FR-654-5), after the implementer's first
start used more context than the context budget, the run supervisor shall split the issue into smaller
issues.

*Why:* an issue is sized to fit one run, and an agent that reaches its turn cap or goes past the
context budget is the sign that its issue is too big for one. A resume would give the agent a whole
turn cap again (FR-528-1), so it would carry on past the size an issue is meant to be. A run that ends
on a usage limit or a fluke can have finished most of its work, and a split would throw that work
away. In a continuation, the issue's work is already in a PR, so there's nothing to split.

**FR-655-2.** When its issue's run ends without a PR, other than on a usage limit (FR-654-2,
FR-654-3), on a fluke (FR-654-5) or in a way FR-806-4 covers, such as a refused run or a failed
project setup, the run supervisor shall find the cause, with the evidence for it, such as a line in
the run's log.

**FR-655-3.** While the run supervisor hasn't made its rerun of its issue, when the cause FR-655-2
has it find is in the issue's Design section, the run supervisor shall fix the Design section, and
rerun the issue with a new run.

**FR-655-4.** When a fix to the issue's Design section changes anything an acceptance test calls or
checks, such as a name, the run supervisor shall have the acceptance test writer fix those tests
before the new run starts.

**FR-655-5.** When the cause FR-655-2 has the run supervisor find is outside its issue's work, such as in the factory's
code, its image or the project's setup, the run supervisor shall hand back that the issue needs the
owner, with what failed, the cause, the evidence and what it suggests, without fixing it.

*Why:* the owner decides on a fix outside the issue's work.

**FR-655-6.** When its issue's run ends without a PR after the run supervisor has made its one
rerun (FR-654-1), other than on a usage limit (FR-654-2, FR-654-3), the run supervisor shall hand
back that the issue needs the owner, with the cause and the evidence.

**FR-760-4.** When a continuation ends before its change is on the run's PR, and none of FR-654-2,
FR-654-3, FR-654-5 and FR-762-6 has the run supervisor act on it, the run supervisor shall hand back
that the issue needs the owner, with the cause and the evidence.

**FR-761-12.** When the run supervisor hands back that the issue needs the owner because the factory
refused a continuation, or because one ended before its change was on the run's PR, the run
supervisor shall also give each problem in the fix request, and anything else on the PR that waits
for the owner.

*Why:* the reason the continuation failed doesn't tell the owner what's still wrong with the PR.

**FR-641-3.** When its issue's run opens a PR that isn't a clean PR, the run supervisor shall find
out whether each finding to check that the comment on the run's PR (FR-89) lists is a real problem,
other than one on a protected file the run's work changes.

**FR-641-4.** When the run supervisor can't find out whether a finding to check is a real problem,
and none of FR-761-1, FR-761-2 and FR-761-7 has it continue the run or rerun the issue, the run
supervisor shall hand back that the issue needs the owner, with what's left and why.

**FR-761-1.** While none of its issue's runs has had a continuation, when the run supervisor's check
of a finding to check on the run's PR shows that the problem the finding names is real, and the run's
work caused it, the run supervisor shall ask for a continuation of the run, with what its check
found, and how it checked, in the fix request.

*Why:* a run can't make some calls that show a problem, such as a real request to GitHub, so its
implementer never sees what the check found. With that in the fix request, the factory fixes the
problem in the continuation, rather than the run supervisor fixing it, or a bug issue after the
merge. A continuation costs less than holding the issue up for the owner, so it goes ahead even when
another finding to check on the PR waits for the owner. The PR still shows any such finding after
the continuation.

**FR-761-11.** When what a fix request asks for changes anything an acceptance test calls or checks,
the run supervisor shall have the acceptance test writer fix those tests before it asks for the
continuation.

*Why:* the implementer can change only an acceptance test file's comment lines (FR-597-1), so the
continuation would fail on a test that doesn't match the fix.

**FR-761-5.** While any of its issue's runs has had a continuation, when the run supervisor's check
of a finding to check on the run's PR shows that the problem the finding names is real, and the run's
work caused it, the run supervisor shall hand back that the issue needs the owner, with what its
check found, and leave the PR open.

**FR-761-7.** Where the run supervisor doesn't have the owner's permission for a continuation, while
none of its issue's runs has had a continuation, and the run supervisor hasn't made its rerun of its
issue, when the approach of a run that opened its PR was wrong, or the issue has changed a lot since
the run started, the run supervisor shall rerun the issue with a new run in place of a continuation.
The approach was wrong, or the issue has changed a lot, when putting the PR right would replace most
of the run's work.

*Why:* a continuation is for a small fix, and the run doesn't read the issue again, so it wouldn't
see what changed there.

**FR-761-10.** Where the run supervisor doesn't have the owner's permission for a continuation, while
it has made its rerun of its issue, when either case FR-761-7 gives for a new run holds, the run
supervisor shall hand back that the issue needs the owner, with what it found, in place of asking for
a continuation.

**FR-761-8.** When the run supervisor makes a new run on an issue whose last run opened a PR, the run
supervisor shall write what it found, and how it checked, in the issue's Design section before the
new run starts, other than a problem the acceptance test writer has fixed in a test.

*Why:* a new run doesn't get a fix request, so its implementer would never see the problem.

**FR-761-9.** When the run supervisor makes a new run on an issue whose last run opened a PR, the run
supervisor shall close the PR before the new run starts.

**FR-760-5.** The run supervisor shall count a finding to check that a continuation was asked to fix
as settled only when the implementer fixed it and the fix validator accepted the answer, or when the
implementer declined it for a reason that shows the run supervisor's check was wrong.

*Why:* the run supervisor's own check showed that the problem is real, so the fix validator
accepting a decline doesn't settle it alone.

**FR-760-6.** When a continuation leaves a problem in its fix request that isn't settled, by the
test FR-760-5 gives, whether or not the problem came from a finding to check, and FR-762-6 doesn't
have the run supervisor ask for another continuation, the run supervisor shall hand back that the
issue needs the owner, with the problem and the implementer's and the fix validator's reasons.

**FR-760-9.** While GitHub is set to merge the run's PR on its own, when FR-760-6 has the run
supervisor hand back that the issue needs the owner, the run supervisor shall first turn off the PR's
auto-merge and take the PR out of the merge queue.

*Why:* once the fix validator accepts a decline, the PR can be a clean PR, which the factory has
GitHub merge (FR-590-1). It would then merge with the problem the owner has to settle.

**FR-656-1.** When a run gives acceptance test feedback, the run supervisor shall decide whether the
acceptance test is wrong, by the issue and the factory standards for acceptance tests.

**FR-761-6.** While the run supervisor still has the continuation or the rerun that FR-761-2 or
FR-761-3 would use, when it decides that an acceptance test the acceptance test writer wrote is
wrong, the run supervisor shall have the acceptance test writer fix it, and give it the test and the
reason.

**FR-761-2.** When the acceptance test writer has fixed a test after acceptance test feedback on a run
that opened its PR, the run supervisor shall ask for a continuation of the run.

**FR-761-3.** When the acceptance test writer has fixed a test after acceptance test feedback on a run
that opened no PR, the run supervisor shall rerun the issue with a new run.

*Why:* such a run can't be continued (FR-744-7), and any other resume carries on with the tests the
run read when it started. So only a new run takes in the fix.

**FR-656-4.** When the run supervisor decides that an acceptance test is wrong, and FR-761-6
doesn't have the acceptance test writer fix it, the run supervisor shall hand back that the issue
needs the owner, with the test and the reason.

**FR-656-5.** When the run supervisor decides that an acceptance test isn't wrong, after the factory
put back its acceptance test file (FR-597-1), the implementer said it's wrong, or the factory
refused the run because the test already passes, the run supervisor shall hand back that the issue
needs the owner, with the feedback and its reason.

*Why:* someone in the run disagrees with the run supervisor about the test, and only the owner
settles that.

**FR-656-6.** The run supervisor's summary shall name each continuation the run supervisor asked for
or resumed, with what the continuation fixed and why, and each rerun it made with a new run after a
fix to the issue's Design section, including one FR-761-8 has it make, or to an acceptance test, with
what the fix changed and why. For a rerun of an issue whose last run opened a PR, the summary also
says why the run supervisor chose a new run in place of a continuation, with the factory's reasons
when the rerun follows a refused continuation (FR-760-1).

**FR-657-2.** Where the base branch of its run's PR requires the merge queue, when the run
supervisor finds that none of the PR's findings to check, other than one FR-760-5 or FR-762-7 counts
as settled, is a real problem the run's work caused, and nothing on the PR waits for the owner, the
run supervisor shall add the PR to the merge queue.

**FR-657-3.** Where the base branch of its run's PR doesn't require the merge queue, while the PR is
a clean PR, or the run supervisor has found that none of its findings to check, other than one
FR-760-5 or FR-762-7 counts as settled, is a real problem the run's work caused and nothing on it
waits for the owner, when every check on the PR passes, the run supervisor shall merge the PR.

**FR-657-4.** When its run's PR doesn't merge, such as a PR that's closed, conflicts with its base
branch, or fails a check with none of TR-607-2's tries left, the run supervisor shall find out why,
and fix the cause within the limits its other requirements set.

**FR-657-5.** When the run supervisor can't fix why its run's PR didn't merge, the run supervisor
shall hand back that the issue needs the owner, with what it found.

**FR-688-1.** When the run supervisor's wait on its run's PR ends because it ran out of time
(TR-688-1), the run supervisor shall find out why the PR hasn't merged, and fix the cause within the
limits its other requirements set.

**FR-688-2.** When the run supervisor finds, after a wait that ran out of time (TR-688-1), that
nothing is wrong with its run's PR and the PR is still on its way to merge, such as in the merge
queue with its checks running, the run supervisor shall wait again, at most once for each PR.

**FR-688-3.** When the run supervisor's wait on its run's PR runs out of time (TR-688-1) after it has
already waited again for that PR (FR-688-2), and the run supervisor finds nothing wrong, the run
supervisor shall hand back that the issue needs the owner, with what it found.

*Why:* a PR that hasn't merged after a second full wait may be stuck in a way the run supervisor
can't see, and waiting on would leave it with no one looking at it.

**FR-658-1.** The run supervisor shall check each pre-existing finding that the comment on its run's
PR (FR-89) lists for a bug, without holding up the PR's merge.

**FR-658-2.** While its run's PR isn't a clean PR, the run supervisor shall check each nit that the
comment on the run's PR (FR-89) lists for a bug.

*Why:* a finding's finding label and mark can be wrong, so a finding marked a nit can be a real bug.
Few run PRs leave nits, and checking them has found no bug. So the run supervisor checks
them only while it reads the PR to settle it anyway.

**FR-658-3.** When a finding to check on its run's PR is a real problem that was there before the
run, the run supervisor shall check it for a bug.

**FR-658-4.** When the run supervisor finds a bug on its run's PR that no issue covers, the run
supervisor shall open a bug issue, with the `agent-created` issue label and the issue label for the
kind of item it came from: a nit, a pre-existing finding or a finding to check.

*Why:* left only on the PR, a bug may never be read again. A bug issue puts it on a list the owner
decides on.

**FR-658-5.** When the run supervisor opens a bug issue for a bug on its run's PR, the bug issue
shall name the PR, the finding, the reviewer that reported it and the finding label it gave, and say
why it's a bug.

*Why:* the owner reviews the bug issues with the `agent-created` issue label from time to time, to
find out why the reviewers missed their bugs.

**FR-658-6.** When an open issue already covers a bug the run supervisor finds on its run's PR, the
run supervisor shall post a comment on that issue that names the PR the bug was seen again on, the
finding, the reviewer that reported it and the finding label it gave.

**FR-658-7.** When an issue closed as not planned covers a bug the run supervisor finds on its run's
PR, and the bug now matters in a way the reason it was closed doesn't cover, the run supervisor
shall open a new bug issue. It links the closed issue, gives the reason it was closed, and says why
that reason doesn't hold now.

*Why:* the owner may have closed the bug's issue on an underestimate of how bad the bug is, or of
how often it happens. A new issue lets the owner judge it again, and gives a record of how often the bug comes
up.

**FR-658-8.** When an issue closed as completed covers a bug the run supervisor finds on its run's
PR, the run supervisor shall open a new bug issue that links the closed issue.

**FR-657-6.** Where its issue has a parent issue, when its run's PR has merged, the run supervisor
shall post a comment on each of the parent's other sub-issues that hasn't run yet and that its
issue's work changes. The comment says what changes, such as a name that differs from the blueprint.

*Why:* a note that lives only in a session's context is easy to miss, and is lost when the session
ends. The next run supervisor copies what changes the build from its issue's comments into the
Design section (FR-653-1).

**FR-657-7.** When the run supervisor ends, the run supervisor shall hand back a summary to the
issue orchestrator, whose first line is its outcome: merged, split or needs the owner.

**FR-657-8.** The run supervisor's summary shall hold what this table gives for its outcome.

| Outcome | The summary holds |
|---|---|
| Merged | The PR, and each bug issue the run supervisor opened, or commented on, for an item on the PR. When the PR is part of its issue (FR-603-1), that the issue waits on the owner. Each agent start or resume past its turn budget, with the turns it took. |
| Split | The smaller issues, in the order they run, with their blocked-by links, and why the run failed. |
| Needs the owner | The question, or the failure report, with what the item that has it hand back the issue says to give, such as the cause, the evidence and what it suggests (FR-655-5). |
| Any outcome | Each continuation and each rerun FR-656-6 has it name, with what FR-656-6 gives. Follow-up work it found that no issue covers. The run folder of each run it started or resumed, and the issue's acceptance branch. |

**FR-806-5.** When its issue's PR merged and the implementer's first start used more context than the
context budget, the run supervisor's summary (FR-657-8) shall say so, with the context the start used.

**FR-652-8.** Where its issue has a parent issue, the run supervisor shall read the parent and each
of the parent's other sub-issues before it starts the issue's run.

*Why:* the run supervisor then works on its issue knowing how it fits the rest.

## F-SEC-14. The acceptance test writer

**FR-651-1.** When the run supervisor starts the acceptance test writer on an issue without giving
it tests to fix, the acceptance test writer shall write the issue's acceptance tests and push them to
the issue's acceptance branch, without waiting for the owner to agree.

*Why:* waiting for the owner to agree would hold up every run. The run still checks the tests. The
reviewers review them with the run's other work, and a problem in a test's code becomes a finding to
check (FR-598-1). The implementer says when it thinks a test is wrong (FR-69).

**FR-651-2.** Where the issue's acceptance branch already holds acceptance tests, when the run
supervisor starts the acceptance test writer on the issue without giving it tests to fix, the
acceptance test writer shall keep each one, and add tests only for what they don't cover.

*Why:* tests already on the branch were written by the owner, in a session with the owner, or by an
earlier start of the acceptance test writer. They're taken as good, so writing them again would only
cost time.

**FR-651-3.** The acceptance test writer shall write the names its tests call into the issue's
Design section.

**FR-651-4.** The acceptance test writer shall see each acceptance test it writes fail before it
pushes it.

*Why:* a test that passes before the work may not check it, and the factory refuses such a run
(FR-126).

**FR-790-1.** Where only a real browser can show whether one of an issue's acceptance criteria is
met, the acceptance test writer shall write that criterion's acceptance test as an end-to-end test.

**FR-651-5.** The acceptance test writer shall push an issue's acceptance tests only when every
failure that the project checks other than the project tests, such as its linter and its type
checker, report on an acceptance test file is expected: one that comes from a name the work hasn't
built yet.

*Why:* any other failure is a problem in the test's code. The implementer can change only an
acceptance test file's comment lines (FR-597-1), so it couldn't fix the problem, and the run's
checks would keep failing on it.

**FR-651-6.** When an acceptance test file someone else wrote, such as the owner, fails the project
checks other than the project tests with a failure FR-651-5 doesn't count as expected, the
acceptance test writer shall hand back that it needs the owner, with the file and the failure, and
push nothing.

**FR-651-7.** When the run supervisor gives the acceptance test writer tests and the reason they're
wrong, the acceptance test writer shall fix only those tests, as the reason says, or drop one the
issue gives nothing to check.

**FR-698-1.** Where the owner has a local checkout of the issue's repo, when the run supervisor
starts a new run on the issue, the factory shall remove the acceptance test writer's worktree and
local branch for the issue from that checkout, if all the work in them, other than files git ignores,
is on the issue's acceptance branch on GitHub.

**FR-698-2.** Where the owner has a local checkout of the issue's repo, when the run supervisor
starts a new run on the issue and the factory leaves in place a local branch in that checkout with
the name of the issue's acceptance branch, or that branch's worktree, whoever made it, the factory
shall print why.

**FR-698-3.** When the factory can't remove the acceptance test writer's worktree or local branch
for an issue, the factory shall start the issue's run all the same.

## F-SEC-15. The factory on the owner's machine

**FR-689-1.** Where a machine has the operations plugin installed, the factory shall start a run, the
review command, the plan command or the init script from any folder, with no checkout of the
factory's repo on the machine.

*Why:* work on a project then needs only the factory's plugins and its published image, and never
depends on the factory's repo.

**FR-689-2.** The factory shall take the settings of the owner's machine, such as the folder the
owner sets for run folders (FR-39), from the same file, whatever folder it's started from.

**FR-689-3.** When a run, the review command or the plan command can't start because the machine's
settings have no Claude Code token, the factory shall tell the owner which file to add the token to,
and how to make one.

**FR-689-4.** When the status command is called with an issue and one of the board's statuses, the
status command shall move the issue to that status, and add the issue to the board first when it
isn't on it.

**FR-689-5.** When the status command is called with a status the board doesn't have, the status
command shall change nothing, and list the board's statuses.

**FR-689-6.** When the label command is called with a repo and one of the factory's issue labels,
the label command shall add the label to the repo, and change nothing when the repo already has it.

**FR-689-7.** When the label command is called with a label that isn't one of the factory's issue
labels, the label command shall change nothing, and list the factory's issue labels.

**FR-689-12.** When the owner asks a session that has the operations plugin to set up a project's
repo, the session shall show the owner what the init script would change, and run it only once the
owner agrees.

**FR-689-13.** When the PR of the init script that a session ran merges, the session shall run the
init script on the repo again.

*Why:* the init script has the default branch require the merge queue only once the checks workflow
is on that branch (FR-590-8).

**FR-689-14.** When the owner asks a session that has the operations plugin to set up a project's
repo, the session shall tell the owner each thing the machine lacks to run the factory, and how to
add it.

**FR-689-15.** When the issue orchestrator starts a run supervisor for an issue of a project's repo,
the run supervisor and the acceptance test writer shall see the issue through to merge with no
checkout of the factory's repo on the machine.

**FR-689-16.** Where a project's repo has the standards plugin, when the run supervisor or the
acceptance test writer starts, the factory shall give it the factory standards that the standards
plugin holds.

**FR-689-17.** When the owner gives the issue orchestrator issues of a project's repo, the issue
orchestrator shall see them through to merge with no checkout of the factory's repo on the machine.

## F-SEC-16. Merging a PR outside a run

**FR-812-1.** The factory shall let an agent outside a run merge a PR only when the agent is a main
session or the run supervisor, not any other subagent.

*Why:* seeing a PR through to merge is the run supervisor's job, or is done in a session the owner
works with. Any other subagent is started for something else, such as to look into a PR, and could
otherwise merge the PR too.

*Accepted gap:* when the factory can't tell whether a subagent's command merges a PR, the factory
doesn't refuse it, but has the owner allow it, as FR-664-3 says. This is accepted because such a
command can be one that merges nothing, and a merge in it still waits for the owner.

**FR-812-2.** When a subagent goes to merge a PR and the factory can't tell which subagent it is, the
factory shall treat the merge as the run supervisor's.

*Why:* FR-812-1 must never keep the run supervisor from merging a PR.

**FR-812-3.** When the factory refuses a subagent's merge, the factory shall tell the subagent to
hand the merge back to the session that started it.

**FR-664-1.** When an agent outside a run goes to merge a PR that changes a protected file, the
factory shall have the owner allow the merge first, unless the PR is a run's PR whose description
lists each protected file it changes (FR-647-3).

*Why:* an agent can weaken a check to make its work pass, so the owner approves such a change before
it reaches the default branch. The owner is asked at the merge, not at each edit, since most edits to
a protected file are trials that never reach a PR. A run's PR that lists its changes to protected
files isn't asked about, since the decision reviewer, or the fix validator in a continuation
(FR-744-13), has already checked them.

*Accepted gap:* an agent can merge in a way the factory doesn't see, such as with a direct call to
GitHub's API, or with some forms of a command that has another shell run the merge. The factory then
doesn't refuse a merge that FR-812-1 rules out either. This is accepted because the owner doesn't
need a strict control, and the factory doesn't have to stop an agent that's set on getting around it.

*Accepted gap:* the factory doesn't notice a later edit to a protected file that a run's PR already
lists. This is accepted for the same reason: the owner doesn't need a strict control.

*Accepted gap:* when GitHub merges the PR only later, such as once its checks pass, the factory
doesn't notice a protected file changed after the agent asked for the merge. This is accepted
because asking about each such merge would ask about PRs that change no protected file.

*Accepted gap:* the factory takes a PR from a fork as a run's PR when its branch is named like a
run's. This is accepted because the owner doesn't need a strict control.

**FR-664-2.** When the factory asks the owner to allow a merge, the factory shall name the PR and
each protected file it changes.

**FR-664-3.** When the factory can't tell whether a PR that an agent outside a run goes to merge
changes a protected file, the factory shall have the owner allow the merge first.

**FR-812-4.** When an agent that FR-812-1 lets merge goes to merge a PR that neither FR-664-1 nor
FR-664-3 has the owner allow, the factory shall let the merge go ahead without asking the owner.

*Why:* an agent often knows the code better than the owner, so it often doesn't need the owner's
input.

**FR-664-5.** When the factory checks whether a PR that an agent outside a run goes to merge changes
a protected file, the factory shall read which files are protected from the default branch of the
PR's repo, not from the PR.

*Why:* the PR then can't change the list it's checked against.

## F-SEC-17. The deployed apps

**FR-773-1.** The app server shall serve each deployed app over HTTPS, at an address of its own that
has the name of the project's repo in it.

**FR-773-2.** The app server shall let anyone on the internet open a deployed app, with no login of
the app server's own.

*Why:* the owner opens the apps from any device. An app that needs a login has its own.

**FR-773-3.** When the app server restarts, the app server shall start each deployed app again.

**FR-791-8.** When a page is broken, the page check shall fail. A page is broken if its address, or one
its code goes on to, gives an error status or no page, if it shows nothing once it has loaded, if its
code throws an error nothing catches, or if a script or a stylesheet it asks for doesn't load, and in no
other case, such as an image that doesn't load or an error in a page embedded in it. A script or a
stylesheet doesn't load if its address gives an error status or no answer, or if the browser refuses
it, such as for its content type, but not if the browser drops it because the page goes on to another
address. A page shows nothing if a screenshot of the part of it that fits the browser's window is all
one color, or if the browser can't make the screenshot, such as when the page's code never ends or
uses up the memory.

**FR-791-9.** When the page check fails, the page check shall give each reason it found, with the
status when the address gives an error status, the error's message when the page's code throws one,
and the address of each script or stylesheet that doesn't load.

**FR-791-10.** When the page check can't open the page for a reason that isn't the app's, such as a
browser that doesn't start or an address whose name can't be looked up, the page check shall say that
it couldn't check the page, in place of failing.

## F-SEC-18. Designing a UI

**FR-772-1.** When work gives a project's whole UI a new look, the design session shall have the
owner pick from mockups in three styles before the work goes to a run. The styles differ in more than
color, such as in layout, type or how much detail they show.

*Why:* the owner judges a look by seeing it next to others, and an agent in a run can't ask the
owner anything.

**FR-772-2.** When work adds a screen to a project's UI, or adds, moves or removes one of a screen's
main areas, such as its board, a list or its menu, without giving the whole UI a new look, the design
session shall have the owner approve a mockup of the screen, in the look the project has, before the
work goes to a run.

*Why:* a screen the owner doesn't like is a lot of work to change once it's built.

**FR-772-3.** When work changes how a project's UI looks in a way that neither FR-772-1 nor FR-772-2
covers, such as a new piece inside one of a screen's main areas, the factory shall have the owner
agree to a mockup before the work goes to a run only if the owner asks for one.

*Why:* the owner sees the piece in the app, where a change to it is small. A mockup for each one
would hold up every small change until the owner had looked at it.

**FR-772-8.** When an agent writes an issue in a session with the owner, and the issue's work changes
how a project's UI looks, the agent shall tell the owner whether the work needs a mockup.

*Why:* the owner can then ask for one the session would have left out.

**FR-772-4.** When the owner picks a style (FR-772-1), the design session shall show the owner that
style, before the look goes into a blueprint (FR-772-5), in each of these cases the app can have: the
longest text, the most items on a screen, an empty screen, an error, the smallest window the app
supports, and each color an item on the screen can have.

*Why:* these are where something most easily becomes hard to read or to tell apart, and a mockup of
an ordinary moment doesn't show it.

**FR-772-5.** When the owner has agreed to a mockup, the design session shall write the look it shows
into a blueprint, with a picture of the mockup.

*Why:* a run sees its issue and the project's repo, and can't open the page the owner saw.

**FR-772-6.** The design session shall show the owner each mockup on a page that only the owner can
open.

**FR-772-7.** When a session that the owner asks to design a UI can't show the owner such a page
(FR-772-6), the session shall, before it draws anything, tell the owner how to start one that can.
