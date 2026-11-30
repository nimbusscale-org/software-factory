# Functional spec

The functional spec: what the app should do, in the user's terms. Requirements are in GEARS, with
`FR` IDs. It never links to other docs. Other docs, prompts and code point to its IDs.

## F-SEC-1. Terms

- **Acceptance branch.** The branch on GitHub that holds an issue's acceptance tests.
- **Acceptance test.** A test of one of an issue's acceptance criteria, written before a run on the
  issue starts.
- **Acceptance test file.** A file on an issue's acceptance branch that holds acceptance tests.
- **Board.** The factory's GitHub project board.
- **Declined finding.** A finding that the implementer chose not to fix.
- **Doc reviewer.** The agent that checks a run's specs, blueprints and code comments, or a PR's for
  the review command.
- **Dropped candidate.** A possible problem that a reviewer looked into and didn't report as a
  finding, such as one whose claim turned out to be false.
- **Factory.** The app this spec describes, which does a project's work from its issues and docs.
- **Factory plugin.** The Claude Code plugin that holds the factory's standards.
- **Factory version.** The version of the factory that a run uses, named for the commit of the
  factory's repo it's built from.
- **Finding.** A problem that a reviewer reports in a review.
- **Finding to check.** A finding that only the owner can settle, such as one that hangs on how an
  outside service answers a request.
- **Implementation loop.** The part of the factory that makes the changes an issue asks for and
  reviews them.
- **Implementer.** The agent that makes a run's changes and handles the findings.
- **Important finding.** A finding about a problem, not a minor one, that the reviewed work adds,
  makes worse or exposes again.
- **Init script.** The factory's script that sets up a project's repo for the factory.
- **Issue.** A GitHub issue in a project's repo.
- **Nit.** A finding about a minor problem that the reviewed work adds, such as code that could be
  cleaner, or a crash that only an unlikely input causes.
- **Owner.** The person the factory does a project's work for.
- **PR.** A GitHub pull request in a project's repo.
- **Pre-existing finding.** A finding about a problem that was there before the reviewed work,
  and that the work doesn't make worse or expose again.
- **Project.** A piece of software the factory builds, with its own GitHub repo.
- **Project checks.** A project's own checks of its code, such as its tests and its linter.
- **Project setup.** The steps that build the environment a project's code runs in, such as
  installing its packages.
- **Project tests.** A project's own tests.
- **Quality reviewer.** The agent that checks whether a run's code works, or a PR's for the review
  command.
- **Review command.** The factory's command that reviews one PR, outside a run.
- **Reviewer.** The quality reviewer or the doc reviewer.
- **Round.** One review of a run's work, and any answer the implementer gives to the review's
  findings.
- **Run.** One use of the implementation loop on one issue, from its start to its end.
- **Run folder.** The folder that holds what the factory keeps from one run, or from one use of the
  review command.
- **Transcript.** The record of what an agent was told, each step it took with what came back, and
  what it wrote.
- **Turn cap.** The most turns an agent may take.

## F-SEC-2. Starting a run

**FR-1.** When the implementation loop's command is called with a project's repo and an issue
number, the implementation loop shall start a run on that issue.

**FR-2.** When a run starts, the implementer shall do the work the issue asks for.

**FR-35.** When a project has no functional spec or no technical spec, the implementation loop
shall refuse to start the run, and say why.

**FR-36.** When the project setup fails before the run makes any change, the implementation loop
shall refuse to start the run, and say why.

**FR-37.** When the project checks fail before the run makes any change, the implementation loop
shall refuse to start the run, and say why.

*Why:* a run that started on a project whose checks already fail would hand the implementer
failures it didn't cause.

**FR-38.** When the project setup or the project checks add or change a file that the project's
repo doesn't ignore, the implementation loop shall refuse to start the run, and say why.

*Why:* a run commits every change in its copy of the repo, so such a file would be committed with
the run's work.

**FR-65.** When a project gives the implementation loop no way to run the project tests one file
at a time, the implementation loop shall refuse to start the run, and say why.

**FR-66.** When an issue's acceptance branch adds, changes or deletes a file that's on the project's
default branch, the implementation loop shall refuse to start the run, and say which file.

*Why:* the implementer can't change an acceptance test file. An acceptance test in a file the
project already has would keep the implementer from changing that file's other tests.

**FR-67.** Where an issue has an acceptance branch, when a run starts, the implementation loop
shall make the run's first commit hold the issue's acceptance test files.

## F-SEC-3. How a run goes

**FR-3.** The reviewers shall each be a different agent from the implementer.

*Why:* an author's own check of its work is thin, so a separate reviewer is the real check. That
check is what lets the owner trust work no person watched.

**FR-32.** The implementation loop shall give a run the number of rounds its command sets, else the
number the project sets, else 2.

*Why:* the first round reviews the work, and the second reviews the implementer's fixes. LLM
code reviewers mostly find the same bugs as each other, so a third review adds little.

**FR-5.** When the command or the project sets fewer than 1 round, the implementation loop shall
refuse to start the run, and say why.

**FR-26.** When a setting the project sets isn't valid, such as a number of rounds that isn't a
whole number, the implementation loop shall refuse to start the run, and say why.

**FR-6.** The implementation loop shall give the implementer and each reviewer the turn cap the
project sets for it, else the factory's default for it, each time it starts or resumes that agent.

**FR-7.** When the implementer or a reviewer reaches its turn cap, the implementation loop shall end
the run.

**FR-8.** When the implementer finishes the work the issue asks for, the implementation loop shall
start the run's first round.

**FR-61.** The implementation loop shall have each reviewer review the run's work in every round.

*Why:* the doc reviewer checks code comments as well as the specs, so a round that changes only code
still has docs for it to check.

**FR-27.** The reviewers shall each mark each finding it reports as an important finding, a
pre-existing finding, a nit or a finding to check.

**FR-71.** Where a finding is about an acceptance test, the reviewers shall each mark it as a
finding to check.

*Why:* the implementer can't change an acceptance test, so only the owner can fix one.

**FR-23.** When a round's review reports an important finding, the implementation loop shall give
the implementer only the round's important findings and nits, not its pre-existing findings.

*Why:* a pre-existing finding is about code the issue didn't ask to change. Each fix of one widens
the change and gives the next round more code to find problems in, so the rounds go on fixing
things the issue never asked for.

**FR-9.** When the implementer gets findings from a round, the implementer shall fix each one or
decline it with a reason.

*Why:* the implementer owns the work, and a review is feedback to it. A finding can be wrong, and
then the implementer declines it. A finding against a decision the implementer made on purpose
isn't wrong for that reason alone, so the implementer keeps the decision only if its reasons
outweigh the finding.

**FR-68.** When the implementer changes an acceptance test file, the implementation loop shall put
the file back as the run's first commit has it.

**FR-69.** When the implementer thinks an acceptance test is wrong, the implementer shall say which
test and why.

**FR-70.** While an acceptance test file fails, when a round's review ends, the implementation loop
shall give the implementer each failing acceptance test file, with its output.

**FR-24.** When a round's review reports no important finding, the implementation loop shall make
that round the run's last.

**FR-10.** While the run has rounds left, when a round ends, the implementation loop shall start the
next round.

## F-SEC-4. The board and the issue's comments

**FR-11.** When a run starts, the implementation loop shall show on the board that the issue is
being worked on.

**FR-28.** While no review in a run has reported a finding to check, when the run opens its PR, the
implementation loop shall show on the board that the issue's PR is ready for the owner.

**FR-29.** While a review in a run has reported a finding to check, when the run opens its PR, the
implementation loop shall show on the board that the issue needs the owner before work on it can
go on.

**FR-76.** While a review in a run has reported a finding to check, when the run opens its PR, the
implementation loop shall post a comment on the issue that says the issue's PR waits on the owner
because of the findings to check, links the PR, and gives each finding to check by its ID, where
it is and what it says.

**FR-13.** When a run ends without opening a PR, the implementation loop shall show on the board
that the issue needs the owner before work on it can go on.

*Accepted gap:* when the implementation loop itself stops partway, such as when its machine shuts
down, the board still shows the issue as being worked on. This is accepted because the owner
starts each run by hand, so they see when one stops.

**FR-14.** When a run ends without opening a PR, the implementation loop shall post a comment on
the issue that gives the reason.

**FR-34.** When a run ends without opening a PR, the implementation loop shall put the run's work on
a branch on GitHub.

*Why:* the factory can run on any machine, not only the owner's, so nothing kept on the machine is
sure to be there later.

## F-SEC-5. The PR

**FR-15.** When a run's last round ends, the implementation loop shall open a PR for the run's
work.

*Scenario:* Given a run with 2 rounds, where each review reports an important finding, when the
run starts, then the implementer does the work, the reviewers review it, the implementer answers
the findings, the reviewers review those changes, the implementer answers again, and the PR opens
with no review of that last answer.

**FR-16.** The description of a run's PR shall hold `Closes #<number>`, with the number of the
run's issue.

**FR-17.** The description of a run's PR shall say in a few plain sentences what the run changed.

**FR-18.** The description of a run's PR shall list each declined finding, with the reason it was
declined.

**FR-19.** The description of a run's PR shall name each disagreement between a doc and the code
that the run left in place, by the doc item's ID and the code.

**FR-20.** The description of a run's PR shall list each decision the implementer made on a point
the issue and the docs left open, with the text it's about, what was unclear and the decision.

*Why:* the implementer has no one to ask during a run, so the owner checks each such decision at
the PR.

**FR-33.** The description of a run's PR shall name the factory version the run used.

**FR-21.** The description of a run's PR shall list each decision from the issue or the docs that
the implementer wrote into a spec with no reason, as a question for the owner that quotes the
decision and suggests a reason where the implementer has one.

**FR-25.** When a run opens its PR, the implementation loop shall post a comment on the PR that
lists each nit and pre-existing finding the implementer didn't get.

**FR-30.** When a run opens its PR, the implementation loop shall post a comment on the PR that
lists each finding to check from the run's reviews, with what to check.

**FR-62.** Where a comment that the factory posts on a PR lists a finding, the comment shall name the
reviewer it came from.

*Why:* the owner tunes each reviewer from what it reports, and reads the reviews on the PR, often
away from the machine that holds the run folder.

**FR-72.** Where a run has acceptance test files, when the run opens its PR, the implementation
loop shall post a comment on the PR that lists each acceptance test file that passed before the
implementer started.

*Why:* an acceptance test that passes before the work may not check it.

**FR-73.** Where a run has acceptance test files, when the run opens its PR, the implementation
loop shall post a comment on the PR that lists each acceptance test file the implementer changed.

**FR-74.** The description of a run's PR shall list each acceptance test the implementer thinks is
wrong, with the implementer's reason.

**FR-75.** Where a run has acceptance test files, when the run opens its PR, the implementation
loop shall post a comment on the PR that lists each acceptance test file that fails, with its
output.

## F-SEC-6. The run folder

**FR-39.** The implementation loop shall make each run's run folder in the folder the owner sets for
run folders, else in the factory's default folder for them.

*Accepted gap:* the run folder is only on the machine the run was started on, unlike the run's work
(FR-34). A transcript holds what each command an agent ran printed, which can include a secret, so
the factory doesn't put it anywhere others could read it.

**FR-40.** The implementation loop shall write each step of an agent's transcript to the run folder
as the agent takes it.

*Why:* the owner can then read a run that's still going. A run that stops partway, such as when its
machine shuts down, still leaves the transcripts up to where it stopped.

**FR-46.** The implementation loop shall list in the run folder each time it started or resumed an
agent, in order, with which agent it was, its transcript, how it ended, the turns it took, and the
tokens its session had used with each model and what they had cost by the end of that time.

*Why:* the owner compares runs by what they used, such as what a change to the factory did to a
run's cost, or the average cost of a PR. Those comparisons can only be made later if each run's
token and cost detail is kept as it runs.

**FR-44.** When a run starts, the implementation loop shall record in the run folder the factory
version the run uses, what the command was called with, and when the run started.

*Why:* comparing two runs' transcripts needs the factory each one ran, and a run that ends early
names its factory version nowhere else.

**FR-45.** Where a run uses a checkout of the factory's repo with changes not committed, the
implementation loop shall keep those changes in the run folder.

*Why:* the factory version names only the checkout's commit, so without the changes nobody could
tell later what factory the run used.

**FR-63.** The implementation loop and the review command shall each keep in their run folder what
each reviewer handed back from each review, with the ID of each finding and the reviewer it came
from.

*Why:* the owner uses the reviews to tune the reviewers and for evaluations, and to see what each
review found.

**FR-42.** The description of a run's PR shall name the run's run folder.

**FR-43.** When a run ends without opening a PR, the comment that FR-14 calls for shall name the
run's run folder.

## F-SEC-7. Reviewing a PR outside a run

**FR-47.** When the review command is called with a project's repo and a PR's number, the review
command shall review the PR's work with each reviewer.

*Why:* work done outside the factory, such as in the owner's own session, then gets the same review
as a run's work.

**FR-48.** When the review command's review ends, the review command shall print the findings that
FR-23 would give the implementer after a round with the same findings.

*Why:* the PR's author starts the review command, and fixes or declines each of these findings, as
FR-9 has the implementer do.

**FR-49.** When the review command's review ends, the review command shall post a comment on the
PR that lists what FR-25 and FR-30 list for a run, from its review, with the findings it printed in
place of the ones the implementer got.

**FR-64.** When the review command ends without a review, the review command shall say why.

## F-SEC-8. Joining a repo to the factory

**FR-50.** When the init script runs on a project's repo, the init script shall add the factory
plugin to the repo's `.claude/settings.json`.

*Why:* the owner sets a repo up in one step, not by adding the plugin and then doing the rest. A
Claude Code plugin can't run anything when it's installed, so the plugin alone can't set the repo
up. A hook that checks at the start of every session would run in every session in every repo, for
a step that happens once.

**FR-51.** Where the init script has set up a project's repo, when an issue is opened in the repo,
the factory shall add the issue to the board.

*Accepted gap:* on GitHub Free, a private repo's workflows can't read the organization's secrets,
so the factory can't add the repo's issues to the board. This is accepted because the init script
warns the owner when it sets up a private repo (FR-60).

**FR-52.** When the init script runs on a project's repo, the init script shall give the repo the
factory's labels, in place of GitHub's default labels.

**FR-53.** When the init script runs on a project's repo, the init script shall link the repo to
the board.

**FR-54.** When the init script runs on a project's repo, the init script shall add each file that
the repo lacks and that FR-35, FR-36 and FR-37 need for a run to start.

**FR-55.** The init script shall add no issue to the board.

*Why:* the init script is meant for a new repo. In a repo that already has issues, nobody knows what
state they're in, and they may need other work before the factory can take them, such as being
rewritten in the shapes the GitHub standards give. Sorting them out is done in an interactive
session.

**FR-56.** Where a part of a project's repo is already set up as F-SEC-8 asks, when the init script
runs on the repo, the init script shall leave that part as it is, without failing on it.

**FR-57.** When the init script runs in its check mode, the init script shall list each part of the
repo it would set up, and change nothing.

**FR-58.** When the init script adds or changes a file in a project's repo, the init script shall do
it through a PR.

*Why:* `main` is protected, so the init script's files can reach it only through a PR.

**FR-59.** When the init script adds a `Makefile` to a project's repo, the init script shall tell
the owner that the `Makefile`'s `check` target does nothing until the project gives it its checks.

**FR-60.** Where a project's repo is private, when the init script runs on the repo, the init script
shall warn the owner that, on GitHub Free, the repo's GitHub Actions workflows can't read the
organization's secrets, so the issues opened in the repo won't be added to the board.
