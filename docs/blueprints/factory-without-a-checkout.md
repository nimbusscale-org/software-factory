---
status: active
retired:
issues: [664, 690, 706, 707, 708, 709, 710, 711, 712, 713, 714, 715]
---

# Running the factory with no checkout of its repo

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans how a project's sessions run the factory with only its plugins and its published image.
#664, which has the owner allow a merge that changes a protected file, and #690, which has the init
script check the commit hook and list protected files, are part of the same build. Their issues hold
their designs.

## Why

Today a session that runs the factory on a project needs a checkout of the factory's repo on the
same machine. It runs the factory's scripts from there, builds the SFE's image from it, and reads
the factory's settings and the token from it. The owner wants a project to need only the factory's
plugins, its image and the init script.

## What's settled

These hold for every phase.

- **Commands in the operations plugin.** An agent or the owner runs the factory with commands in the
  plugin's `bin/` folder. Claude Code puts that folder on the PATH of the Bash tool, in a subagent
  too, so a command runs by its name from any folder, with no `cd`.
- **The plugin holds no copy of the scripts.** A command pulls the newest published image, and runs
  the scripts and the code the image holds. A session keeps the plugin it started with, so a copy in
  the plugin could be older than the image it starts, and pass it options it doesn't know.
- **The scripts stay in `tools/`,** and keep working from a checkout, since the factory's own
  development uses them, and so does a session whose plugin is from before this build.
- **What a machine needs** is Docker, `gh` with its login, git with the owner's name and email,
  Python 3 and the machine's settings file. It needs no uv.
- **Every published image is good to use.** So a run takes the newest one, and never compares it
  with `main` or waits for a build. The issue orchestrator decides when an issue has to wait for
  one.
- **The new spec items are in the specs already.** An item that replaces one the code cites waits
  for its phase, as "Spec changes the build makes" says.

## Spec changes the build makes

These wait for the phase that builds them, since the code and the docs cite the items they replace,
and those citations move in the same change as the code. Each gets its ID from its phase's issue.

- **Phase 3** puts this item, in F-SEC-6, in place of FR-101:

  > Where the owner doesn't choose the factory code that a run or the review command uses, the
  > factory shall use the newest published version of the factory when the run or the review command
  > starts.
  >
  > *Why:* otherwise a run uses whatever factory code is on the machine, which can be old without
  > anyone noticing. Every published version is good to use, so a run never waits for a newer one.

  FR-406-26 cites the new item in its place. TR-630-3's Why, which leaves room for building the
  image, says it leaves room for pulling it.
- **Phase 8** puts this item, in F-SEC-12, in place of FR-652-3:

  > When every issue on its list that blocks an issue has merged, and the newest published version
  > of the factory has each merged change to the factory that the issue orchestrator knows the
  > issue's run would fail without, the issue orchestrator shall start that issue's run supervisor
  > as soon as its machine has a free slot (FR-630-2).

## The order of the phases

Phase 2 needs phase 1, phase 3 needs phase 2, phase 5 needs phases 3 and 4, phase 7 needs phase 5,
phase 8 needs phase 7, and phase 9 needs phases 5 and 6. Phases 1, 4 and 6 need nothing else, and
neither do #664 and #690.

## Phase 1. One image for every user ID

Today the image holds the user ID of whoever built it, and `run-sfe.sh` refuses an image with
another one. A published image has to work for every owner.

- **The start script.** The image starts as root, with a start script as its entrypoint. The script
  gives the user `sfe` the user ID in the environment variable `SFE_UID`, with `usermod`. It then
  becomes that user with `setpriv`, with its groups and with `HOME` set, and runs the command in its
  place. It refuses to run without `SFE_UID`, or with root's ID.
- **Which command runs.** The start script runs the command `SFE_COMMAND` names, else the
  implementation loop's, and passes it its arguments. `run-sfe.sh` sets `SFE_COMMAND` where it gives
  Docker `--entrypoint` today. With `--entrypoint`, Docker would skip the start script and run the
  command as root.
- **An image from before this phase** has no start script, so it runs the implementation loop's
  command whatever `SFE_COMMAND` says. `run-sfe.sh` refuses such an image, and says to build it
  again. A resume still takes one, since that's the command a resume runs, with the same arguments.
- **The users' IDs in the image.** `sfe` and the roles' users get fixed IDs from 64000 up, so an
  owner's ID is unlikely to be one of theirs. When it is, `usermod` fails, and the run with it.
- `run-sfe.sh` passes `SFE_UID` as `id -u` gives it. The label `software-factory.sfe-uid`, its check
  and the build argument `SFE_UID` go.

The tokens stay out of the roles' reach, as TD-32 and TD-33 ask: the first process belongs to root,
and the workflow's to `sfe`.

## Phase 2. GitHub publishes the image

- **A workflow, `.github/workflows/publish-image.yml`,** runs on each push to `main`. It builds
  `main`'s newest commit, not the one that started it, with `tools/build-sfe.sh`. It pushes the
  image to `ghcr.io/nimbusscale-org/software-factory-sfe`, tagged with its factory version and as
  `latest`. It logs in with the workflow's own token, which gets `packages: write`.
- **The image is public,** as the repo is, so a machine pulls it with no login. It holds only what's
  in the repo and the tools a run needs.
- **`latest` only moves forward (TR-689-2).** The workflow's concurrency group lets one build go at
  a time and doesn't cancel it. Since each build takes `main`'s newest commit, running an old one
  again can't move `latest` back. A commit merged during a build can get no image of its own. The
  next one holds its change.
- **A pull stays small.** The build uses a cache kept in the registry, so a layer that didn't change
  is the same in each image, and a machine downloads only the layers that did.
- The image is for x86-64 only (AD-6).

GitHub makes a new package private, whatever its repo is, and only a person can change that, on
GitHub's site. So once the workflow has published its first image, the owner makes the package
public in its settings there. The session that runs the build then checks that `docker pull` works
with no login. Phase 3's issue starts once it does.

## Phase 3. A run pulls the published image

- **The image.** Without `--factory` or `--image`, `run-sfe.sh` pulls `latest` with `docker pull`,
  which downloads only what changed, and starts the SFE from it. It no longer fetches `origin/main`
  or builds an image. What the pull prints goes to stderr, since stdout holds only what the SFE
  prints. When the pull fails, the run doesn't start.
- **The operations plugin's `run-sfe` has already pulled an image** when it starts the script, and
  took the script from it. It gives the image's ID in the environment variable `SFE_PULLED_IMAGE`,
  and the script then starts the SFE from that image and pulls nothing. So the script and the SFE
  always come from one image, even when a newer one is published in between.
- **The image stays for a resume.** After the pull, the script also tags the image on the machine
  with its factory version, so it keeps a name once `latest` moves, and `docker image prune` leaves
  it.
- With `--factory`, it uses the local `software-factory-sfe:latest` that `tools/build-sfe.sh` made,
  as it does today, so `tools/test-in-sfe.sh`, the evals and CI work as they do now.
- **The machine's settings file** is `software-factory/.env` in `$XDG_CONFIG_HOME`, else in
  `~/.config`. It holds the lines the checkout's `.env` holds today. `run-sfe.sh` and
  `wait-and-reserve-sfe-slot.sh` both read it. `FACTORY_ENV_FILE` still names another. When there's
  no token in it, the error says which file and which line to add, and to make the token with
  `claude setup-token`.
- **What counts as an SFE.** `wait-and-reserve-sfe-slot.sh` counts the containers with the label
  `software-factory.run-folder`, which only `run-sfe.sh` sets. Today it counts every container made
  from the image, so phase 5's other commands would take up slots.

## Phase 4. Commands for the board and the labels

Two commands in the factory's Python code, next to the waiting script. They use the board, the
statuses and the labels in `src/software_factory/factory.toml`, so no agent needs to read that file.

- **`update-issue-status <owner/name> <issue number> <status>`** moves the issue to the status on
  the board, and adds it to the board first when it isn't on it, as `move_on_board` in
  `github/board.py` does for a run. `<status>` is the status's key in `factory.toml`, with hyphens
  or underscores, such as `needs-attention`. For any other, it changes nothing, and lists the
  statuses.
- **`add-issue-label <owner/name> <label>`** creates one of the factory's issue labels in the repo,
  with its color and description, as `create_label` in `github/repo_labels.py` does. When the repo
  has the label, it changes nothing. For a label that isn't the factory's, it changes nothing, and
  lists the labels.

## Phase 5. The operations plugin's commands

- **On the machine:** `run-sfe` and `wait-and-reserve-sfe-slot` run the script of that name. They
  copy `tools/` out of the image into `software-factory/<image ID>/` in `$XDG_CACHE_HOME`, else in
  `~/.cache`, and run it from there. They copy it into a temporary folder first and then rename it,
  so two commands at once never run half a copy. The folder stays, since a running script reads
  itself from it.
- **In a container:** `wait-for-merge`, `init-repo`, `update-issue-status` and `add-issue-label` run
  the command of that name in a new container of the image, through phase 1's start script. It gets
  the GitHub token from the machine's `gh auth token`, in the environment variable `GH_TOKEN`, which
  `gh` in the container uses and hands back, and git's name and email. It gets no Claude Code token.
  It works in `/factory`, since the init script reads its templates from there. It gets no
  `software-factory.run-folder` label, so it isn't an SFE (phase 3).
- Each command passes on its arguments, its output and its exit status. A signal that stops it stops
  its container.
- The part they share is one script in the plugin, outside `bin/`. It's small, since anything in it
  can be older than the image.
- Claude Code on claude.ai and in Cowork doesn't install a plugin that has a `bin/` folder. That's
  accepted, since a run needs a machine with Docker.

## Phase 6. The init script sets up the operations plugin

On top of what it adds to a project's `.claude/settings.json` today (FR-50), the init script adds:

- the operations plugin, in `enabledPlugins`
- `"autoUpdate": true` on the factory's marketplace, so a new session has the newest plugins
- `Bash(gh pr merge:*)` in the `allow` rules, so an agent merges a PR without the owner. Without it,
  Claude Code's auto mode can refuse a merge that no person approved. The hook in #664 still asks
  about a protected file.
- `Edit(/.claude/settings.json)` and `Edit(/.claude/hooks/**)` in the `ask` rules, since a change to
  either can affect sessions on the machine before any PR merges

It adds what's missing, and leaves every other entry as it is (FR-56).

## Phase 7. The run supervisor and the acceptance test writer

- Both use the plugin's commands in place of the scripts, and get no path of the factory's checkout.
  The run supervisor runs `run-sfe`, `wait-for-merge` and `add-issue-label`. Neither sets
  `FACTORY_ENV_FILE` any more.
- **The factory standards.** Both list `software-factory-standards:standards` under `skills` in
  their front matter. Claude Code then puts the skill, with the path of its folder, in the agent's
  context as it starts, so the agent reads `github.md` and `tests.md` there. The Skill tool stays
  off their tool lists, since it adds the list of every installed skill to each call. When the
  repo's CLAUDE.md gives a path for the standards, as the factory's own does, they read them there.
  The standards plugin is off in the factory's repo (AD-14), and an agent whose listed skill isn't
  there starts without it.
- The operations plugin doesn't name the standards plugin as a dependency, since Claude Code would
  then turn it on in the factory's repo too.

## Phase 8. The issue orchestrator, and the other instructions

- **The issue orchestrator** no longer asks for the factory's checkout, brings it up to date or
  passes it on. It runs `wait-and-reserve-sfe-slot`, and moves an issue with `update-issue-status`.
  It still brings the owner's checkout of the issues' repo up to date (FR-694-1). It takes the
  session's own checkout when that's the issues' repo, and otherwise asks the owner for its path.
- **When an issue needs a factory fix that just merged,** the issue orchestrator waits until the
  newest published image has the fix, before it starts the issue's run supervisor. It finds the
  newest run of the publish workflow that started after the fix merged, and waits for it with
  `gh run watch`, in the background. When GitHub skipped that run for a newer one, it waits for the
  newer one. When the build fails, it tells the owner. This is only for a
  fix in the factory's own repo that the issue's run would fail without. Any other blocking issue's
  work reaches the run in the repo it clones.
- **Retiring a blueprint** uses `wait-for-merge`.
- **The GitHub standards,** `github.md`, give `run-sfe --review` and `run-sfe --plan`, run from any
  folder.

## Phase 9. Setting up a repo from a session

A new skill in the operations plugin sets up a project's repo when the owner asks:

1. It runs `init-repo <owner/name> --check`, and shows the owner what would change.
2. Once the owner agrees, it runs `init-repo <owner/name>`, and gives the owner the PR and each
   warning.
3. Once that PR merges, it runs `init-repo` again, since the default branch can require the merge
   queue only once the checks workflow is on it (FR-590-8).

It also checks that the machine can run the factory: that Docker and `gh` work, `gh`'s login has the
`project` scope, and the machine's settings file has a token. It says how to fix what's missing. The
owner types the token into the file, so it never goes through the session.

`README.md` says how to install the operations plugin on a machine and set up a project with it, and
keeps the scripts in `tools/` for the factory's own development.

## Before and after the runs

A run can't reach GitHub's settings, the owner's machine or a project's `.claude/` folder. The
session that runs the build does these:

- **Before phase 3 starts:** give the owner the link to the package's settings, to make it public,
  and check the pull, as phase 2 says. Copy the checkout's `.env` to the machine's settings file,
  readable only by the owner.
- **After #664 merges:** remove the `ask` rules for protected files from `.claude/settings.json` in
  the factory's repo and in Dust Law, other than the two phase 6 gives. Update what Dust Law's
  CLAUDE.md says about them.
- **After phase 6 and #690 merge:** run the init script on Dust Law.
- **At the end,** in a new session in Dust Law, with the factory's checkout moved out of the way:
  check a new repo with the init script's check mode, take one issue through to merge, and see that
  merging a PR that changes a protected file asks the owner.
