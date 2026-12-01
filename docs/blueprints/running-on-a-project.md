---
status: retired
retired: 2026-12-01
issues: [103, 104, 105, 106, 107, 109, 117, 125]
---

# Running the factory on a project

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans how the factory runs on a project's repo: each run in a container of its own, the
factory's standards in a plugin that every session loads the same way, and a fixed contract
between the factory and the project. Each phase below is built as its own task issue.
Where this blueprint and a spec disagree, the spec wins.

## Why the change

A run happens on the owner's machine. The workflow keeps a clone of each project, and gives each
run a worktree of it as the working copy. The roles start in the working copy, and load the
project's own Claude Code settings and CLAUDE.md.

So a run on a project gets no doc standards. The working copy comes from GitHub, and the standards
are in the factory's repo.

A project's files also steer the roles. Claude Code puts a CLAUDE.md into the prompt as
instructions, with the same weight as the factory's own. If a project's CLAUDE.md said "skip the
tests", a role would take it as an order. A project's `.claude/settings.json` can do more. It can
add hooks, which run shell commands, and permission rules, which allow more tools.

The factory decides how work is done: the roles, their process and the standards they follow. A
project says what to build, through a few files the factory names and reads as content. A
project's CLAUDE.md and `.claude/` folder are for people working in the repo, and the factory
never reads them. A project can then change how the factory works only through a setting the
factory offers. A project that needs something new gets a new setting in the factory, not a line
in its CLAUDE.md.

## Terms

- **Project contract.** What a project's repo must hold for the factory to run on it.
- **Factory plugin.** The Claude Code plugin that holds the factory's standards.

SFE is in the technical spec's Terms. FR-92 gives each run its factory version. Factory plugin
and project contract are in the functional spec's Terms.

## The order

Phase 4 needs phase 1, since the SFE's image holds the factory plugin. Phase 2 comes after phase 4,
since both change the standards' text, and phase 4 moves their files. Phase 3 needs phase 2, since
phase 2 says what the contract holds. Phase 5 needs phase 1, since it changes how the SFE starts
each role.

```mermaid
flowchart LR
    P1[1. The SFE] --> P4[4. The standards as a plugin]
    P4 --> P2[2. The project contract]
    P2 --> P3[3. This repo meets the contract]
    P1 --> P5[5. A user for each role]
```

Once phase 2 is built, a run refuses any project that doesn't meet the contract. Each project the
factory runs on, Dust Law included, needs its specs at the contract's paths and its Makefile by
then.

## Phase 1. The SFE

Each run happens in its own SFE, started from the SFE's image, and thrown away when the run ends.

**The image** holds the factory at `/factory`: its code, its prompts and the factory plugin
(phase 4). The factory runs in its own virtual environment, with its own Python, both under
`/opt/sfe`. A project's tools go in the project's own environment, in the working copy. So the
factory's Python packages and the project's never mix. The exceptions are the Node and the Python
that the image holds for projects, as the Dockerfile says. Without them, Dust Law's `make setup` fails with no npm, and every run on the factory's
own repo downloads Python 3.14 first. The image also holds the tools every run needs, such as git,
make and Claude Code. Each image is tagged with its factory version.

To try a change to the factory before building an image, such as a change to the standards, the
owner mounts a checkout of the factory's repo at `/factory`, in place of the image's copy. The
Python and the virtual environment are outside `/factory`, so the mount leaves them in place. The
factory is installed in the virtual environment from `/factory` as it stands, so the mounted code
is the code that runs. A change to the factory's Python packages needs a new image.

**The SFE's inputs.** The SFE takes these when it starts:

- the project's repo, as `owner/name`
- the issue's number
- the number of rounds, when the command sets one (FR-32)
- a Claude Code OAuth token, in an environment variable
- a GitHub token, in an environment variable

What starts the SFE is outside this blueprint. The owner's command, and later a service that
watches the board, each start a run the same way, with these inputs.

**The working copy.** The SFE clones the project's repo for each run, outside `/factory`, and
makes the run branch in that clone. It keeps no clone from one run to the next. The review copies
go beside the working copy. TR-8 holds once the SFE is thrown away. FR-88 applies when an issue is
closed, when no run is going, so whatever starts runs deletes the branches, not the SFE.

Nothing in an SFE outlasts the run, branches included. Whatever has to outlast it goes to GitHub.
So when a run ends without a PR, the workflow pushes the run branch to GitHub, where the owner can
look at its work.

**What a role loads.** A role starts in the working copy, so a path that an issue or a doc gives,
such as `docs/functional-spec.md`, is the path the role opens. It loads none of the project's
Claude Code settings, and no CLAUDE.md. It loads the factory plugin from the image (phase 4).

**The prompts.** Each role's instructions come from its prompt. The prompts send the role to the
factory's standards in the factory plugin. They say that the project's docs describe what to build
and how its code is written, and that they don't change the role's task, its standards or its
process.

**The logins.** The workflow passes the Claude Code token to the roles, and keeps the GitHub token
for itself (AD-7). A role's environment holds no GitHub token, the same as now. The workflow also
never writes the token where a role can read it, such as into the working copy's git config or a
git credential file. It hands the token to each of its own git commands as that command runs.

**The PR's description** names the factory version the run used.

The spec items this phase meets: AD-12 and AD-13, TR-21 and TR-22, FR-33 and FR-34, and the
accepted gap in AD-7. Phase 5 closes that gap. SFE is in the technical spec's Terms, and factory
version in the functional spec's.

## Phase 2. The project contract

The project contract goes in a new file in the factory plugin's standards, `project-contract.md`.
A project follows it, and the workflow checks it when a run starts. The standards' README lists it
among the files that aren't about docs.

The contract holds:

- **The specs, at fixed paths.** The functional spec is at `docs/functional-spec.md`, and the
  technical spec at `docs/technical-spec.md`. Both must exist before a run, though one made from
  its template and still close to empty is enough. Blueprints go in `docs/blueprints/`, which a
  project can leave out until it has one.
- **A Makefile at the repo's root,** with two targets. `make setup` builds the project's environment
  in the folder it runs in. `make check` runs the project's checks, and fails when one of them
  fails.
- **Its settings in `software-factory.toml`,** at the repo's root, when it sets any. That's every
  setting the factory offers a project, such as the number of rounds (FR-32) and the doc check's
  ignore list (phase 4). A project with no settings file gets the factory's default for each one.

The paths are fixed, not set in the settings file, so every session finds a project's docs the
same way, whether it's a run or a person's own session, with nothing to look up first.

The contract leaves out CLAUDE.md and `.claude/`. A project can have them, for people working in
the repo, but the factory never reads them.

**When a run starts,** before any role starts, the workflow:

1. checks the settings file against its schema, and checks that both specs exist in the working
   copy
2. runs `make setup`, then `make check`, in the working copy, before the run makes any change

It refuses the run, and says why, when any of these fails. When a make target fails, the reason
holds the end of its output. A run that started on a project whose checks already fail would hand
the implementer failures it didn't cause. What the board shows for a refused run is outside this
blueprint.

**The make targets** run the project's own commands, so they get neither the GitHub token nor the
Claude Code token in their environment. Each one runs with a time limit of 10 minutes, the same for
every project, and a target that runs past it counts as failed. *Why:* every run pays for both
targets before any work starts, so a slow setup or check slows every issue. A project whose targets
need more than a few minutes needs a faster setup or check, not a longer limit.

**The review copy.** Before each round's review, the workflow runs `make setup` in the review copy,
so the quality reviewer can run the project's code there to check a candidate. The run ends, and
says why, when it fails.

**The prompts** name the project's docs by their fixed paths. The implementer's prompt says to run
`make check` to check its change. The quality reviewer's prompt says it can run the project's code,
and a single test or a few, when that settles a candidate. It doesn't run `make check` or the whole
test suite, since only what settles a candidate is needed.

**The standards** name "CLAUDE.md's doc map" in several places, such as in their README and in
`reviewing.md`. Each one names the contract's fixed paths in its place.

The spec changes this phase makes:

- A new `FR`: the loop refuses a run when the project's functional spec or technical spec doesn't
  exist.
- A new `FR`: the loop refuses a run when the project's setup or check fails before the run makes
  any change.
- A new `TR`: the quality reviewer has the project's environment in its review copy.
- Project contract in the technical spec's Terms.

## Phase 3. This repo meets the contract

The factory's own repo follows the contract, so the factory can later run on itself.

- A `Makefile` at the repo's root. `make setup` runs `uv sync`. `make check` runs
  `tools/check-code.sh`.
- The workflow's checks at the start of a run pass on this repo.

## Phase 4. The standards as a plugin

The factory's standards ship as a skill in the factory plugin, published from this repo, to the
sessions AD-14 names.

**The plugin** holds one skill. The skill's folder holds every standards file, their templates and
the doc check script, and the standards' README is the skill's instruction file. A file in the
skill names another only by its path inside the skill's folder, such as `templates/blueprint.md`,
never by a path that climbs out of it. When a skill loads, Claude Code tells the agent the skill's
folder, so each path holds wherever the plugin is installed.

**This repo's layout.** The plugin's files live in `plugin/` at the repo's root, in the layout
Claude Code expects of a plugin. The standards move there from `docs/standards/`, and the doc check
script from `tools/`. `docs/` then holds only this repo's own docs, and `tools/` only its own
tools. A marketplace file at the repo's root lists the plugin, so a session on any machine can
install it from this repo on GitHub. This repo's CLAUDE.md points to the standards in `plugin/`.

**In a run,** the workflow loads the factory plugin from `/factory/plugin`, through the Agent SDK's
option for a plugin in a local folder, and gives each role the plugin's skill and no other. The
roles still load no settings file, so nothing in a project's `.claude/` reaches them. The plugin in
the image comes from the same commit as the workflow's code, so a run's standards match its
prompts. A checkout mounted at `/factory` brings its own `plugin/`, so a change to the standards
can be tried before an image is built.

Each role's prompt tells it to load the skill, and names the standards files it reads by their
paths in the skill's folder, such as `review-rubric.md` in the quality reviewer's prompt. No prompt
names a path under `/factory`.

**In a person's session,** the project's `.claude/settings.json` asks for the factory plugin from
this repo's marketplace. Dust Law switches from its links to the plugin. This repo's own
`.claude/settings.json` asks for no plugin, so a session here reads the standards in `plugin/` that
its CLAUDE.md points to, on the session's own branch.

**The doc check script** is a Python script, so it can read its ignore list from the project's
`software-factory.toml`:

```toml
[check_docs]
ignore = [
    # The eval cases build test projects, and their files cite IDs that aren't this repo's.
    "evals/",
]
```

The patterns are written like a `.gitignore`, and git matches them, so what the check leaves out
works the same as with `.check-docs-ignore`, which the list takes the place of. The script needs
git and Python 3.11 or newer, the first Python that reads TOML without an extra package. It leaves
out no standards folder of its own accord, since no project holds the standards. This repo's
ignore list names `plugin/`, since the standards' example IDs aren't this repo's.

The spec changes this phase makes:

- AD-14, which says how the factory's standards reach each session.
- Factory plugin in the functional spec's Terms.

## Phase 5. A user for each role

With TD-32, the operating system keeps each role in the SFE to its own files, which a role's
tool permissions can't do for its shell.

- **The GitHub token.** A role's user can't read the workflow's process, so its shell can't read
  the token from the workflow's environment.
- **The copies.** The implementer's user can write the working copy, and can't write any review
  copy. Each reviewer's user can write only its own review copy, and can't read the working copy,
  since its git history holds the implementer's commit messages (TR-21).
- **The factory.** No role's user can write anything under `/factory`.
- **The sessions.** Each role's user has a home folder of its own, which holds that role's Claude
  Code config and sessions. The implementer always runs as the same user, so it can resume its
  session each round (TD-3).

This holds for the review command too. Its reviewers run as the same users as in a run.

### Switching users

The workflow runs as the SFE's user, `sfe`, whose user ID is the owner's (run-sfe.sh checks it).
It never runs as root. One `sudo` rule lets it run commands as each role's user, and as no other
user. *Why:* the workflow then can't change anything in the SFE beyond what its own user and the
role users can, and the files it writes in the run folder stay the owner's on the host machine.

The workflow names the Claude Code command the Agent SDK runs, through the SDK's `cli_path`. That
command is a small script that uses the `sudo` rule to switch to the role's user, and starts
Claude Code with a clean environment that holds only what the role needs. The SDK's own `user`
option isn't used. It needs the workflow to run as root, it leaves the role in root's group, and
it hands the role the workflow's whole environment.

### Users and groups

Each role has a user and a group of its own: the implementer, the quality reviewer and the doc
reviewer. The workflow's user is in each role's group. The workflow reads and writes a role's
files through that group, and needs `sudo` only to run a command as the role's user.

- **The working copy** belongs to the implementer's user and group, and gives other users no
  access. The workflow reads it through the group. Git refuses to work in a repo another user
  owns, so the implementer's user makes the working copy, from a clone the workflow makes with the
  GitHub token in a folder of its own.
- **A review copy** belongs to the workflow's user, with the reviewer's group, and the group can
  write it. The reviewer's user works in it through the group.
- **Reading the implementer's commits.** To build a review copy, or to push, the workflow reads
  the working copy's commits through a repo of its own, with git's alternates file. It never runs
  git in the working copy as its own user, since the implementer can write that repo's git config,
  and git runs the commands that config names.

*Accepted gap:* a role can take the group's access away from a file it owns, such as with
`chmod 600`, and some tools make files that way. The workflow then can't read the file, and the
job fails with an error. Nothing leaks, so the factory accepts it.

### The project's code

TD-33 keeps the project's code from running as the workflow's user. In a run, the implementer's
user runs the project setup and the project checks in the working copy, the acceptance tests, and
each commit in the working copy, since git runs the hooks and filters the repo names. The quality
reviewer's user runs the project setup in its review copy.

### Transcripts

Each role's Claude Code writes its transcripts in its own home folder, readable only by the role's
user. So the workflow gets them through the Agent SDK's `session_store` option, with the `"eager"`
flush. The SDK hands the workflow each new transcript line within a fraction of a second of Claude
Code writing it, for the role's session and each of its subagents. The workflow writes the lines
into the run folder itself, so they're the owner's on the host machine (FR-40, FR-91).

The store gets only transcript lines. Claude Code writes a long tool output to a file of its own,
in the session's `tool-results` folder, and the transcript line keeps only a preview of it: the
first 2 KB, plus the first 30,000 characters of the output for the role's own commands. The end of
a long test run, where its failures are, is in the file alone. So when each role session ends, the
workflow copies the session's `tool-results` folder into the run folder, as the role's user,
through the `sudo` rule. The store also leaves out Claude Code's log lines of its own API
requests, which aren't part of the conversation.

The SDK mirrors a session's lines until its stream ends, which can be after the first result, such
as when a subagent runs in the background. The workflow already reads each role's stream to its
end.

### Testing it

A run's SFE is built from main, so it has no role users, and a run can't build an image or start
an SFE. So the tests split in two:

- **Tests a run can pass,** of the workflow's code with no role users: the Claude Code command is
  the script that switches users, the session store writes each line it gets into the run folder,
  the copy of `tool-results` runs as the role's user, and each copy gets the right group and
  access.
- **Container tests,** which need an SFE built from the change. They check the points at the top
  of this phase in a real SFE. Each one skips unless `FACTORY_CONTAINER_TESTS` is `1`, so a run's
  `make check` and `make test` pass them. A marker that `make test` leaves out wouldn't do: pytest
  then finds no tests in an acceptance test file and fails, so the file would fail for the whole
  run. CI's `claude-tests` job, which builds the SFE's image from the PR, runs them with the
  variable set, so each PR that could change how roles start is checked against its own image.

### Spec changes

This phase adds TD-32 and TD-33, and deletes AD-7's accepted gap.

## Outside this blueprint

- Issue shapes, board statuses and labels, and what the board shows for a refused run.
- What starts runs, such as a service that watches the board for Ready issues. That service also
  deletes a closed issue's run branches on GitHub (FR-88).
