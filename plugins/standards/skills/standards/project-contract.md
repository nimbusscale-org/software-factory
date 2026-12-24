<!-- Restates FR-26, FR-35, FR-36, FR-37, FR-38, FR-58, FR-65, FR-79, FR-80, FR-99, FR-162, FR-166,
FR-360-1, FR-360-2, FR-430-1, FR-645-1, FR-647-1, FR-647-2, FR-647-3, FR-664-1, FR-664-3,
FR-664-5, FR-690-1, FR-690-2, FR-690-3, FR-774-1, FR-774-2, FR-774-3, FR-774-4, FR-774-5, FR-774-6,
FR-774-7, TR-526-1, TR-774-1, TR-774-2, AD-13, TD-430-1, TD-647-1 and TD-774-1 for projects, which
can't read the factory's specs. -->

# Project contract

What a project's repo must hold for the software factory to run on it. When a run starts, the
factory checks the contract, and refuses the run when the project doesn't meet it. It doesn't check
for the workflow that deletes branches, the project's git hooks, or what "A deployed project" below
asks for.

## The specs

- The functional spec is at `docs/functional-spec.md`, and the technical spec at
  `docs/technical-spec.md`. Both must exist before a run. A spec made from its template in
  `templates/`, and still close to empty, is enough.
- Blueprints go in `docs/blueprints/`. A project can leave the folder out until it has a blueprint.

The paths are fixed, so a run and a person's own session find a project's docs the same way, with
nothing to look up first.

When a run starts, after `make check`, the factory runs the doc check script, `check_docs.py` in
this folder, on the docs on the project's default branch. It refuses the run when the script prints
a `RULE` line, and gives the first `RULE` lines as the reason, with how many more there are. A
`SIGNAL` line doesn't refuse the run. The factory runs the same script against the same branch on
each of the run's results, and a `RULE` line fails the result. So a broken rule already on the
default branch would fail each result that doesn't fix it. Fix a broken rule on the default branch
before starting a run.

## The Makefile

A `Makefile` at the repo's root has three targets:

- `make setup` builds the project's environment in the folder it runs in, such as by installing the
  project's packages.
- `make check` runs the project's checks, such as its tests and its linter. It runs every test
  `make test` runs. It fails when one of them fails.
- `make test` runs the project's tests, and `make test FILE=<path>` runs only the tests in that
  file. It fails when one of the tests it runs fails.

No target adds or changes a file that git doesn't ignore. Whatever `make setup` builds is ignored,
such as through `.gitignore`, and `make check` and `make test` change no file, such as by
formatting the code. A run commits every change in its copy of the repo, so such a file would be
committed with its work.

When a run starts, before it changes anything, the factory runs `make setup`, then `make check`, in
the run's copy of the repo. It refuses the run when either one fails, or adds or changes a file
that git doesn't ignore. It also refuses the run when the `Makefile` has no `test` target. It checks
that the target is there, and doesn't run it then, since `make check` runs every test `make test`
runs. It also runs `make setup` in each other copy of the repo that an agent runs the project's
code in, such as a reviewer's, before the agent starts. When a stopped run is resumed, it runs
`make setup` again in the run's copy of the repo, and in each other copy that an agent runs the
project's code in and goes on working in, since the environment built before the stop is gone. It
ends the run when one of these fails.

Each target gets 10 minutes, and one that runs longer counts as failed. Every run waits for
`make setup` and `make check` before any work starts, so a project whose setup or check takes
longer needs a faster one.

The targets get neither the GitHub token nor the Claude Code token in their environment.

## The settings file

A project sets any setting the factory offers in `software-factory.toml`, at the repo's root, such
as a role's turn budget or the doc check's ignore list. A project that sets nothing needs no
settings file, and gets the factory's default for each setting. The factory refuses a run when a
setting isn't valid.

`paths` under `[protected_files]` lists the project's protected files: the files that hold its
checks or their settings, such as its linter's rules. Each entry is a path from the repo's root,
and an entry that ends in `/` covers every file under that folder, including the files in its
subfolders. The entries are plain paths, not `.gitignore` patterns, and none starts with `/`. The
settings file isn't protected unless the project lists it. A run reads the list from the commit it
started from, so its own work can't change it. When a run's work changes a protected file, the implementer has to give a reason
for the change, and the run's PR lists each such file with its reason.

A Claude Code session with the factory's operations plugin asks the owner before it runs
`gh pr merge` on a PR that changes a protected file, or on one where it can't tell. It doesn't ask
about a run's PR whose description lists each protected file the PR changes. It reads the list from
the repo's default branch, so a PR can't change the list it's checked against.

The factory's init script adds a settings file to a repo that has none. It lists four protected
files: `Makefile`, `.github/workflows/checks.yml`, `.claude/settings.json` and
`software-factory.toml`. Add the project's other files that hold its checks or their settings, such
as its linter's config.

## Git hooks

A project needs no git hooks. A pre-commit or pre-push hook that runs the project's tests has to skip
branches named `acceptance/*`. Those branches hold issues' acceptance tests, which fail until the
issue's work is done, so the hook would refuse the commit or the push that adds them. In Lefthook, a
`skip` entry `ref: acceptance/*` on the hook, or on its command, script or job that runs the tests, does
this. The factory's init script warns about a pre-commit or pre-push hook in `lefthook.yml` that
doesn't skip them. It reads no other hook tool's config, and never changes a hook.

## The workflow that deletes branches

The GitHub Actions workflow `.github/workflows/delete-branches.yml` runs when an issue closes, and
deletes on GitHub each run branch of the issue's runs and the issue's acceptance branch. The
factory's init script adds it. A run on a repo that lacks it isn't refused, but the
branches of the repo's closed issues stay on GitHub.

## A deployed project

A deployed project's app runs on the owner's server, at an address of its own. A project is deployed
when its settings file has this line, above the file's first table, such as `[protected_files]`:

```toml
deployed = true
```

A project that doesn't set it isn't deployed. A deployed project provides:

- a `Dockerfile` at the repo's root, which builds the app's image for x86-64 from the files in the
  repo
- a container that serves the app over HTTP on the port the environment variable `PORT` gives
- a public repo. On GitHub Free, a private repo's workflows can't read the organization's secrets,
  so its deploys fail.

Once the setting is on the default branch, run the factory's init script on the repo. It adds the
GitHub Actions workflow `.github/workflows/deploy.yml` through a PR, and replaces the file when it
differs from its own. It warns when the default branch has no `Dockerfile` at the root, and when the
repo is private.

Each merge to the default branch then deploys the app. The workflow builds the image from the
branch's newest commit, and publishes it as `ghcr.io/<owner>/<repo>:latest`, in lowercase. It then
has the server run that image in place of the version it ran before. When the server can't, or
doesn't finish within the workflow's time limit, the workflow fails. To undo a broken version, revert
its commit, which deploys again.

Turning the setting off doesn't remove the workflow. Delete the file too, or each merge still
deploys the app.

## What a run doesn't read

A project's CLAUDE.md and `.claude/` folder are for people working in the repo. A run never reads
them, so nothing in them changes how a run works.
