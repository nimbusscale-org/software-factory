# Technical spec

The technical spec: what the system must achieve that a user wouldn't see (`TR`, in GEARS), the
architecture (`AD`) and design (`TD`) decisions, each with its reason, and the code standards
(`CS`), that new code could follow or break from anywhere. Decisions carried out in one place in
the code are comments there instead.

## T-SEC-1. Terms

- **Doc check script.** The factory's script that checks a project's docs for the problems in the
  doc standards that code can find.
- **Doc standards.** The rules a project's docs are written and checked by.
- **Project contract.** What a project's repo must hold for the factory to run on it.
- **Result schema.** The shape of a role's result.
- **Review copy.** The copy of the reviewed work that a reviewer works in.
- **Review diff.** The part of the reviewed work that the reviewers review (TR-3, TR-4, TR-25).
- **Role.** An agent that the workflow starts to do one task in a run, or for the review command.
- **Run branch.** The git branch that holds a run's work.
- **Session.** One agent's conversation, with the context it has built up.
- **SFE.** The container a run, or a use of the review command, happens in. It holds the factory,
  and the copies of the project's repo.
- **Workflow.** The code that carries out the implementation loop and the review command.
- **Working copy.** The checkout of the project's repo that a run works in.

## T-SEC-2. Architecture decisions

**AD-1.** The workflow is a Claude Agent SDK app.

*Why:* rounds and checked results are too much logic for shell commands around `claude -p`, the
way a shell pipeline grows into a real program.

**AD-2.** A run is a series of steps written in the workflow's code. Each step is either the
workflow's own code or a role. A role does its one task on its own and hands back its result, and
the workflow's code picks the next step from that result.

*Why:* an agent may skip a step, do one out of order or stop early, and code can't. Keeping
judgment inside a role's task leaves the models doing the work they're good at, and keeps the rest
of the run predictable.

**AD-3.** The workflow starts every role. A role may start agents for its own task, but never one
that does another role's task.

*Why:* an agent can skip a review it's told to start, and the workflow's code can't. An implementer
that briefs its own quality reviewer also tends to explain what it did and why, so the review isn't
fresh.

**AD-4.** The workflow is written in Python, with strict type checking.

*Why:* the workflow has no client to share code with, and building it in Python shows the owner
how such a workflow looks in that language. Static typing was what drew the owner to TypeScript,
and strict type checking brings it to Python.

**AD-11.** The quality reviewer's prompt is the factory's own, started from road-trip-agent's
reviewer, which labels each finding with a rubric that gives a rule for each label.

*Why:* a reviewer with a rule for each label marks findings more consistently than one that only
picks among the marks. Road-trip-agent's reviewer also checks each candidate against the code
before it labels it, running code where that settles the claim, so it confirms real findings and
rules out claims that can't happen. Owning the prompt, rather than running Claude Code's stock
code review, keeps a new version of Claude Code from changing the review. The prompt and its rubric
work for any project, so the factory keeps one review process, not one tuned to each project.

**AD-6.** The workflow is a plain process that any machine can host, such as the owner's computer
or a cloud VM.

*Why:* a local process is quicker to change and try again than a workflow in GitHub Actions.

**AD-7.** Only the workflow has access to GitHub.

*Why:* the workflow then decides what each role sees. Keeping text from a role, such as the
author's account from the quality reviewer, is a choice of what the workflow passes in, not a rule
the role has to follow.

*Accepted gap:* the roles run as the same user as the workflow, so a role's shell can read the
GitHub token from the workflow's process. This is accepted while the owner starts each run by
hand.

**AD-8.** Every role uses Opus.

*Why:* the implementation loop is made to work before it's made cheaper.

**AD-12.** Each run happens in its own SFE, which is thrown away when the run ends.

*Why:* the factory in the SFE stays the same for the whole run, so nothing in a project's repo can
change how the factory works, even when the project is the factory's own repo. A project's setup
can install whatever the project needs, and none of it outlives the run. The standards and the
code that uses them also come in one version.

**AD-13.** A role's instructions come only from the factory, and a project's docs and files are
content the role reads.

*Why:* the factory controls how work is done, so a run follows a known version of its prompts and
standards. If a project's files could put instructions into a role's prompt, a team using the
factory could tell the role how to work, not just what to build. The project's CLAUDE.md also
keeps one use, for people working in the repo.

**AD-14.** The factory's standards reach a run's roles, and a person's own session in any repo but
the factory's own, as a skill in the factory plugin.

*Why:* a run and a person's session then follow the same standards, found the same way, on any
machine. The factory's own repo is left out because the standards are changed there. A session
there has to read the version on its branch, and an installed factory plugin would be a second copy
that could be older.

**AD-15.** Every reviewer labels its findings with one set of labels, each defined once, by the kind
of problem it names.

*Why:* a kind of finding then has one definition, and one way to say why it was raised, whatever
reviewer raises it. Which reviewer checks what is then a matter of which labels each one looks for,
so a check can move from one reviewer to another, or to a new reviewer, without changing what its
label means.

## T-SEC-3. Code standards

How all code is written, with examples where they help. A standard gets a Why only when its reason
isn't clear from it.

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
one run to the next.

**CS-5.** Names in code use the specs' terms, such as `ReviewDiff` or `review_diff` for a review
diff.

*Why:* a reader finds the code that carries out a spec item by searching for the item's terms.

**CS-6.** Each role has a view file in the repo that shows the role's model, effort, prompt,
tools, permission rules, turn cap and result schema, and a test fails when the file doesn't match
the code.

*Why:* a change to what a role is given then shows in the PR's diff as text a reviewer can read.
In the code, such a change is easy to miss.

**CS-7.** No other code standard applies to the scripts in the factory plugin.

*Why:* a plugin script runs on the machine of each person who loads the plugin, with the Python
found there, which may be older than the factory's own. Each script is written to run on what
those machines have, so the rules for the factory's own code don't fit it.

**CS-8.** Every field in the input schema of a tool the factory defines for an agent is required,
though a field may allow `null`. A role's result schema is one of these, since the role hands back
its result through a tool call.

*Why:* an optional field is a sign that a tool is serving two different actions. A tool built for
one action needs everything it asks for, so the agent fills in every field rather than judging
which ones apply. A `null` is still an answer, such as having no reason to suggest.

*Examples:*

- A tool that would need an optional field becomes a tool for each action.
- A result that holds more than one kind of thing gets a list for each kind, which can be empty,
  such as the doc reviewer's findings and its findings to check.

**CS-9.** A role gets only the tools its task needs.

## T-SEC-4. A run's rounds and roles

**TR-1.** The workflow shall act on a role's result only after checking it against that role's
result schema.

**TR-2.** When a role hands back no result, or a result that doesn't fit its result schema, the
workflow shall end the run.

**TR-29.** When a role can't do a step its task needs because the factory or the SFE doesn't work
as expected, such as a tool call its permission rules refuse or a command it's told to run failing
to run, the workflow shall end the run, or the review command's review, that the role is part of.

*Why:* a problem that's only logged or written in a PR is seldom seen, so the work would go on as
if the role had done its task. Ending a run shows on the board that the issue needs the owner
(FR-13), and ending the review command says why (FR-64), so the work stops until someone finds out
what's wrong.

**TD-1.** Each role hands back its result as the Agent SDK's structured output, with the role's
result schema as its schema. This meets TR-1.

*Why:* structured output is the Agent SDK's own way to get a result in a set shape, so the workflow
builds nothing of its own to get one.

**TR-3.** While a run is in its first round, the review diff shall be the work the implementer did
before that round.

**TR-4.** While a run is in a round after its first, the review diff shall be the changes in the
implementer's answer to the previous round's findings.

*Why:* the first round reviews all the work, so what it doesn't flag needs no more review.

**TR-5.** When the implementer's answer to a round's findings changes nothing, the workflow shall
make that round the run's last.

**TR-6.** The reviewers shall each start every round in a new session.

**TR-21.** The reviewers shall each have access only to the body of the run's issue, the docs and
code as they stand when the round starts, the round's review diff, its own findings from the run's
earlier rounds, and the factory's doc standards.

*Why:* the author's reasons sway a review, such as in commit messages, the PR's description or the
implementer's account of its work. A reviewer that reads them may accept a choice because it's
explained, or look only where the author points. A fresh reviewer that couldn't see them has found
bugs the author missed. A reviewer gets only its own earlier findings, since another reviewer's
findings are about what it doesn't check.

**TR-23.** When the quality reviewer's review starts, its review copy shall hold the environment the
project setup builds.

*Why:* the quality reviewer runs the project's code to check a candidate, and the code needs its
environment to run.

**TR-24.** When the project setup fails in a review copy, the workflow shall end the run.

**TD-2.** Each review copy is a git repo with one commit, which holds the docs and code as they
stood before the round's review diff, and the review diff on top as changes not yet committed.
This meets TR-21.

*Why:* the quality reviewer can run the tests in it, and the implementer's commit messages aren't
in it.

**TR-28.** The doc reviewer shall run no command but the doc check script and `git diff`.

*Why:* they're the only commands its checks need, and a role gets nothing more (CS-9).

**TD-22.** No reviewer in a round uses another reviewer's result. This meets FR-61.

*Why:* the reviewers in a round can then run at the same time, so a round takes only as long as its
slowest reviewer.

**TD-23.** Each reviewer works in a review copy of its own. This meets TR-21.

*Why:* what one reviewer's commands leave in its review copy, such as files the quality reviewer's
tests write, then can't reach another reviewer's review copy. There, `git diff` and the doc check
script would take them for part of the review diff.

**TR-8.** When a run ends, the workflow shall remove the run's working copy.

**TR-16.** When a run starts, the workflow shall put the run's work on a new run branch, not on
one an earlier run made.

*Why:* a run then never has to delete or overwrite an earlier run's branch, which might still be
needed.

**TR-19.** When an issue is closed, the workflow shall delete each run branch of the issue's runs,
both on GitHub and on the machine the workflow runs on.

*Why:* the owner closes an issue on purpose. A status can change by mistake, such as an issue
moved out of its status and back, and a branch deleted on that could still be needed.

**TR-18.** When a git command the workflow runs fails, the workflow shall end the run.

**TR-10.** The findings from earlier rounds that a reviewer gets shall mark each declined finding as
declined, with no reason.

*Why:* without the mark, the reviewer raises a declined finding again in every round.

**TR-20.** The findings from earlier rounds that a reviewer gets shall mark each finding the
implementer didn't get as not given to the implementer.

*Why:* without the mark, the reviewer takes a finding nobody was asked to fix, such as a
pre-existing finding, for one whose fix didn't work. It raises the finding again under a new ID,
so the PR's comment lists the same problem twice.

**TD-12.** The workflow gives each finding an ID made of its round and its place among the round's
findings from every reviewer, such as `R2-3` for the third finding of round 2. This meets FR-18.

*Why:* a reviewer that numbers its own findings starts from 1 again each round, so the same ID
names different findings in the earlier findings the reviewer gets and in the PR's list of
declined findings. The workflow knows the round, so no agent has to keep count. The ID doesn't say
which reviewer a finding came from, since the implementer has no need to know. It has no letter
before the number, so it can't be taken for a label.

**TR-22.** The implementer shall have access only to the body of the run's issue, the working copy,
the factory's doc standards, the findings the workflow gives it, and the web through web search and
web fetch.

*Why:* an agent in the implementation loop is short-lived and may work on any machine, so anything
it needs has to be written where every agent can read it, not in Claude Code's memory.

**TR-12.** When the implementer finishes the work the issue asks for, or its changes in answer to a
round's findings, the implementer shall check its own change.

**TR-13.** When the implementer's own check finds a problem its change caused, the implementer shall
fix it before it hands back its result, unless the doc standards say the problem isn't the
implementer's to fix.

**TD-3.** The implementer keeps one session for the whole run, and resumes it in each round. This
meets FR-9.

*Why:* handling a finding needs the implementer's own reasons, such as why it made a choice the
finding questions. Without them, a fix can undo a decision.

## T-SEC-5. GitHub and the PR

**TD-4.** The implementer's last result holds the text that FR-17, FR-19, FR-21 and FR-20 call
for, which the workflow puts in the PR's description. So each of the implementer's results holds
that text for its whole change so far, not just for its latest round.

*Why:* only the implementer knows what it changed. A later round can undo an earlier decision or
settle a disagreement, and only the implementer knows when it has.

**TD-5.** The workflow keeps each declined finding and its reason from every one of the
implementer's results, and lists them in the PR's description. This meets FR-18.

*Why:* a finding declined in an early round isn't in the implementer's last result.

**TD-6.** The workflow writes the line of the PR's description that FR-16 calls for.

*Why:* the workflow already has the issue number.

**TD-7.** The workflow commits the implementer's changes to the run branch in the working copy.
This meets FR-15.

*Why:* a commit needs no judgment, so it's a step for the workflow's code (AD-2).

**TD-8.** The workflow makes the commits TD-7 calls for each time the implementer hands back its
result. This meets TR-3 and TR-4.

*Why:* each review diff is then the difference between two commits.

**TD-9.** The message of each commit TD-7 makes is the one the implementer's result holds. This
meets FR-15.

*Why:* the doc standards put a change's history in its commit message, and only the implementer
knows that history.

## T-SEC-6. Outside data

**TR-14.** When the workflow reads outside data other than a role's result, such as a reply from
GitHub or a project's settings, the workflow shall check it against a schema for that data before
acting on it.

**TR-15.** When a reply from GitHub doesn't fit its schema, the workflow shall end the run.

**TD-10.** The schemas that TR-1 and TR-14 call for are Pydantic models.

*Why:* one definition gives both the check and the type the code uses, so strict type checking
(AD-4) knows every field of the data.

**TD-11.** Each role's result schema, as the structured output in TD-1 takes it, is the JSON Schema
generated from the role's Pydantic model. This meets TR-1.

*Why:* the schema the Agent SDK gets and the check the workflow runs then can't drift apart.

## T-SEC-7. The SFE

**TD-13.** The SFE's image holds Node 24, with its npm, and Python 3.14 for projects to use, apart
from the factory's own Python. This meets FR-1 for Dust Law and the factory's own repo.

*Why:* Dust Law and the factory's own repo are the only projects the factory runs on, and Node 24
and Python 3.14 are the only runtimes they need that the image doesn't already hold. Putting them
in the image lets the factory be used on both sooner. The factory will later let each project build
its own SFE image, so the factory's image doesn't carry each project's runtimes.

## T-SEC-8. The board

**TD-14.** Every board setting GitHub's API can set, and the issue types of the board's owner, are
set by the factory's own code, from a board file and the statuses, issue types and labels in the
factory's config. The code is safe to run again, and has a
check mode that lists how GitHub differs without changing anything. This meets FR-11, FR-28, FR-29
and FR-13, which need the statuses on the board.

*Why:* the file is what's intended and committed, and the board is what's set up, so the check can
tell the two apart. Neither the Terraform GitHub provider nor the Pulumi one built from it has
resources for this kind of board, so a tool like Pulumi would need custom code making the same API
calls, plus its own state to keep.

**TD-15.** Each repo the init script sets up has a GitHub Actions workflow that runs
`actions/add-to-project` on each new issue. This meets FR-51.

*Why:* nimbusscale-org is on GitHub Free, which allows one built-in "Auto-add to project" workflow
per board, and each one adds the issues of one repo. So on one board across repos, only one repo's
issues would be added on their own. A paid plan allows 5, set by hand. The Action costs nothing and
is committed code, which fits the board being set up by code (TD-14).

**TD-16.** The GitHub Actions workflow TD-15 calls for writes to the board with a GitHub App's
token, which it makes on each run from the App's client ID and private key. This meets FR-51.

*Why:* the token expires within an hour, and no personal token gets copied into the repos. A token
from the App adds an issue to the board, and the issue lands in Backlog.

**TD-17.** The App whose token TD-16 calls for is `nimbusscale-sfe-board`, an App of its own that
belongs to nimbusscale-org, apart from the App the factory acts as. Its only permissions are the
organization's projects, read and write, and issues, read. This meets FR-51.

*Why:* its key is stored in GitHub, where every GitHub Actions workflow in a repo can read it. With
only these permissions, someone who gets the key can add issues to the board, but can't push code
or open PRs. The App the factory acts as needs much wider permissions, such as writing code and PRs.

**TD-18.** The App TD-17 names is installed on all of nimbusscale-org's repos. This meets FR-51.

*Why:* the init script then doesn't have to add each repo to the App's install, which takes a
user's token.

**TD-19.** The client ID and private key of the App TD-17 names are an organization variable and an
organization secret, both open to all of nimbusscale-org's repos. This meets FR-51.

*Why:* on GitHub Free, a public repo can read the organization's secrets and variables, so the init
script saves nothing in each repo.

**TD-20.** The init script sets up only the repo it runs on, and leaves the board's own settings
and its owner's issue types to the code TD-14 names. This meets FR-52 and FR-53.

*Why:* the issue types belong to the organization that owns the board, not to a repo.

**TD-21.** Each of the init script's PRs comes from a branch of its own, made from the default
branch when the init script has no PR open, so the init script never force pushes. While the init
script's PR is open, the init script adds its commits to that PR's branch. This meets FR-58.

*Why:* force pushing isn't good practice, so it's used very sparingly. With a new branch for each
of the init script's PRs, nothing is ever overwritten, so no force push is needed.

## T-SEC-9. The review command

**TR-25.** While the review command runs, the review diff shall be the PR's changes since its head
branch branched off its base branch.

*Why:* that's the diff GitHub shows for the PR, so the review covers the work the PR would merge.

**TR-26.** While the review command runs, each reviewer shall have access only to what TR-21 lets
it have in a run's first round, with the body of the issue the PR closes in place of the
body of the run's issue, or no issue's body when the PR closes no issue or more than one.

**TR-27.** When the project setup fails in the quality reviewer's review copy, the review command
shall end without a review.
