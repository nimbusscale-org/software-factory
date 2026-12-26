# Technical spec

The technical spec: what the system must achieve that a user wouldn't see (`TR`, in GEARS), the
architecture (`AD`) and design (`TD`) decisions, each with its reason, and the code standards
(`CS`), that new code could follow or break from anywhere. A decision carried out in one place
lives in that place instead: in the code, as a comment, or, for a setting made on GitHub by hand,
in the how-to doc for that setting.

## T-SEC-1. Terms

- **Ablation run.** A skill run without the standards plugin.
- **Core eval case.** An eval case the owner has chosen for the smallest kind of eval run (TR-48).
- **Check copy.** The copy of the reviewed work that the fact checker works in.
- **Copy.** The working copy, a review copy, a check copy, a validation copy, or the copy of a PR's
  head branch that the planner or the plan reviewer works in.
- **Deploy command.** The command on the app server that puts a new version of a deployed app up.
- **Deploy key.** The SSH key that GitHub Actions connects to the app server with.
- **Doc standards.** The rules a project's docs are written and checked by.
- **Eval.** A set of eval cases that check how an agent does a task, and the code that runs them.
- **Eval case.** One task an eval gives an agent: the repo the agent works in, and the graders for
  what it does.
- **Eval run.** One use of an eval, on some or all of its eval cases.
- **Extended eval case.** An eval case that isn't a core eval case.
- **Grader.** A statement about what the agent did in an eval case, which is true or false.
- **Issue tool.** The tool the workflow gives a role to read the project's issues, with their
  comments.
- **Judge.** One model call that decides whether a grader holds.
- **Message limit.** The size of the largest message the factory accepts from Claude Code.
- **PR tool.** The tool the workflow gives a role to read the project's PRs, with their comments.
- **Prompt file.** A file of the factory's own that holds a prompt the workflow gives a model, or a
  part of one.
- **Reset margin.** How long the factory waits past the usage limit's reset.
- **Result schema.** The shape of a role's result.
- **Review copy.** The copy of the reviewed work that a reviewer works in.
- **Review diff.** The part of the reviewed work that the quality reviewer and the doc reviewer
  review (TR-3, TR-25, TR-406-3).
- **Role.** An agent that the workflow starts to do one task in a run, in the review command or in
  the plan command, or that an eval starts in a role run to do that task.
- **Role run.** One time an eval has a role do an eval case's task.
- **Skill run.** One time an eval starts a Claude Code session on an eval case's prompt, in the
  eval case's repo.
- **Slot hold time.** How long a slot given to a run supervisor (FR-630-2) counts.
- **Validation copy.** The copy of the implementer's answered work that the fix validator works
  in.
- **Waiting script.** The command the run supervisor starts to wait, with no model call, until a
  run's PR merges or needs the run supervisor.
- **Workflow.** The code that carries out runs, the review command and the plan command.
- **Working copy.** The checkout of the project's repo that a run works in.

## T-SEC-2. Architecture decisions

**AD-1.** The workflow is a Claude Agent SDK app.

*Why:* rounds and checked results are too much logic for shell commands around `claude -p`, the
way a shell pipeline grows into a real program. The owner uses Claude Code every day, through a
subscription with a set price and a built-in limit. The Agent SDK runs Claude Code, so runs use
that subscription, and the roles work the way the owner already knows.

**AD-2.** The jobs of a run, of the review command and of the plan command, and the order they go
in, are written in the workflow's code. Each job is done by a role or by the workflow's code. A
role does its one task on its own and hands back its result, and the workflow's code picks the next
job from that result.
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

**AD-16.** The standards plugin's scripts are written in Python 3.10 or newer, using only the
standard library.

*Why:* a script in the standards plugin runs on the machine of each person who loads the
standards plugin, with whatever Python they have, which may be older than the factory's own.

**AD-6.** The workflow is a plain process that any x86-64 machine can host, such as the owner's
computer or a cloud VM.

*Why:* a local process is quicker to change and try again than a workflow in GitHub Actions. Other
kinds of machine, such as an ARM one, are left out because the owner doesn't run the factory on any.

**AD-7.** Only the workflow can use the factory's access to GitHub.

*Why:* the workflow then decides what each role sees. Keeping text from a role, such as the
author's account from the quality reviewer, is a choice of what the workflow passes in, not a rule
the role has to follow.

**AD-8.** Every role uses Opus.

*Why:* Opus gives the best results, and the factory puts results ahead of cost.

**AD-518-1.** Every role but the implementer runs at high effort.

*Why:* high has been good enough for these roles, and nothing has shown a need to go higher. The
reviewers run at high because they're the backstop that catches what the implementer misses. The
implementer is left out because AD-518-2 sets its effort.

**AD-518-2.** The implementer runs at medium effort.

*Why:* medium does the implementer's work as well as high, for less. The reviewers run at high
effort (AD-518-1), so they catch what it misses.

**AD-19.** Every agent a role starts uses Opus.

*Why:* the reason AD-8 gives for the roles holds for the agents they start.

**AD-12.** Each run, each resume of a run, and each use of the review command or the plan command,
happens in its own SFE, which is thrown away when it ends.

*Why:* the factory in the SFE stays the same the whole time, so nothing in a project's repo can
change how the factory works, even when the project is the factory's own repo. A project's setup
can install whatever the project needs, and none of it outlives the SFE, apart from what it leaves
in a run's copies, which a resume needs (TD-381-1). The factory standards and the code that uses
them also come in one version.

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
factory's own, as a skill in the standards plugin.

*Why:* a run and a person's session then follow the same standards, found the same way, on any
machine. The factory's own repo is left out because the standards are changed there. A session
there has to read the version on its branch, and an installed standards plugin would be a second
copy that could be older.

**AD-432-1.** The operations plugin is never loaded in the SFE.

*Why:* a session in the factory's own repo doesn't load the standards plugin (AD-14). So the agents
and other parts that run the factory from a session can't be in the standards plugin, which AD-14
also loads in the SFE, and are in the operations plugin.

**AD-689-1.** GitHub Actions builds the SFE's image from the factory's `main` branch, and publishes
it as a public image in GitHub's container registry.

*Why:* a machine that runs the factory then pulls the image, and needs neither the factory's repo
nor a build of its own.

**AD-689-2.** The operations plugin's commands run the scripts and the code that the newest
published image holds. The operations plugin has no copy of its own.

*Why:* a session keeps the operations plugin it started with, so a copy there could be older than
the image it starts, and pass it options it doesn't know.

**AD-17.** The factory's repos and its board belong to the GitHub organization nimbusscale-org, on
GitHub Free.

*Why:* GitHub's API lets a GitHub App reach only a board an organization owns, and an App's token
expires within an hour and reaches only the repos it's given.

**AD-773-1.** Each deployed app runs as one container, on the server that runs the factory.

*Why:* one way of hosting then fits every project, whatever its app is written in. Nothing an app
needs is installed on the server outside its container.

**AD-18.** One board holds the issues of every project the factory runs on, both the ones the
factory works and the ones the owner works by hand.

*Why:* the owner has one place to see what's being worked on in every repo, and each issue is on
one board, not two.

## T-SEC-3. Code standards

How the factory's code is written, apart from the standards plugin's scripts, which follow AD-16.
Examples are given where they help. A standard gets a Why only when its reason isn't clear from it.

**CS-2.** When code goes over a size limit that a check sets, it's split into smaller parts, and
the limit stays the same.

*Why:* the limits keep the code modular. Raising one to fit the code takes that pressure away.

*Examples:*

- A function with too many branches becomes two functions with clear names.
- A file over the line limit becomes two modules, each with one job.

**CS-3.** A fix for a bug that makes the system do the wrong thing comes with a test that fails
without the fix and passes with it.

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
- A list never holds two shapes of item, such as an `anyOf` picked by a label field. Each shape
  gets its own list, as in the example above.

**CS-10.** The code passes a strict type check.

**CS-11.** Each tool and permission rule a role gets has a comment that says what part of the
role's task needs it.

*Why:* a check of a role's tools against its task (TR-36) can then go line by line, and a line with
no reason goes.

*Examples:*

- `Bash(git diff:*)`: reads the review diff.

**CS-540-1.** A test that needs an SFE built from the change carries the `container` pytest
marker, and skips unless the environment variable `FACTORY_CONTAINER_TESTS` is `1`. No marker
leaves it out of a test run by default.

*Why:* such a test checks the factory as it runs in its image, so it's the only kind that needs
the SFE. The other tests are expected to pass in any environment, so CI's run in the SFE picks
out just these tests by their marker. A run can't build the SFE's image, so its project checks
and acceptance tests pass such a test without running it. When pytest is given one file and a
marker leaves out every test in it, pytest finds no test to run and fails. So an acceptance test
file of such tests would fail for the whole run, if a marker left them out by default.

**CS-796-1.** When several tests start from the same result of a setup that plays a run until it
opens its PR, the setup runs once in each test process, and each test gets a copy of the result.

*Why:* playing the same setup again for each test can take longer than what the tests check. With a
copy of its own, no test depends on another, or on the order they run in.

**CS-13.** The factory's own `[check_tests] ignore` setting matches only the eval cases' files.

*Why:* otherwise someone could set the list to skip the factory's own tests.

**CS-164-1.** When the workflow's code can tell which case a role's task is in, such as whether the
run's issue has a parent, it builds the role's prompt with only that case's instructions. A prompt
never lists the cases and leaves the role to work out which one applies.

*Why:* a role's judgment is used only where it's needed. A role told only what to do in its case
can't pick the wrong case.

**CS-164-2.** When the code makes a name or ID that has to be unique, it builds it from something
that other work going on at the same time doesn't share, such as the time a run started, or the
number of the issue it's for. It doesn't build it from a count that other work also adds to.

*Why:* several runs and sessions work at once. Two that each work out the next number in a count
can pick the same one. That happened with spec item IDs, until each ID started with its issue's
number.

## T-SEC-4. A run's rounds and roles

**TR-1.** The workflow shall act on a role's result only after checking it against that role's
result schema.

**TR-30.** When a role hands back no result, or a result that doesn't fit its result schema, the
role's job shall abort.

**TR-31.** When a role can't do a step its task needs because something FR-645-1 covers doesn't
work as expected, such as a tool call its permission rules refuse or a command it's told to run
failing to run, the role's job shall abort.

*Why:* the workflow can't see a tool call the role's permission rules refuse, or a command that
fails inside the role's session, so the role has to stop and say so.

**TR-35.** When the implementer hands back its result for the work the issue asks for as done
without changing any file other than the acceptance test files that FR-597-1 puts back, the
implementer's job shall abort.

*Why:* the implementer's whole job is to change files, so a result that says it's done with no
change means it didn't do the work.

**TR-36.** The roles shall each have only the tools and commands their task needs.

*Why:* a shorter list of tools means fewer choices for the agent, so it's less likely to be
confused, and it can't use a tool it doesn't need.

**TR-732-1.** The roles whose shell isn't limited to set commands shall each be able to run `gh` in
it, with no GitHub login.

*Why:* most of what a role runs `gh` for, such as its version or its help, needs no login. Refusing
`gh` would refuse the rest of the call it's in too, so one harmless `gh` in a long call could stop
the role. Without a login, `gh` refuses to read even a public repo, so AD-7 still holds.

**TD-732-1.** Every role's permission rules refuse `git push` and `git commit`. This meets TR-36.

*Why:* the workflow makes the commits (TD-7), and only it can use the factory's access to GitHub
(AD-7), so no role's task needs either command.

**TR-526-1.** When the workflow starts or resumes a role whose shell isn't limited to set commands,
the role's copy shall hold the environment the project setup builds.

*Why:* such a role runs the project's code, such as its tests, and the code fails without its
environment. The role would then spend turns chasing failures the work didn't cause. A resumed run's
SFE is new, so the environment built before the stop is gone.

**TR-410-1.** When a setting changes what a role's model calls cost, the role shall use the
cheaper choice once its effect on the role's effectiveness is known, and only when it makes the
role no less effective or the owner accepts the loss.

*Why:* runs use the owner's subscription, which has a usage limit (AD-1), so cost saved leaves room
for more runs. The factory puts results ahead of cost (AD-8), so a cheaper choice is taken only once
its effect on results is known and acceptable.

**TD-26.** Every role gets all of the factory standards. This meets TR-21, TR-22, TR-601-1,
TR-439-1 and TR-648-1.

*Why:* reading the standards and comparing its work against them helps a role's consistency and
quality, and nothing so far shows that having all of them hurts. Each role's prompt says which ones
to read for its task, but the task may need more.

**TR-464-1.** The factory shall leave the comment at the top of a prompt file out of the prompt it
gives a model.

*Why:* the comment lists the spec items the prompt restates, for whoever changes one of them. It
isn't an instruction for the model.

**TR-741-1.** When the factory starts a Claude Code session, whether for an agent or for a single
model call such as a judge's, the factory shall apply its message limit to the session.

*Why:* the Agent SDK ends a session when a message is over the session's limit, and the Agent SDK's
own limit is too low for a turn that reads a few pictures. The transcript lines Claude Code sends
for FR-40 hold each picture twice, as text a third bigger than its file, and one message can hold a
whole turn's results. There's still a limit, so a message that's out of hand is refused.

**TR-806-1.** When the factory starts or resumes an agent, the factory shall apply its compaction
window to the agent's session.

*Why:* an agent whose context is compacted partway loses the detail of what it read, and Claude
Code's own window compacts well before the model's context is full.

**TD-528-1.** No role's prompt, and no message the workflow sends a role, states the role's turn
budget. This meets FR-528-1.

*Why:* an agent that knew its budget could cut its work short to fit it. The budget only shows
that the agent has gone off course, or that its issue may have been too big.

**TD-35.** The implementer can start explore agents, which search the working copy and hand back
what they found. This meets TR-36.

*Why:* the implementer starts in a repo it hasn't read, and in people's own Claude Code sessions,
Claude Code's built-in Explore agents are how a session in a new repo finds where a change goes. A reviewer starts from
the changes it reviews, which tell it what changed and what to look at. An explore agent hands back a
summary, not the files it read, so a wrong summary could cost a reviewer a finding.

**TR-3.** The review diff of a run's round shall be the work the implementer did before the round.

**TR-21.** The quality reviewer and the doc reviewer shall each have access only to the number and
body of the run's issue, the docs and code as they stand when the round starts, the round's review
diff, the names of the run's acceptance test files, which checks of the check step passed on the
reviewed work, and the factory standards.

*Why:* the author's reasons sway a review, such as in commit messages, the PR's description or the
implementer's account of its work. A reviewer that reads them may accept a choice because it's
explained, or look only where the author points. A fresh reviewer that couldn't see them has found
bugs the author missed. A reviewer learns which checks passed, since otherwise it spends turns checking by hand
what they already settle, such as whether a spec ID exists. A reviewer gets the issue's number,
since a new spec item's ID carries the number of the issue it was added for, so without it the
reviewer can't check that ID.

**TR-648-1.** The decision reviewer shall have access only to what TR-21 lets the doc reviewer
have, with the docs and code as they stand when the decision reviewer starts, and the run's changes
up to then, in place of TR-21's, and the text the implementer's last result gives for each
disagreement under FR-19 and each decision under FR-20, the path of each protected file the run's
work changes with the reason the implementer's last result gives for it (FR-647-3), and the
project's issues, without changing them.

*Why:* TR-21 keeps the author's reasons from a reviewer, so an explanation doesn't sway it.
Checking the implementer's decisions, and its reasons for changing protected files, is the decision
reviewer's whole task, so it sees them as the implementer wrote them. The owner's decisions it
checks them against can be in any of the project's issues, such as the run's parent issue.

**TD-590-1.** The decision reviewer reads the project's issues through the issue tool. This meets
TR-648-1 and AD-7.

*Why:* the reason TD-60 gives for the fact checker holds for the decision reviewer.

**TD-28.** The quality reviewer's and the doc reviewer's review copies are each a git repo with one
commit, the factory's own, with a fixed message, which holds the docs and code as they stood
before the round's review diff. So each has none of the run's history. This meets TR-21.

*Why:* the implementer's commit messages stay out of the review copy.

**TD-29.** The quality reviewer's and the doc reviewer's review copies each hold the round's review
diff as changes not yet committed. This meets TR-21.

*Why:* both reviewers' prompts review the changes not yet committed, the same case as a person
checking their own work before a commit, so one prompt covers both.

**TD-22.** The reviewers in a round run at the same time. This meets FR-600-1.

*Why:* a round then takes only as long as its slowest reviewer.

**TD-23.** Each reviewer works in a review copy of its own. This meets TR-21 and TR-648-1.

*Why:* what one reviewer's commands leave in its review copy, such as files the quality reviewer's
tests write, then can't reach another reviewer's review copy. There, `git diff` and the doc check
script would take them for part of the review diff.

**TD-27.** Every reviewer labels its findings with one set of finding labels, each defined once, by
the kind of problem it names. This meets FR-596-1.

*Why:* a reviewer with a rule for each finding label marks findings more consistently than one that
only picks among the marks. A kind of finding then has one definition, and one way to say why it
was raised, whatever reviewer raises it. Which reviewer checks what is then a matter of which
finding labels each one looks for, so a check can move from one reviewer to another, or to a new
reviewer, without changing what its finding label means.

**TD-34.** The review rubric, which defines the finding labels and how a reviewer or the fact
checker picks one, is part of each reviewer's prompt and of the fact checker's, not of the factory
standards. This meets FR-596-1 and FR-111.

*Why:* the factory standards are in the standards plugin for the agents in people's sessions too,
and those agents never label or mark findings. A role can also skip a file its prompt tells it to
read, but it can't skip text in its prompt.

**TD-69.** The workflow looks up on GitHub whether the run's issue, or the issue the PR closes in the
review command, has a parent issue. It adds FR-167's rule to the doc reviewer's prompt only when it
has one, so the prompt never holds the rule for the other case. This meets FR-167 and FR-168.

*Why:* the workflow knows which case the work is in, so the reviewer doesn't have to judge it. A
prompt that held both cases would leave that call to the reviewer, and it could get it wrong. The
rule depends on the run, and the factory standards are shared with the agents in people's sessions,
so it can't go in them.

**TD-58.** The fact checker is a role of its own, not a step in a reviewer's task. This meets
FR-601-1.

*Why:* what a reviewer reads sways what it looks for, so the quality reviewer and the doc reviewer
have access to little beyond the work (TR-21). The fact checker answers a question a reviewer
already raised, from sources outside the repo, so it can read what a reviewer can't.

**TR-601-1.** The fact checker shall have access only to the number and body of the run's issue,
the docs and code as they stood and the changes that TR-21 or TR-648-1 gives the review whose
findings it checks, the findings it checks, the names of the run's acceptance test files, the
factory standards, the project's issues, and the web through web search and web fetch, apart from
the project's PRs and commits on GitHub.

*Why:* the author's reasons sway a check as they sway a review (TR-21), so the fact checker doesn't
see them either. It gets the issue's number for the reason TR-21 gives. The
facts it checks are outside the repo, so it also reads the project's issues and the web.

**TD-59.** The fact checker works in a check copy of its own. This meets TR-601-1.

*Why:* the reason TD-23 gives for a review copy of its own holds for the check copy.

**TD-601-2.** Each check copy is a git repo with one commit of the factory's own, which holds the
docs and code as they stood before the changes of the review whose findings it checks, with those
changes added. This meets TR-601-1.

*Why:* the reason TD-28 gives for a review copy's commit holds for the check copy.

**TD-439-1.** The fix validator is a role of its own, apart from the reviewers and the fact
checker. This meets FR-440-1.

*Why:* it reads the implementer's reason for each decline, to judge whether the reason holds. The
author's reasons sway a review, so TR-21 and TR-601-1 keep them from the quality reviewer, the doc
reviewer and the fact checker.

**TR-439-1.** The fix validator shall have access only to the number and body of the run's issue,
the docs and code as they stand after the answer it checks, that answer's changes, the findings it
checks, with what the fact checker ran or read and what that showed for each one the fact checker
marked, the implementer's answer to each, its own reason for each from its first check when it
checks a second time, what TR-744-4 gives it in a continuation, and the factory standards.

*Why:* a decline's reason can be that the issue doesn't ask for the work, so it reads the issue's
body. It gets the issue's number for the reason TR-21 gives. It reads all the docs and code, since a
fix that covers only part of its finding often shows in code the answer's changes don't touch. It
gets no account from the implementer of how it fixed a finding, since it judges a fix from the
code.

**TR-744-4.** When the fix validator checks the implementer's answer to a fix request, the workflow
shall give it the fix request in place of findings, each change to the run's work that isn't on the
run's PR in place of the answer's changes, other than the acceptance test files as FR-744-2 took them
in, and the implementer's reason for each protected file those changes touch.

*Why:* those changes all go on the PR together (FR-744-15), and some can be from a continuation that
stopped before its check. The acceptance test files as they were taken in aren't the implementer's
work. FR-744-13 has the fix validator judge whether a change to a protected file is needed.

**TR-467-1.** When the changes the fix validator gets (TR-439-1, TR-744-4) are in no file, the fix
validator's message shall say that the answer changed no file.

*Why:* an answer that changes no file, such as one that only declines findings, has an empty diff.
Without the message saying so, the fix validator takes the empty diff for one it couldn't get, and
stops (TR-31).

**TD-439-2.** The fix validator works in a validation copy of its own. This meets TR-439-1.

*Why:* the reason TD-23 gives for a review copy of its own holds for the validation copy.

**TD-439-3.** Each validation copy is a git repo with one commit of the factory's own, which holds
the docs and code as they stood before the changes the fix validator gets, with those changes not yet
committed. This meets TR-439-1 and TR-744-4.

*Why:* the implementer's commit messages stay out of the validation copy, as TD-28 keeps them out of
a review copy.

**TD-444-1.** The comment check is a job the workflow's code does, with model calls on each code
comment, not a role. This meets FR-444-1.

*Why:* a role is an agent, which makes its own calls on what to read and what to run. A call that
gets everything it needs in its message needs no session, tools, turn cap or user of its own.

**TR-439-4.** The fix validator shall start each check in a new session.

*Why:* in a resumed session it would remember how it expected a finding to be fixed, and may reject
a fix that works but isn't the one it had in mind. Its second check still gets its reasons from the
first (TR-439-1), but not the thinking behind them.

**TR-439-5.** When the fix validator's result doesn't say, exactly once for each finding or fix
request it was given, whether it accepts the implementer's answer to it, the fix validator's job
shall abort.

*Why:* a finding or a fix request with no verdict would reach the PR with nothing having checked its
answer.

**TR-439-6.** When the fix validator's result gives a verdict for a finding or a fix request it
wasn't given, the fix validator's job shall abort.

**TD-60.** The fact checker reads the project's issues, with all their comments, through the issue
tool, which runs in the workflow's process. This meets TR-601-1 and AD-7.

*Why:* the factory's GitHub token then never reaches the fact checker's Linux user (TD-32). Reading
GitHub's web pages without a token would work only for a public repo. The fact checker gets all the
comments because the owner's newest decision can be in the last one.

**TD-601-1.** The workflow gives each finding an ID made of its round and its place among the
round's findings from every reviewer, with the decision reviewer's findings placed after every
finding of the round, in the order the decision reviewer hands them back, such as `R1-3` for the
third finding of the run's round. This meets FR-18, FR-63 and FR-76.

*Why:* the workflow numbers the findings from every reviewer in one list, so each ID names one
finding wherever it appears: in the implementer's message, the fix validator's and the PR. The ID
doesn't say which reviewer a finding came from, since the implementer has no need to know. It has
no letter before the number, so it can't be taken for a finding label.

**TR-22.** The implementer shall have access only to the number and body of the run's issue, the
working copy, the factory standards, the findings the workflow gives it, with the fix validator's
reason for each one FR-440-4 gives it, the code comments the comment check flagged, what failed in
the check step with its output (FR-794-1), a continuation's fix request, the commits TR-744-2 names,
the files TR-756-1 lists, the notice TR-756-2 gives, and the web through web search and web fetch.

*Why:* an agent in a run is short-lived and may work on any machine, so anything it needs has to be
written where every agent can read it, not in Claude Code's memory. It gets the issue's number,
since each spec item it adds gets an ID that carries that number.

**TR-739-1.** The implementer shall be able to change each file in the working copy, apart from the
files in its `.git` and the lines of the acceptance test files that FR-597-1 keeps.

*Why:* Claude Code has its own list of protected paths, such as `lefthook.yml` and most of
`.claude/`, and can refuse each write to one whatever the role's permission rules allow. Work that
needs such a change would then end with no PR. The files in `.git` are left out to guard the
factory's access to GitHub (AD-7). Git runs the hooks and other commands they name, and the workflow
runs git in the working copy. TD-33 keeps those commands from that access too, but only while every
such git command runs as the implementer's user.

**TR-739-2.** When a call of the implementer's needs an approval that the workflow doesn't give, the
workflow shall refuse the call without ending the implementer's session.

**TD-468-1.** The check of FR-468-1 is the factory's own code, apart from the doc check script. It
meets FR-468-1.

*Why:* the doc check script is in the factory standards, which people's own sessions run too, and a
session can add a spec item with no issue whose number its ID could carry.

**TD-647-1.** A project sets its protected files as a list of plain paths from the repo's root, with
no `.gitignore` patterns, and none of them empty or starting with `/`. An entry that ends in `/`
covers each file under that folder, including the files in its subfolders at any depth. It meets
FR-647-1.

*Why:* code that checks a path against the list, such as a hook in a person's session, can then
match it without a library.

**TR-794-1.** When the implementer finishes the work the issue asks for, its answer to the comment
check, its changes in answer to a round's findings, to the findings that FR-440-4 or FR-590-11 gives
it or to a fix request, or a try that FR-794-1 gives it, the implementer shall run the project's
linters and type checks, the tests its change affects, and the checks the factory standards give for
its change, where the tests its change affects are the tests it added or changed, the tests of the
code it changed and of the code that uses that code, and the issue's acceptance tests.

*Why:* the check step runs all of the project's checks on each result (FR-162). A full run of them
by the implementer would take as long again, on the same code.

**TR-13.** When the checks TR-794-1 calls for find a problem the implementer's change caused, the
implementer shall fix it before it hands back its result, unless the factory standards say the problem isn't the
implementer's to fix.

**TD-3.** The implementer keeps one session for the whole run, and resumes it each time the
workflow gives it something to answer. This meets FR-9.

*Why:* handling a finding needs the implementer's own reasons, such as why it made a choice the
finding questions. Without them, a fix can undo a decision.

**TD-410-1.** A role the workflow resumes in the SFE it started in uses the 1-hour prompt cache, and
every other role uses the 5-minute prompt cache. Each role sets its cache life, so none takes Claude
Code's default. This meets TR-410-1.

*Why:* on a Claude subscription, Claude Code keeps a session's prompt cache for 1 hour unless told
otherwise. Writing to the 1-hour cache costs twice the input price, and writing to the 5-minute
cache costs 1.25 times. Reading from either costs the same. A role that's never resumed in the SFE
it started in, such as a reviewer, which a run starts once (FR-458-1), makes its model calls seconds apart, so
a 5-minute cache doesn't run out between them. In the runs measured on 2026-12-03, the 5-minute
cache would have cut the reviewers' cost from $46 to $37, and it never ran out. The implementer is
resumed after the reviewers work (TD-3), which can take longer than 5 minutes. When a cache runs
out, the next call writes the session's whole context again. In the same runs, the implementer's
5-minute cache would have run out 10 times, and its cost would have gone up. A role that relied on
the default would leave its cache life implied, so each role says which one it uses. A run that
stops on the usage limit or with its machine is resumed hours later, so a role resumed only then
would pay twice as much to write the 1-hour cache, which would run out before the resume.

**TD-443-1.** The comment check's calls use Sonnet. This meets FR-443-1 and FR-443-2.

*Why:* in a test on 87 code comments from real runs, with a comment counted as flagged when 2 of 3
tries flagged it, Sonnet caught 26 of the 34 comments that break a rule in a way a reviewer marks
important, and flagged 1 of the 47 that break none. Opus caught 32, but flagged 7 that break none.
Haiku flagged 10 that break none. Sonnet's tries gave the same answer most often.

**TR-443-1.** The comment check's call for a code comment shall have only the comment, its file's
path, the code around it, and the text of each spec item the comment cites.

*Why:* the call is cheap because it sees one comment at a time. The file's path tells a test from
other code, which the rules treat differently.

**TD-443-2.** The comment check calls the model 3 times on each code comment, and flags the comment
when at least 2 of the calls flag it. This meets FR-443-1 and FR-443-2.

*Why:* the test that chose Sonnet (TD-443-1) counted a comment as flagged this way, so its numbers
hold for this way only.

## T-SEC-10. The working copy and run branch

**TR-524-1.** When a run opens its PR or is refused, or a continuation has put its change on the
run's PR, the workflow shall remove the run's copies.

**TR-524-2.** When a run ends after the admission phase without opening its PR, or a continuation
ends before its change is on the run's PR, the workflow shall keep the run's copies.

*Why:* a resume needs them, for the reason TR-381-5 gives.

*Accepted gap:* the copies of a run that's never resumed stay on the machine until the owner
deletes them. Some of their files belong to the roles' users (TD-32), so deleting them by hand can
need root. This is accepted because few runs stop partway.

**TR-521-1.** The factory shall make each run's copies on the machine that hosts the run's SFE
reachable from outside the SFE only by the owner.

*Why:* the roles' users (TD-32) have user IDs that other people on the machine can have, so the
copies' own modes don't keep those people out.

**TD-7.** The workflow commits the implementer's changes to the run branch in the working copy.
This meets FR-15.

*Why:* a commit needs no judgment, so the workflow's code makes it (AD-2).

**TD-664-2.** A run branch is named `factory/issue-<issue number>-<date>-<time>`, with the date and
time the run started in UTC, such as `factory/issue-123-20261129-140000`. It meets FR-664-1.

*Why:* the operations plugin's hook tells a run's PR from any other by its branch's name.

**TD-8.** The workflow makes the commits TD-7 calls for each time the implementer hands back its
result. This meets TR-3.

*Why:* each review diff is then the difference between two commits.

**TD-9.** The message of each commit TD-7 makes is the one the implementer's result holds, except
for the commit of changes that no result holds when a run ends, which has a fixed message that says
so. This meets FR-15 and FR-34.

*Why:* the doc standards put a change's history in its commit message, and only the implementer
knows that history. A run that ends without a result has no message from the implementer to use.

**TD-381-1.** Each run's copies are on the disk of the machine that hosts the run's SFE, in a folder
next to the run's run folder, which the SFE mounts. This meets FR-381-2 and TR-524-2.

*Why:* a machine that stops loses the SFE but keeps its disk, so the copies survive in step with the
agents' transcripts, which the run folder keeps step by step (FR-40). Pushing the run branch after
each commit wouldn't keep them in step. The workflow commits only when an agent hands back a result
(TD-8), so a stop partway through an agent's work would leave its files behind its session.

**TD-381-2.** Each of a run's copies has a path set by the run and by the job it's for, so a resumed
run's copy for a job is at the same path as before. This meets FR-381-2.

*Why:* Claude Code files an agent's session under the folder the agent ran in. At any other path it
wouldn't find the session, and the agent couldn't be resumed.

**TD-430-1.** A GitHub Actions workflow in each project's repo, which runs when an issue closes,
deletes the branches FR-430-1 names. This meets FR-430-1.

*Why:* it covers every way an issue closes, such as with no merged PR, which deleting the branches
when a PR merges wouldn't. An agent doesn't delete them, since GitHub holds the only copy of work that
isn't merged, and a mistake there can't be undone.

**TD-430-2.** When a delete fails, the GitHub Actions workflow TD-430-1 calls for fails and names the
branch, unless it finds that the branch is already gone. This meets FR-430-1.

*Why:* a pass would hide a branch that's still there. A branch that's gone leaves nothing to fix, such
as a merged PR's branch that GitHub itself deleted first.

## T-SEC-15. Resuming a run

**TD-381-3.** The workflow resumes each agent that a resumed run carries on from the agent's
transcript in the run folder. This meets FR-381-2.

*Why:* a new session would pay again to work out what the agent already knew, and could undo
choices whose reasons it doesn't have (TD-3).

**TD-381-4.** The workflow records in the run folder what each job of a run hands back, when the job
finishes, and a resumed run reads it back from there. This meets FR-381-2.

*Why:* what a job hands back is otherwise held only by the workflow's process, which is lost when
the run stops. A resume would then have to run each finished job again, and pay for it twice.

**TD-381-6.** A resumed run runs the workflow's code for the run again from its start, and each job
whose record is in the run folder (TD-381-4) hands back what its record holds, in place of running
again. This meets FR-381-2.

*Why:* a new run and a resumed run then go through the same code. A resume needs no code of its own
to find where the run stopped, and no tests of its own to keep that code right.

**TD-744-1.** Every resume goes through the same code, whatever it's for, from the command that asks
for it to the end of the run. What it's for decides only whether the factory refuses it, and whether
the run gets a fix request. This meets FR-381-2 and FR-744-1.

*Why:* with separate ways to carry on a run, each change to how a run is carried on would have to be
made in each of them. With one, a continuation that stops partway, such as on the usage limit, is
resumed like any other run.

**TD-744-2.** A continuation that finds no whole working copy of the run, such as after TR-524-1
removed the run's copies, makes the working copy again from the run branch on GitHub, at the path the
run's working copy had (TD-381-2). So does one with a new fix request whose merge under TR-744-3
fails. This meets FR-744-1.

*Why:* a run pushes all its work before it opens its PR, so the run branch holds every change the
implementer's session made. No copies of a run that opened its PR then have to be kept on the
machine. The run branch on GitHub also holds any commit someone else put on the PR, so the
continuation's push adds to it. After a failed merge, making the copy again gives up a stopped
continuation's changes, whose fix request is answered again (FR-744-22).

**TR-744-3.** While a run's working copy is kept from a continuation that stopped partway, when a
continuation of the run starts or is resumed, the workflow shall merge into the copy each commit that
the run branch has on GitHub and the copy lacks, before it starts any agent.

*Why:* the continuation's push would otherwise fail after the agents' work was paid for, and again
in each later continuation, since the workflow never overwrites the run branch.

**TR-744-2.** When a continuation starts or is resumed, and commits the run didn't make have changed
files on the run branch since the run last put work on its PR, the workflow shall tell the
implementer which commits they are.

*Why:* the implementer's session holds the files as it left them. It would otherwise work from what
it remembers, and could undo someone else's change, such as the owner's fix or a merge that resolved
a conflict.

**TR-756-1.** When the workflow gives the implementer its first message after a continuation starts,
or after one is resumed with newer commits on the run branch, the workflow shall list in the message
each acceptance test file that was added, changed or deleted since the run last put work on its PR, on
the acceptance branch or by someone else on the run branch, and each other file of the run's work that
someone else changed on the run branch since then.

*Why:* these are the files the implementer's session remembers wrongly. The commits TR-744-2 names
don't show a change on the acceptance branch, or which of the files the implementer has to read again.

**TR-756-2.** When a continuation whose fix request takes in earlier ones (FR-744-22) makes the
working copy again (TD-744-2), the workflow shall tell the implementer that its changes for the
earlier ones are gone.

*Why:* the implementer's session remembers making those changes. It would otherwise count on them, and
answer only the latest fix request.

**TR-744-1.** When the factory is asked for a continuation of a run whose job list (TD-381-4) has no
record that the run opened its PR, the factory shall refuse the continuation.

*Why:* the resumed run would open the PR again, since it runs each job again that has no record
(TD-381-6). A run whose machine stopped just after it opened its PR has no such record.

**TD-527-1.** A job's record in the run folder (TD-381-4) is the last thing the job writes, after
its commit and after its lines in the run folder's other lists (FR-46, FR-63, FR-444-7, FR-448-2,
FR-591-1), and after its end in the run's progress file (TD-745-1). This meets FR-381-2.

*Why:* a resumed run doesn't run a job that has a record again (TD-381-6). A record written first
would let a stop after it lose whatever the job hadn't written yet.

*Accepted gap:* a stop after a job's other lines and before its record runs the job again in a
resume, and can leave a second line for it in another list. It's accepted because the gap is a few
milliseconds long.

**TD-527-2.** A job's record in the run folder (TD-381-4) holds each fact about the job that the
workflow's code reads after the job, such as each commit the job made and the commit it started
from. The workflow's code reads no such fact from a copy. This meets FR-381-2.

*Why:* a resumed run hands back the record in place of running the job again (TD-381-6). By then a
later job can have changed the copy, such as the working copy's last commit.

**TD-527-3.** No two jobs of the same kind run at the same time. This meets FR-381-2.

*Why:* a job's record (TD-381-4) is found by its kind, the continuation it's part of, if any, and its
place among the jobs of that kind there. Two jobs of one kind that ran at once would take their
places in whichever order they began, so a resumed run could match a record to the wrong job.

**TD-745-1.** The workflow keeps the jobs that FR-745-2 lists, their times and the progress
comment's ID in a progress file of its own in the run folder, apart from the jobs' records
(TD-381-4). This meets FR-745-5.

*Why:* the jobs' records can't supply the times. They hold none, and both reviewers'
records are written only once both reviews have ended.

**TR-745-2.** When the workflow can't read or write a run's progress file (TD-745-1), the workflow
shall carry on with the run, without the progress it couldn't read or write.

*Why:* the progress file only feeds the progress comment, and a run's work is worth more than the
comment.

**TD-523-1.** The record of how a run ended (FR-429-2) holds the type of the usage limit the run
ended on, and the limit's reset time, as fields of their own. Both are empty when the run didn't end
on the usage limit. This meets FR-381-11.

*Why:* whoever started the run can wait for a limit that resets within hours, and then resume the
run. In fields of their own, a script that does the waiting can read the limit and its reset time,
with no need to pick them out of the reason's text.

**TR-381-4.** When the workflow first resumes an agent in a resumed run's SFE, the workflow shall
tell the agent that its work stopped and goes on in a new SFE, where only its copy's files were
kept, or only the files on the run branch when TD-744-2 made its copy again.

*Why:* an agent that thinks it's in the same SFE would count on things that are gone, such as a
server it started or a file it left in `/tmp`. It would then spend turns working out why they're
missing.

**TR-524-3.** When the workflow resumes an agent whose job didn't finish, in a resumed run's SFE,
the workflow shall give the agent, after the notice TR-381-4 gives, a message that asks it to carry
on its task and hand back its result, and that holds the job's own message only when the session's
transcript doesn't hold it.

*Why:* the job's own message can be missing from the transcript, such as when the machine stopped
as the workflow sent it.

**TR-524-4.** When the workflow first resumes an agent in a resumed run's SFE for a job that starts
after the resume, the workflow shall give the job's own message after the notice TR-381-4 gives,
with no request to carry on a task.

**TR-381-5.** When the factory is asked to resume a run, and a copy that an agent the resume would
carry on worked in is missing from the machine for any reason but TR-524-1, the factory shall refuse
the resume.

*Why:* a resumed agent's session holds the changes it made to its copy's files. Without the copy,
the agent would carry on from changes its files don't have.

**TR-381-6.** When a run starts, the factory shall record in its run folder the ID of the image its
SFE is made from.

*Why:* a resume needs the exact image the run started with (FR-381-8). A tag such as `latest` moves
to each new image, so a resume that went by the tag could get newer factory code.

**TR-522-1.** When a run's SFE ends, and the run's copies folder is empty, the factory shall remove
the folder that holds it.

*Why:* most runs open their PR, and the workflow then empties their copies folder. Without this,
each of those runs would leave an empty folder next to its run folder.

**TD-381-5.** A resumed run's SFE is made from the image whose ID the run's run folder records. This
meets FR-381-8.

*Why:* building the image again from the run's commit could give a different image, since the build
installs the newest Debian packages of the day, such as git and gh. The image is usually still on
the machine, since a run is resumed only on the machine it ran on (FR-381-1).

**TR-525-1.** Where the factory is asked to wait for the usage limit's reset, when a run or a resume
of a run ends on the 5-hour usage limit of the owner's Claude subscription, the factory shall wait
until its reset margin has passed since the limit reset before it exits.

*Why:* the run supervisor that started the run then makes no model call before the limit resets
(TR-654-1). It waits for no other limit, since another limit can reset days later.

**TR-525-2.** When the factory resumes a run, the factory shall move the record of how the run
ended, if it has one, into the record of the resume (FR-381-10).

*Why:* the record of how a run ended then holds only the run's last end (FR-429-2), and holds none
while a resumed run goes, as for a run that's going. A run with no recorded end and no SFE running
it is then one whose machine stopped.

**TR-525-3.** When the factory is asked to resume a run whose run folder has no job list
(TD-381-4), the factory shall refuse the resume.

*Why:* without its job list, a resumed run couldn't hand back what its finished jobs handed back
(TD-381-6), and would do them again. A run whose factory version writes no job list has none, and so
does a run that stopped before it wrote its job list, which did no work a new run would do again.

## T-SEC-5. GitHub and the PR

**TD-4.** The implementer's last result holds the text that FR-17, FR-19, FR-20, FR-21, FR-590-2
and FR-74 call for, and the reason for each file that FR-647-3 calls for, which the workflow puts
in the PR's description. So each of the implementer's
results holds that text for its whole change so far, not just for its latest answer.

*Why:* only the implementer knows what it changed. A later result can undo an earlier decision,
settle a disagreement, or make an acceptance test the implementer thought was wrong pass, and only
the implementer knows when it has.

**TD-5.** The workflow keeps the implementer's last answer to each finding, from all of its
results, and lists each finding whose last answer is a decline in the PR's description, with its
reason. This meets FR-18.

*Why:* the implementer's last result covers only the findings in the last message it got. A finding
declined in an early round isn't in it. A finding the implementer fixes after the fix validator
gives it back (FR-440-4) has a fix as its last answer, even when it was declined before.

**TD-6.** The workflow writes the line of the PR's description that FR-603-1 calls for.

*Why:* the workflow already has the issue number.

**TD-664-1.** The description of a run's PR lists protected files under the heading
`## Changes to protected files`, each on a line that starts with the file's path in backticks, as in
"- `ruff.toml`: ", then the reason. It meets FR-647-3 and FR-664-1.

*Why:* the operations plugin's hook has no access to the factory's code, so it finds the listed
files by this format.

**TR-745-1.** When a request to post or update the progress comment hasn't ended after its time
limit, the workflow shall stop the request and count it as failed.

**TR-745-3.** When the workflow can't print a line that FR-745-7 calls for, the workflow shall carry
on with the run.

*Why:* the line only shows how far the run has got, and a run's work is worth more than the line.

**TR-745-4.** When a request to post the progress comment fails, the workflow shall look for the
comment on the issue before it posts the comment again.

*Why:* GitHub can post the comment and its reply still get lost. A second post would then leave the
issue with two progress comments, the first of which would never change again.

## T-SEC-6. Outside data

**TR-14.** When the workflow reads outside data other than a role's result, such as a reply from
GitHub or a project's settings, the workflow shall check it against a schema for that data before
acting on it.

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
meets AD-7, TR-21, TR-22, TR-601-1, TR-439-1 and TR-648-1.

*Why:* a role's shell can run any command its tool permissions allow. The operating system's file
and process permissions are what stop it reading or changing what isn't its own, such as the
GitHub token in the workflow's process, or another role's working copy or review copy.

**TD-33.** The workflow runs the project's code only as the user of the role whose copy it runs
in, such as the project setup, the project checks, and every git command in the working copy,
since git runs the hooks, filters and other commands that the working copy's git config names.
This meets AD-7 and TR-22.

*Why:* the implementer can change the project's code. Run as the workflow's user, that code could
read the GitHub token from the workflow's process.

**TR-689-1.** The same SFE's image shall work for each owner, whatever user ID the owner has on the
machine, other than root's and the IDs the image gives its own users.

*Why:* a published image is built once, for everyone. The files a run writes in its run folder still
have to belong to the owner.

**TR-689-2.** When the factory publishes the SFE's image, the image shall come from a commit no
older than the one the last published image came from.

*Why:* a run uses the newest published image, so an older one published last would take back changes
that runs already have.

**TR-790-1.** When a role runs a project's tests that use Chromium or WebKit through the version of
Playwright that the SFE's image holds, the SFE shall give the tests a browser they can start, with
no download.

**TR-790-2.** When the acceptance test writer runs an end-to-end test, the factory shall run it with
no browser, and no library a browser needs, installed on the owner's machine.

**TR-791-1.** The page check shall need no browser, and no library a browser needs, installed on the
owner's machine.

**TR-791-2.** When a page hasn't loaded, or shows nothing (FR-791-8), after the page check's load time
limit, the page check shall stop waiting and check the page as it is then.

*Why:* an app often draws its page some time after the browser has loaded its files, so a page that's
blank at first can still work.

**TD-790-1.** The SFE's image holds Playwright, with its own builds of Chromium and WebKit. This
meets TR-790-1, TR-790-2 and TR-791-1.

*Why:* one image then serves every project, with nothing to set up on the machine. A second image,
for projects with a UI, would only spare the others the browsers' download. The browsers are in a
layer near the start of the image, so a machine downloads them again only when that layer or one
before it changes, such as for a new version of Playwright or of Node.

## T-SEC-8. The board, the init script and deployed projects

**TD-30.** The board's settings that GitHub's API can set, the organization's issue types and each
linked repo's issue labels are set by the factory's own code, not by Terraform or Pulumi. This
meets FR-11, FR-13, FR-29, FR-603-2, FR-597-2, FR-120, FR-603-3 and FR-157, which need the statuses
on the board, and FR-52.

*Why:* neither the Terraform GitHub provider nor the Pulumi one built from it has resources for
this kind of board, so a tool like Pulumi would need custom code making the same API calls, plus
its own state to keep.

**TD-31.** The code TD-30 names sets them from a board file and the statuses, issue types and issue
labels in the factory's config. It's safe to run again, and has a check mode that lists how GitHub
differs without changing anything. This meets FR-11, FR-13, FR-29, FR-52, FR-603-2, FR-597-2, FR-120,
FR-603-3 and FR-157.

*Why:* the file is what's intended and committed, and the board is what's set up, so the check can
tell the two apart.

**TD-20.** The init script sets up only the repo it runs on, and leaves the board's own settings
and the organization's issue types to the code TD-30 names. This meets FR-52 and FR-53.

*Why:* the board and its issue types belong to the organization, and every repo shares them, so
they aren't any one repo's setup.

**TR-37.** When the init script runs on a project's repo that has no commits, the init script shall
leave the repo as it is.

*Why:* the init script's PR (FR-58) needs a branch to merge into.

**TR-774-1.** The container of a deployed project shall serve the app over HTTP on the port that the
environment variable `PORT` gives.

**TR-774-2.** When the app server hasn't finished a deploy after the deploy workflow's time limit
for it, the deploy workflow shall stop waiting and count the deploy as failed (FR-774-7).

*Why:* a later deploy waits for the one that's going, so a stuck one would hold up the commit that
fixes it.

**TD-774-1.** The deploy workflow publishes a deployed project's image in GitHub's container registry
as `ghcr.io/<owner>/<repo>:latest`, in lowercase, and the app server runs the image with that
name. This meets FR-774-3.

*Why:* the server can work out the image's name from the repo's name alone. The workflow's own GitHub
token can both publish and pull the image, so no registry needs a login of its own.

**TD-774-2.** The deploy workflow asks the app server for a deploy over SSH, with the server's
host key checked, as the user `deploy`, with `<owner>/<repo>` as the SSH command and the workflow's
own GitHub token on standard input. This meets FR-774-3.

*Why:* a deploy starts only when there's a new version to put up. A server that checked for one every
minute would nearly always find none, and each check would add load on GitHub's API.

## T-SEC-9. The review command

**TR-25.** While the review command runs, the review diff shall be the PR's changes since its head
branch branched off its base branch.

*Why:* that's the diff GitHub shows for the PR, so the review covers the work the PR would merge.

**TR-26.** While the review command runs, the quality reviewer, the doc reviewer and the fact
checker shall each have access only to what TR-21 and TR-601-1 let it have in a run's round, with the
number and body of the issue the PR closes in place of those of the run's issue, or no issue's
number or body when the PR closes no issue or more than one.

**TR-590-2.** While the review command runs, the decision reviewer shall have access only to what
TR-648-1 lets it have in a run, with the issue TR-26 gives in place of the run's issue, and
the section of the PR's description under the heading `Decisions on open points` in place of the
implementer's text and the protected files that TR-648-1 gives.

## T-SEC-14. The plan command

**TR-406-1.** The planner shall have access only to the number and body of the issue the PR closes
or is part of, a copy of the PR's head branch with its git history, the findings the workflow
gives it (FR-406-11), the factory standards, the project's issues and PRs on GitHub with their
comments, without changing them, and the web through web search and web fetch.

*Why:* the planner decides how the blueprint fits the whole project, so it reads the owner's
decisions in the project's issues (FR-406-5), what was tried, such as a PR or a commit that tried
an approach, and what's coming, such as an open issue that builds on this one.

**TR-406-2.** The plan reviewer shall have access only to the number and body of the issue the PR
closes or is part of, a copy of the PR's head branch with the planner's changes and its git
history, the PR's changes since its head branch branched off its base branch, the planner's answers
to its findings, the factory standards, the project's issues and PRs on GitHub with their comments,
without changing them, and the web through web search and web fetch.

*Why:* the plan reviewer decides which choices go to the owner, so it reads the owner's decisions in
the project's issues (FR-406-5), and what was tried, such as a PR or a commit that tried an
approach. It reads the web to suggest other approaches, such as a library function that already
does what the blueprint would have built.

**TR-406-3.** While the plan command runs, the doc reviewer shall have access only to the number
and body of the issue the PR closes or is part of, the docs and code on the PR's head branch with
the planner's changes, the PR's changes since its head branch branched off its base branch as its
review diff, its own findings from its first review, and the factory standards.

*Why:* the planner's answers hold its reasons, which sway a review as the implementer's do (TR-21).

**TR-406-4.** The doc reviewer shall start each review in the plan command in a new session.

*Why:* the reason TR-439-4 gives for the fix validator holds for a review in the plan command.

**TD-406-1.** The plan reviewer's prompt holds its own guide to reviewing a plan, not the review
rubric. This meets FR-406-10 and FR-406-14.

*Why:* the review rubric's finding labels let a check move from one reviewer to another (TD-27).
The plan reviewer is a peer that advises the planner, not one of the reviewers, so it gains nothing
from them. Labels for a plan would also make the rubric longer for every reviewer, which makes it
easier for them to miss something.

**TD-406-2.** The planner and the plan reviewer read the project's issues through the issue tool,
and its PRs through the PR tool. This meets TR-406-1, TR-406-2 and AD-7.

*Why:* the reason TD-60 gives for the fact checker holds for them.

**TD-406-3.** The planner keeps one session for the whole plan command, and resumes it for each
answer it gives. This meets FR-406-12.

*Why:* answering a finding needs the planner's own reasons, such as why it made the choice the
finding questions.

**TD-406-5.** The issue the PR closes or is part of is the one that the first line of the PR's
description names after `Closes` or `Part of`. With no such line, the planner, the plan reviewer
and the doc reviewer get no issue's number or body. This meets TR-406-1, TR-406-2 and TR-406-3.

*Why:* the GitHub standards have a PR's description name its issue on its first line, with
`Closes` or `Part of`, and a draft blueprint's PR often does only part of its issue's work.

**TD-406-4.** The plan reviewer resumes its session for its second review. This meets FR-406-13
and FR-406-14.

*Why:* the second review checks the planner's answers to the plan reviewer's own findings. The
doc reviewer starts each review in a new session so it doesn't hold out for the fix it had in mind
(TR-406-4), but the plan reviewer reads the planner's reasons, and the planner's choice stands where
both are reasonable (FR-406-14).

## T-SEC-11. Evals

**TR-38.** When an eval does a role run, the eval shall run the role as a run, the review command
or the plan command does, with the role's own model, effort, prompt, tools other than those TR-53
rules out, permission rules, turn cap and result schema, in the SFE.

*Why:* a change to any part of a role can change how it does its task, so the eval checks the role
as a whole.

**TR-47.** When an eval does a role run, the eval shall start the role with the inputs its eval case
sets, from among the inputs a run, the review command or the plan command gives that role, in the
form it gives them.

*Why:* what a role decides depends on what it's given when it starts, such as findings to check or
the names of acceptance test files. An eval can check a decision only when its eval case can set
up what leads to it.

**TR-53.** When an eval does a role run or a skill run, the eval shall give the agent no tool whose
answer comes from an outside service, such as web search, web fetch, or the issue tool reading
GitHub.

*Why:* the eval can't control what an outside service hands back, such as a web page that changes
or an issue that closes. An eval case whose result depends on one can't be relied on.

**TD-61.** In a role run, each tool the workflow defines answers from the eval case's files, in
place of the outside service it reads in a run. This meets TR-53.

*Why:* the role then keeps the tool, so the eval checks the role with the tools a run gives it
(TR-38). A tool the workflow defines is the workflow's own code, so the eval can swap where its
answers come from.

**TD-62.** Role runs and skill runs leave out web search and web fetch. This meets TR-53.

*Why:* they're built into Claude Code, so the eval can't swap where their answers come from.

**TR-39.** When the owner accepts an eval run, the eval shall keep that eval run's record of each
eval case it ran, with each grader's verdicts.

*Why:* an eval case's kept records are what a later change to the factory is compared with, and
they can answer other questions about the agents later.

**TR-40.** The eval shall record with each kept eval run the factory code it ran against.

*Why:* comparing an eval case's records with its earlier ones needs to show which changes to the
factory came between them.

**TR-41.** When a judge decides whether a grader holds, the eval shall record the judge's reason
with its verdict.

*Why:* a judge can fail a correct result. Its reason is what lets a reader tell a real failure from
a wrong verdict.

**TR-42.** When an eval runs an eval case, the eval shall decide whether each of the eval case's
graders holds.

**TR-43.** Where a skill run isn't an ablation run, the eval shall start the skill run's session with
the standards plugin, as AD-14 gives it to a person's session.

*Why:* a skill run checks the factory standards as a person's session gets them.

**TR-46.** Where a skill run isn't an ablation run, the eval shall start the skill run's session
with the CLAUDE.md in the eval case's repo, as a person's session in that repo loads it.

*Why:* the CLAUDE.md is what tells a person's session to load the factory standards, so a skill run
checks that the session does.

**TR-45.** Where an eval run includes ablation runs, the eval shall record, for each eval case with
skill runs, how many of its skill runs that aren't ablation runs passed, and how many of its
ablation runs passed.

*Why:* an eval case that passes as often without the standards plugin isn't testing the factory
standards.

**TR-48.** When the owner starts an eval run, the eval shall run the eval cases this table gives for
the kind of eval run the owner names.

| Kind of eval run | Eval cases |
|---|---|
| Core | The core eval cases. |
| Extended | The core eval cases, and the extended eval cases that didn't pass as often in their ablation runs. |
| Full | Every eval case. |

*Why:* eval runs are billed. The core eval cases are worth their cost after every change. The
others are worth it only after a change that could undo much of what they check, and an eval case
that passes as often without the standards plugin checks the model more than the factory.

**TR-49.** When the owner starts an eval run without naming its kind, the eval shall refuse to
start it.

*Why:* an eval run is billed, so the eval never picks which eval cases the owner pays for.

**TD-49.** The eval is pytest tests with the factory's own judge code, and uses no eval framework,
`claude plugin eval` included. This meets TR-38, TR-41 and TR-42.

*Why:* a role's model calls happen in the Claude Code process that the Agent SDK starts in the SFE,
where an eval framework such as Inspect AI or DeepEval can't see them. That rules out what those
frameworks are for, such as tracing an agent's model calls and adding up their cost. What's left is
running each eval case, asking a judge about each grader and saving the records, which is little
code on top of pytest. Neither framework compares two eval runs by itself: Inspect AI leaves it to
the user's own code, and DeepEval to a paid service. `claude plugin eval` doesn't record a judge's
reason (TR-41), and next to it, two runners would each pick eval cases and keep results.

**TD-50.** An eval case is one folder, with skill runs, role runs or both, which all use the eval
case's one repo (TD-39). This meets TR-38 and TR-42.

*Why:* a fix to an eval case's repo then reaches its skill runs and its role runs, and whoever
writes eval cases learns one format.

**TD-51.** An eval case's skill runs and its role runs each have graders of their own. This meets
TR-42.

*Why:* a skill run's graders are about the session's reply, the tools it called or a file it wrote,
and a role run's are about what TD-42 shows its judge. Only a role's prompt and result schema ask
for a finding label, so only a role run's graders can check one.

**TD-54.** A skill run's session runs in the SFE. This meets TR-43 and TR-46.

*Why:* role runs happen in the SFE (TR-38), so one eval run then does skill runs and role runs, in
one place.

**TD-56.** A skill run's session runs as the implementer's user. This meets TR-43, TR-46 and
AD-7.

*Why:* the session's shell can run any command, so the implementer's user keeps it from what TD-32
keeps a role from, such as the GitHub token in the eval's process.

**TD-57.** An ablation run's repo has no CLAUDE.md that tells the session to load the factory
standards. This meets TR-45.

*Why:* that CLAUDE.md tells a session that can't load the standards to stop and say so. An ablation
run's session can't load them, so with it, the session stops without doing the task, and the run
shows only whether the eval case passes when the agent does nothing.

**TD-39.** An eval case's repo is a small repo that the eval case's own script builds, with the
problems planted in it, not a clone of another project's repo. This meets TR-38.

*Why:* a clone ties the factory's evals to a project the factory doesn't own, and needs that project
at a set commit with its dependencies installed.

**TD-40.** Each judge uses Sonnet. This meets TR-42.

*Why:* Anthropic's guide for `claude plugin eval` recommends a judge of Sonnet's class.

**TD-41.** The eval calls each judge through the Agent SDK, with no tools. This meets TR-42.

*Why:* the Agent SDK runs Claude Code, so the judges use the owner's subscription, as the roles do
(AD-1). A judge needs no tools, since TD-42 and TD-52 give it everything it decides on.

**TD-42.** A role run's judge sees a grader and the role's result, and not the transcript. In a
role run of the implementer, the judge also sees the diff of what the implementer changed in the
eval case's repo, new files included. This meets TR-42.

*Why:* a role run's graders are written about what the role reports. The behaviors an eval checks
on the implementer are in the work it leaves, so its judge sees that work too. The judge sees a
diff, not a file the grader names as in TD-52, since which files the implementer will change can't
be known when the grader is written.

**TD-423-1.** In a role run of the planner, the judge also sees the diff of what the planner changed
in its copy, new files included, and the eval run's summary holds that diff. This meets TR-39 and
TR-42.

*Why:* the planner's result holds its decisions, not its edits, which stay in its copy. The
behaviors an eval checks on the planner, such as FR-406-3 and FR-406-4, are in those edits. The
summary keeps the diff for the reason TD-46 keeps what a judge read.

**TD-52.** A skill run's judge sees a grader and the session's last message, or a file in the eval
case's repo as the session left it, whichever the grader names, and not the transcript. This meets
TR-42.

*Why:* a session given a review task reports its findings in its reply, and a session given a
writing task leaves its work in the files it wrote.

**TD-53.** A grader on the tools a skill run's session called, or on a pattern in its last message
or in a file, is checked by code, with no judge. This meets TR-42.

*Why:* a code check costs no model call.

**TD-43.** Whether a grader that TD-53 doesn't check by code holds comes from most of several judge
verdicts. This meets TR-42.

*Why:* one judge can fail a correct result, and a single verdict would then fail the eval case.

**TD-44.** A kept eval run's summary goes in the factory's repo. This meets TR-39.

*Why:* a summary is a few KB for each eval case.

**TD-483-1.** A kept eval run's transcripts go in a folder of the machine's data, outside every
checkout of the factory's repo, under the same name as its summary. This meets TR-39.

*Why:* git keeps every file in its history, so a repo holding transcripts would grow for as long as
the factory is used, and deleting old ones wouldn't shrink it. A folder inside a checkout, even one
git ignores, is deleted with no warning when its worktree is removed or `git clean -x` runs, and the
transcripts of an eval case's baseline would go with it.

*Accepted gap:* transcripts kept on one machine are lost if its disk fails.

**TD-45.** An eval run records the commit of the factory's checkout it ran from, and whether the
checkout had changes not committed. This meets TR-40.

*Why:* the commit shows which changes to the factory came after an eval case's earlier records. An
eval run from a checkout may use changes not committed, so its commit alone may not name the code
it ran.

**TD-46.** An eval run's summary holds the role's result for each role run, with the diff a judge
read for each role run of the implementer, and the session's last message and each file a judge
read for each skill run. For each of them, it holds each grader as it was worded, whether it held,
and each judge's verdict and reason. This meets TR-39 and TR-41.

*Why:* with what the judges read kept, a new or reworded grader can be tried on earlier records by
running only the judges. The grader's wording keeps the summary readable after a grader changes.

**TR-443-2.** The comment check's test set script shall run the comment check's calls on each
comment in its test set, with the comment's context cut from its file at the commit the test set
gives, and print how many it flagged of the comments that break a rule in a way a reviewer marks
important, how many it flagged of the comments that break no rule, how many comments the calls
disagreed on, and what the calls cost.

**TR-443-3.** When a comment's commit isn't in the repo, or the comment's text isn't at its lines
in its file at that commit, the comment check's test set script shall stop before it makes any
call, and name the comment.

## T-SEC-13. The standards plugin's scripts

**TR-62.** The test check script shall flag each test whose body has no rule comment, in each file
that git doesn't ignore and that the project's `[check_tests] ignore` setting doesn't match. A test
is a function named `test_...` at the top of a Python file named `test_*.py` or `*_test.py`, or a
method named `test_...` of a test class there, or an `it(...)` or `test(...)` call in a TypeScript
file named `*.test.ts`, `*.test.tsx`, `*.spec.ts` or `*.spec.tsx`. A test class is a class at the
top of the file, or in another test class, whose name starts with `Test` or that has a base other
than `object`. A rule comment is a comment, starting with `#` in Python or `//` in TypeScript, that
names an ID shaped like a spec item's or a spec section's, such as `FR-1` or `F-SEC-2`, whether or
not the project's specs define it, or whose text after the marker starts with `Bug:`.

*Accepted gap:* the script doesn't check where a rule comment sits in the test, or whether the rule
it names is the one the asserts check. Only a reader of the test can judge those, so the reviewers
check them.

**TR-63.** When the test check script can't read a test file, the test check script shall fail.

## T-SEC-16. Agents outside a run

**TR-576-1.** When the acceptance test writer pushes a commit to an issue's acceptance branch, the
commit's message shall end with the line `Written-by: acceptance-test-writer`.

*Why:* the commits that added an issue's test files are a record, on the acceptance branch itself,
of whose each file is. An agent with no list of the files from the acceptance test writer, such as
a run supervisor that resumes a run after a machine stop (FR-653-2), can then still tell the
acceptance test writer's tests from someone else's, such as the owner's.

**TR-651-1.** When the acceptance test writer ends, the acceptance test writer shall hand back each
acceptance test file on the issue's acceptance branch, marked as the acceptance test writer's or
someone else's.

**TR-654-1.** While the factory waits for the usage limit to reset before a run's command ends
(TR-525-1), the run supervisor shall make no model call.

*Why:* its calls draw on the same subscription as the run, so the subscription would refuse them
until the limit resets.

**TR-607-6.** The waiting script shall count as the PR's checks the check runs on its head commit,
as passed each one whose conclusion is SUCCESS, NEUTRAL or SKIPPED, and as failed each one with any
other conclusion.

**TR-607-1.** When the waiting script ends with exit status 0, the last line it prints shall say how
it ended, as one of the lines this table gives.

| Line | How it ended |
|---|---|
| `merged` | The PR merged. |
| `checks passed` | The PR has at least one check, and each passed (TR-607-6), on a branch that doesn't require the merge queue. |
| `closed` | The PR closed without merging. |
| `conflict` | The PR conflicts with the branch it merges into. |
| `check failed: <the check's name>` | A check failed, and none of TR-607-2's tries are left. When several failed, their names are joined with `, `. When GitHub names no failed check, the name is `GitHub named no failed check`. |
| `removed: <GitHub's reason>` | The merge queue removed the PR, in a removal TR-607-3 doesn't count as one for a failed check. |
| `removed: GitHub gave no reason` | The same, when GitHub gave no reason for the removal. |
| `ran out of time` | The script reached its time limit (TR-688-1). |

*Why:* `checks passed` needs at least one check, since a PR whose checks haven't started yet has
none, and hasn't passed them.

**TR-607-2.** When the merge queue removes the PR in a removal TR-607-3 counts as one for a failed
check, or a check on the PR fails before the PR joins the merge queue or on a branch that doesn't
require the merge queue, the waiting script shall give every check that has failed another try, all
of them in one try, with at most as many tries in each start, whichever checks they're for, as its
retry limit: it adds the PR to the merge queue again, or runs the failed checks again.

*Why:* a check can fail by chance. The script's tries make no model call, so the run supervisor
wakes only for a failure that they don't clear.

**TR-607-3.** The waiting script shall count a removal of the PR from the merge queue as one for a
failed check only when the PR doesn't conflict, its head commit is the one it was queued with, and
GitHub's reason for the removal is a failed or timed-out check. The head commit is the one the PR
was queued with when it's a parent of the merge queue's merge commit that GitHub names for the
removal. When GitHub gives no such commit, the head commit is the one the PR was queued with when
the PR's timeline shows no push since the PR last joined the merge queue, or none at all when it
shows no join, and the head commit hasn't changed since the script's last look before the removal,
if it had one.

*Accepted gap:* when GitHub gives no merge commit for the removal, a push of a commit made before
the PR joined the merge queue, with no look of the script's between the join and the push, counts
as the head the PR was queued with. GitHub places a pushed commit in the PR's timeline by the
commit's own date, so the push shows before the join, and nothing else GitHub gives names the head
the PR was queued with.

**TR-687-1.** Where the PR's base branch requires the merge queue, while GitHub doesn't give the
PR's merge state as `BLOCKED`, when auto-merge is on for the PR, each of its checks passed
(TR-607-6), and the PR isn't in the merge queue once the script's merge queue wait has passed since
its last check finished, the waiting script shall add the PR to the merge queue.

*Why:* GitHub can leave a PR out of the merge queue though auto-merge is on and its checks passed.
The PR FR-590-1 has GitHub add would then sit unmerged until the script runs out of time (TR-688-1).
A `BLOCKED` PR still lacks something the branch requires, such as a review or a commit status, which
TR-607-6 doesn't count as a check. GitHub would refuse to add it, and the refusals would end the
script with an error (TR-607-4), though auto-merge can still add the PR later. No check failed here,
so this add isn't one of TR-607-2's tries.

**TR-607-4.** When a request to GitHub fails after the waiting script's first look at the PR, the
waiting script shall send it again at its next look, until as many looks in a row as its failed look
limit have each had a request that failed, and then exit with that request's error.

*Why:* GitHub can refuse a request every time, such as when the gh login has expired. Without this
end, the script would go on until TR-688-1 ends it, and its last line wouldn't say that a request
fails.

**TR-607-5.** The waiting script shall exit with a status other than 0 only when its arguments don't
name a repo and a PR number, its first look at the PR fails, or TR-607-4 has it exit with a
request's error.

**TR-688-1.** When the waiting script has run for its time limit without ending any other way, the
waiting script shall end with exit status 0 and `ran out of time` as its last line.

*Why:* a PR can get stuck in a way the script doesn't know about, and the run supervisor looks at
the PR only once the script ends (TR-657-1). So the time counts from the script's start, whatever
happens to the PR meanwhile.

*Accepted gap:* the script can run past its time limit by the pause and the look under way. It
checks the time only after a look, so a PR that has merged by that look still ends with `merged`.
TR-688-2 keeps a look from going on without end.

**TR-688-2.** When a request the waiting script sends to GitHub hasn't ended after the script's
request time limit, the waiting script shall stop the request and count it as failed.

*Why:* a request can hang, and the script checks its time limit (TR-688-1) only after a look. So
one hung request would otherwise keep the script from ever ending.

**TR-657-1.** The run supervisor shall learn that its run's PR has merged, or has stopped short of
merging, without making model calls of its own to look at the PR.

*Why:* each look at the PR would be a model call, which draws on the subscription's quota.

**TR-630-1.** The issue orchestrator shall make no model call to check whether its machine has a
free slot (FR-630-2).

**TR-630-2.** The factory shall never give a machine's last free slot (FR-630-2) to two issue
orchestrators on it at once.

**TR-630-3.** The factory shall count a slot given to a run supervisor (FR-630-2) only until
its slot hold time has passed since it gave the slot.

**TR-743-1.** When the reset margin (TR-525-1) or the slot hold time (TR-630-3) that a script is
about to use isn't a whole number of 1 or more, the script shall exit with an error that names the
setting, before it starts an SFE or reserves a slot.

**TD-641-1.** An agent outside a run may make a cheap call to Claude Haiku to confirm how a system
behaves, such as GitHub, Claude Code or the factory, but not how a model behaves. It meets FR-641-3.

*Why:* a Haiku call is cheap, and it confirms a simple fact without the owner having to approve a
call or a change. It's not for how a model behaves, since Haiku's answer shows how Haiku behaves,
not how the model an agent runs on behaves. It's only for agents outside a run, since inside a run
the fact checker finds out the facts a finding turns on.

## T-SEC-17. The app server

**TR-773-1.** When the deploy command is given a project's repo, the deploy command shall run the
newest image the repo has published, in place of the version of the deployed app that ran before.

**TR-773-2.** When the deploy command can't pull the image, or the deployed app doesn't accept
connections within the deploy command's time to start, the deploy command shall fail.

*Why:* the GitHub workflow that started the deploy command then fails too, which is where the owner
sees that the new version isn't up.

**TR-773-3.** The deploy key shall give access only to the deploy command, not to a shell, the app
server's files or its ports.

*Why:* GitHub holds the key, where the workflow of any of the organization's repos can read it.

**TR-773-4.** The deploy command shall accept only a repo of the organization that AD-17 names.

**TR-773-5.** The deploy command shall keep the GitHub token it's given only until it ends.

**TR-773-6.** The app server shall give the deployed apps access to none of the factory's runs or
tokens.

**TD-773-1.** Caddy, in a container of its own, serves the address of every deployed app. It meets
FR-773-1.

*Why:* Caddy gets each address's certificate and renews it with no setup for each app. In a
container, it adds nothing else to the server.

**TD-773-2.** The deployed apps and Caddy run on a Docker network of their own. It meets TR-773-6.

*Why:* Docker keeps containers on one network from reaching those on another, and the factory's runs
use a different one.

**TD-773-3.** GitHub Actions starts the deploy command, over SSH with the deploy key. The app server
never looks for a new version itself. It meets TR-773-1.

*Why:* a server that looked every minute would nearly always find nothing new, and only add load.
