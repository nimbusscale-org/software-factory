# software-factory

## Setup

Install [uv](https://docs.astral.sh/uv/), then run these once in each clone:

```sh
make setup
uv run lefthook install
```

The second command adds the pre-commit hook, which runs `make check` on any commit that changes the
code or the check's config.

## Commands

- `make setup` installs the factory's packages with `uv sync`, and `make check` runs
  `tools/check-code.sh`. They're the project contract's two targets, so a run on this repo calls
  them too.
- `uv run write-role-views` rewrites each role's view file, such as
  `src/software_factory/roles/implementer.view.md`, after a change to what the role is given.
- `uv run set-up-board` makes the factory's board match `board/board.toml` and the statuses and
  labels in `src/software_factory/factory.toml`, the factory's own config. It creates the board if
  it's missing, and sets the labels on each repo linked to the board. `--check` lists how GitHub
  differs and changes nothing. Run it from the repo root. It uses the GitHub CLI's login, which
  needs the `project` scope. The settings it can't set are in `board/manual-settings.md`.
- `uv run init-repo <owner/name>` sets up a project's repo for the factory. It links the repo to the
  board and sets its labels. It opens a PR, from a new branch named `factory/init-` and the time it
  started, that adds the entries "The factory's plugins" below shows to `.claude/settings.json`: the
  standards plugin, the operations plugin, their automatic updates, a rule that lets an agent merge
  PRs, and rules that have Claude Code ask before an edit to that file or to one in
  `.claude/hooks/`. The PR also adds the workflow
  `.github/workflows/add-to-board.yml` that adds each new issue to the board, the checks workflow
  `.github/workflows/checks.yml` (FR-590-7), the workflow `.github/workflows/delete-branches.yml`
  that deletes a closed issue's branches (FR-430-1), a deployed project's deploy workflow
  `.github/workflows/deploy.yml` (FR-774-2), the settings file `software-factory.toml` with a
  first list of protected files (FR-690-2), and the specs and `Makefile` the project contract
  needs, when the repo lacks them. It leaves a part that's already set up as it is (FR-56), and
  tells the owner what a checks workflow that's already there lacks (FR-590-9). It warns about each
  pre-commit and pre-push hook in `lefthook.yml` that doesn't skip acceptance branches (FR-690-1),
  and never changes a hook. It has a public
  repo's default branch require the merge queue only once the checks workflow is on the default
  branch (FR-590-8), so on a new repo, run it again once its PR merges. It turns on the repo's
  "Allow auto-merge" setting once the default branch requires the merge queue (FR-623-1). While
  its PR is open, a second run adds to that PR's branch. It never force pushes. It refuses a repo
  with no commits, since its PR needs a branch to go into. It
  warns when the repo is private (FR-60, FR-590-10, FR-774-5), and when a deployed project has no `Dockerfile` at its repo's root (FR-774-4).
  `--check` lists what it would set up and changes nothing. Run it from this repo's root. It uses
  the GitHub CLI's login, which needs the `project` scope. The add-to-board workflow reads the
  board App's client ID from
  the organization variable `SFE_BOARD_APP_CLIENT_ID`, and its private key from the organization
  secret `SFE_BOARD_APP_PRIVATE_KEY`. The deploy workflow reads the server's address and host key
  from the organization variables `SFE_DEPLOY_HOST` and `SFE_DEPLOY_KNOWN_HOSTS`, and the private key
  it connects with from the organization secret `SFE_DEPLOY_KEY`. Don't run
  the init script on this repo, since it would turn on the
  standards plugin here, and sessions in this repo read the standards from the repo's own files. The
  standards plugin would give them a second copy, from `main`. This repo's add-to-board workflow
  and its workflow that deletes branches are kept up by hand.
- `uv run update-issue-status <owner/name> <issue number> <status>` moves an issue to a status on the
  board, and adds it to the board first when it isn't on it (FR-689-4). `<status>` is a status's key
  in `src/software_factory/factory.toml`, with hyphens or underscores, such as `needs-attention`. For
  any other, it changes nothing, lists the statuses and fails (FR-689-5). It uses the GitHub CLI's
  login, which needs the `project` scope.
- `uv run add-issue-label <owner/name> <label>` adds one of the factory's issue labels to a repo, with
  the color and description `src/software_factory/factory.toml` gives it. When the repo has the label,
  in upper or lower case, it changes nothing (FR-689-6). For a label that isn't the factory's, it
  changes nothing, lists the factory's labels and fails (FR-689-7). It uses the GitHub CLI's login.

## Running the factory with no checkout

On a machine with the operations plugin, a Claude Code session runs the factory with the plugin's
commands, by name and from any folder (FR-689-1). Each one pulls the newest published image and runs
a script or a command from it (AD-689-2). When the pull fails, nothing starts. Each
takes the same arguments as what it runs, and ends with the same output and exit status. A signal
that stops one stops its container.

These run a script on the machine, copied from the image into `software-factory/<image ID>/` in
`$XDG_CACHE_HOME`, or in `~/.cache` when `XDG_CACHE_HOME` isn't set. The copy stays there for the
next call:

- `run-sfe` runs `run-sfe.sh`, which "Running the factory" below describes. It starts a run, or the
  review command with `--review`, or the plan command with `--plan`.
- `wait-and-reserve-sfe-slot` runs `wait-and-reserve-sfe-slot.sh`, which the same section describes.

These run in a new container, which takes up no SFE slot:

- `wait-for-merge <owner/name> <PR number>` waits until a PR merges, stops short of merging or the
  command's time runs out (TR-688-1), and prints which (TR-607-1). On a branch that doesn't require
  the merge queue, it ends once the PR's checks pass.
- `init-repo`, `update-issue-status` and `add-issue-label` do what "Commands" above says.
- `check-page <address>` makes the page check: it opens the address in Chromium, and says whether the
  page works (FR-791-8). It exits with 0 when the page works, with 1 when it's broken, with each
  reason (FR-791-9), and with 2 when it couldn't check (FR-791-10), such as when the pull fails. The
  container gets no token, and the machine needs no browser (TR-791-1).
- `run-in-image <command> [arguments]` runs any command on the folder it's called from, such as
  `run-in-image make test FILE=<path>` for a project's end-to-end test. The image has Playwright with
  Chromium and WebKit, so the machine needs no browser (TR-790-2). The command runs as your user, and
  gets no token. The container has that folder at the same path as on the machine. From the root of
  a git worktree, it also has the git folder of the worktree's main checkout, so git works there.

The machine needs:

- an x86-64 processor (AD-6), bash 4 or newer and the GNU command line tools, as on a Linux machine.
  The bash and the tools that come with macOS don't work.
- Docker
- the GitHub CLI, `gh`, logged in. A run, `init-repo` and `update-issue-status` need the login to
  have the `project` scope, since each one uses the board.
- git, with your name and email in `user.name` and `user.email`
- Python 3
- the machine's settings file, with the Claude Code token, which "Running the factory" below
  describes. Only `run-sfe` needs the token.

It needs no uv.

## Setting up a machine and a project

1. Install the operations plugin with this command in Claude Code. Choose the user scope if it asks,
   so each session on the machine has the plugin, whatever folder it's in.

   ```text
   /plugin install software-factory-operations --marketplace nimbusscale-org/software-factory
   ```

2. In a new session, ask it to set up the project's repo, such as "set up `<owner/name>` for the
   software factory". The plugin's `set-up-repo` skill then does the rest.

The skill first checks the machine for each thing "Running the factory with no checkout" above
lists, and says how to add what's missing (FR-689-14). You type the Claude Code token into the
machine's settings file yourself, so it never goes through the session. The skill shows you what
`init-repo` would change, and runs it once you agree (FR-689-12). The session merges the PR that
`init-repo` opens once its checks pass, and you're asked first only when the PR changes a protected
file (FR-664-1) or the session can't tell (FR-664-3). Once the PR merges, the session runs
`init-repo` again (FR-689-13).

## Running the factory

The scripts in `tools/` are for the factory's own development, from a checkout of this repo. To work
on a project, use the operations plugin's commands, which "Running the factory with no checkout"
above lists.

Each run happens in its own SFE, a Docker container that holds the factory at `/factory` and is
thrown away when the run ends.

- `bash tools/build-sfe.sh [<commit>]` builds the SFE's image from a commit, `HEAD` by default.
  A run needs no build, since it pulls the published image. Build one to try a change to the image,
  or to use `--factory` below. The script tags the image with its factory version, which is the
  commit's short ID, and as `latest`. Building `HEAD` refuses a checkout with changes not committed.
  `--publish <image>` before the commit pushes the image to a registry under that name instead. The
  top of the script says what it needs. Leave the factory's own published image to the workflow "The published image" below
  describes, since publishing an older commit by hand would move `latest` back (TR-689-2).
- `bash tools/run-sfe.sh <owner/name> <issue number>` runs the implementation loop on one issue of
  a project in a new SFE, and opens a PR for its work. `--factory <path>` before the repo mounts a
  checkout of this repo at `/factory` in place of the image's copy, to try a change before building
  an image. It uses the image `software-factory-sfe:latest` on this machine, which
  `tools/build-sfe.sh` makes, and pulls nothing.
  A change to the Python packages still needs a new image. `--image <image>` before the repo runs
  another image, such as `software-factory-sfe:<version>`.
- `bash tools/run-sfe.sh --review <owner/name> <PR number>` runs the quality reviewer and the doc
  reviewer on a PR made outside a run, in a new SFE (FR-600-2). When the PR's description lists a
  decision under `Decisions on open points`, it runs the decision reviewer too (FR-590-6). It runs
  the fact checker on the reviews' findings to check (FR-116). It prints the findings for the PR's
  author to fix or decline (FR-48), and each finding to check the fact checker couldn't settle
  (FR-117). It posts the rest of the review as a comment on the PR (FR-49). Its run folder is named
  like `20261127T143000Z-review-nimbusscale-dust-law-5`. `--reviewer <name>` after the PR's number
  runs only that reviewer, `quality-reviewer`, `doc-reviewer` or `decision-reviewer`, to check one
  reviewer on a real PR (FR-170). It still posts its comment, which names only that reviewer
  (FR-377-1).
- `bash tools/run-sfe.sh --plan <owner/name> <PR number>` has the planner finish the draft
  blueprint a PR changes, in a new SFE (FR-406-1). It ends without planning in the cases FR-406-2
  and FR-406-31 give, and says how it ended (FR-406-25). Once the planner has handed back a
  result, it posts a comment on the PR (FR-406-18). Its run folder is named like
  `20261127T143000Z-plan-nimbusscale-dust-law-5`.
- `bash tools/run-sfe.sh --resume <owner/name> <issue number>` resumes the issue's newest run on
  this machine, in a new SFE made from the image the run started with, with the run's own run
  folder and copies. It refuses, with every reason, and changes nothing, when the issue has no run
  here, an SFE still runs it, it ran with `--factory`, a copy a resumed agent worked in is gone for
  any reason but that the run removed its copies once its work was on its PR (TR-524-1), its image
  is gone or its `run.json` has no `image_id`, or its run folder has no `jobs.jsonl`, and when it
  can't ask GitHub or Docker. Without `--fix-request`, it also refuses when the run opened its PR
  and has no continuation that stopped partway (FR-381-13). It takes `--env`, but not `--factory`,
  `--image`, `--review`, `--plan`, `--entrypoint` or `--checkout`. `run-sfe.sh` labels each SFE's container with
  `software-factory.run-folder=<run folder's name>`, which is how it finds an SFE that still runs
  the run.
- `bash tools/run-sfe.sh --resume --fix-request <file> <owner/name> <issue number>` continues a run
  that opened its PR (FR-744-1). The file is Markdown, in UTF-8. It says what's wrong with the PR,
  how it was found, and what has to be true once it's fixed. The implementer gets all of it, and the
  change goes on the same PR. Besides the cases above that hold for any resume, it refuses when the file can't
  be read or is blank, the run's PR isn't open, `jobs.jsonl` has no record that the run opened it, or
  the run's image has no label `software-factory.continues-runs` with the value `true`. An image
  whose factory code can continue a run has that label. To carry on a continuation that stopped
  partway, use `--resume` without `--fix-request`, while the PR is open. A new fix request takes in
  the text of each one whose change isn't on the PR (FR-744-22), so it needn't repeat them.
- `--checkout <path>`, before the repo of a new run, takes the path of your checkout of the issue's
  repo. Before the SFE starts, `run-sfe.sh` removes from it the worktree and the local branch the
  acceptance test writer made for the issue (FR-698-1). When it leaves either in place, it prints
  why, and the run starts all the same. It never deletes a branch on GitHub.
- `--wait-for-reset`, before the repo of a run or a resume, makes `run-sfe.sh` wait once the SFE
  ends, when the run ended on the 5-hour usage limit, until the reset margin has passed since the
  limit reset (TR-525-1). It then exits with the SFE's exit code. Set `FACTORY_RESET_MARGIN_SECONDS`
  in its environment to change the reset margin.
- `bash tools/wait-and-reserve-sfe-slot.sh <owner/name> <issue number>` waits until this machine
  has a free slot for one more SFE, and reserves it for the issue (FR-630-2). The issue
  orchestrator runs it before it starts each run supervisor. Set `FACTORY_SFES_AT_ONCE` in its
  environment to change how many SFEs may run on this machine at once (FR-630-1).
  Set `FACTORY_SLOT_HOLD_MINUTES` there to change how long a slot it reserved counts (TR-630-3).
  `--release` before the repo deletes the issue's reservation.
- `bash tools/test-in-sfe.sh` runs the tests that call Claude in an SFE, with this checkout
  mounted at `/factory`. `tools/check-code.sh` leaves those tests out. The tests of a whole run use
  Opus, or the model `FACTORY_TEST_MODEL` names, such as `claude-haiku-5-5`.

Without `--factory` or `--image`, `run-sfe.sh` pulls the newest published image,
`ghcr.io/nimbusscale-org/software-factory-sfe:latest`, and starts the SFE from it (FR-709-1). The
pull needs no login, and downloads only what changed. When it fails, the run doesn't start. When the
environment variable `SFE_PULLED_IMAGE` holds the ID of an image that's already pulled, the script
uses that image and pulls nothing. Either way, it also tags the image as
`software-factory-sfe:<version>` on this machine, so `docker image prune` leaves it for a resume.

`run-sfe.sh` gives the SFE two tokens. It reads the Claude Code token from the line
`FACTORY_CLAUDE_CODE_OAUTH_TOKEN=<token>` in the machine's settings file. Make the token with
`claude setup-token`. The GitHub token comes from `gh auth token`, so it's the GitHub CLI's login.
The commits a run makes carry the git identity in your git config.

The machine's settings file is `software-factory/.env` in `$XDG_CONFIG_HOME`, or in `~/.config` when
`XDG_CONFIG_HOME` isn't set. It's outside any checkout, so the scripts read the same settings
whatever folder they're started from (FR-689-2). Make it readable only by you, since it holds the
token. Set `FACTORY_ENV_FILE` to read another file. `run-sfe.sh` and `wait-and-reserve-sfe-slot.sh`
read only the lines for the token and the runs folder.

Each `run-sfe.sh` call other than `--resume` makes a run folder, named for when it started and for
the repo and issue, such as `20261127T143000Z-nimbusscale-dust-law-1`. The run folder is made in
the folder that the line `FACTORY_RUNS_FOLDER=<path>` in the machine's settings file names, else in
`~/.local/share/software-factory/runs`. A resume carries on in the run's own run folder. The
script prints its path, and the run's PR or the issue's comment names it. It holds:

- `transcripts/`, where Claude Code writes each role's transcript as the role works, as
  `<session ID>.jsonl` in a folder for the copy the role ran in.
- `agents.jsonl`, with a line for each time the workflow started or resumed a role: the role, its
  session ID, how it ended, its replies, its turn budget, its cost and its result. `fix_request`
  holds the ID of the fix request the role worked on, such as `fix-request-1`, or `null` for the
  issue's work. The review command and the plan command always write `null`. `replies` is how
  many replies the role's model made that time, which is what its turn cap counts, and what the
  run's PR comment compares with its `turn_budget`. `turns` is Claude Code's own count, which
  isn't, and is often higher. `context_used` is the tokens of context the role used that time: the
  largest input of any one of the replies that `replies` counts, with its cache reads and cache
  writes. It's `null` when no reply gave its input. `context_budget` is the context budget on the
  line of the implementer's first start (FR-806-7), which the run's PR comment compares with its
  `context_used`, and `null` on every other line. A line written by an older factory has neither
  `context_used` nor `context_budget`. When a machine stop cuts off the implementer's first start,
  the resume writes its line from its transcript, with `cut_off` as how it ended and no cost. Each
  line's `models` holds each model the role used, with its input tokens, output tokens, cache reads,
  cache writes, web searches and cost. For a resumed
  role, the cost and `models` are the session's totals so far, so they include the lines before it
  for the same session. Take the last line of each session to sum up a run.
- `reviews.jsonl`, with a line for each review, each fact check and each check the fix validator
  makes. A review's line has its `round_number`, which is 1 for the review command, the
  `reviewer`, the `result` the reviewer handed back, and `finding_ids`, which maps the ID the
  workflow gave each finding to where the finding is in the result, as a JSON Pointer such as
  `/findings/0`. A check's line has its `round_number`, its `fix_request`, the `checker`, which is
  the fact checker or the fix validator, the `result` the checker handed back, which names each
  finding by its ID, and `reviewers`, which maps the ID of each finding it was given to the reviewer
  the finding came from. It has no `reviewer` and no `finding_ids`. The `fix_request` is `null` for a
  round's check. For a check of the answer to a fix request, it holds the fix request's ID, such as
  `fix-request-1`, which the `result` names in place of a finding's. The `round_number` is then
  `null`, and `reviewers` is empty.
- `flagged-comments.jsonl`, with a line for each code comment the comment check flagged: the
  comment's `path`, its first and last lines as `start` and `end`, counted from 1, its `text` as
  its file holds it, and `breaks`, which says each rule it breaks, with the words that break it.
  A run whose comment check flags no comment has no such file.
- `model-calls.jsonl`, with a line for each job done by the workflow's code that called a model,
  such as the comment check: the job's `kind` as `job`, and `models`, which holds each model its
  calls used, in the same shape as `models` in `agents.jsonl`, summed over all the job's calls, and
  `cost_usd`, the calls' total cost. A job that fails still gets a line, for each call that sent
  its result. A call whose model use Claude Code gave in a shape the factory doesn't read counts
  only in `cost_usd`. A run whose code made no model call has no such file.
- `jobs.jsonl`, the job list: the run branch, each session a role's job started or resumed, each
  start of the job that makes the working copy again, and what each job that finished handed back.
  Each line's `line` says which kind of line it is. The first line, a `run_branch` line, names the
  run branch. A `start` line comes as a role's job starts a
  session, or resumes one for a new job, with the job's `kind`, its `count`, its `fix_request`, the
  `session_id` of the session, and the `copy` the role works in. A `finish` line comes as a job
  finishes, with its `kind`, its `count`, its `fix_request`, and what it `handed_back`, such as an
  implementer's result and the commit of its changes. The `kind` is one of `admission`, `factory_label`,
  `parent_issue_move`, `issue_move`, `acceptance_commit`, `working_copy`, `implementer`,
  `check_step`, `comment_check`, `quality_reviewer`, `doc_reviewer`, `fact_checker`, `fix_validator`,
  `decision_reviewer` and `pull_request`. The `fix_request` is the ID of the fix request the job is
  for, such as `fix-request-1`, or `null` for the issue's work. The `count` is the job's place among
  the jobs of its kind for its fix request, from 1, so a job's start and its finish have the same
  count. The `pull_request` job opens the run's PR, or brings it up to date for a fix request. It has
  no start line, and its finish comes once each of its requests to GitHub was tried. The finish's
  `handed_back` holds the `pull_request`, with its `id`, `number` and `url`, the `commit` the job
  pushed, `changes`, each change the job made on GitHub after the PR opened, or after the push of
  the answer to the fix request, with whether it got through, `taken`, the acceptance test files as
  the run then had them, and `own_files`, each file the run's own work had changed. The
  `acceptance_commit` job takes files from the acceptance branch. Its `handed_back` holds the
  branch's last commit in `acceptance_tip`, the run's `commit` that holds the files, and `taken`,
  whose `versions` gives the commit each file is put back from. The `working_copy` job makes the
  working copy again for a fix request (TD-744-2). It's no role's job, but it has a start line, whose
  `session_id` is `null` and whose `copy` is the folder it makes. Its `handed_back` holds the `commit`
  the copy starts from. A job that didn't finish has no finish line. If it's a role's job or a
  `working_copy` job, its start is there.
- `fix-requests.jsonl`, for a run that was asked for a continuation, with a line for each fix
  request, in the order they were asked for: `text`, all that the fix request's file held, and
  `asked_at`, the time in UTC. A fix request's ID is `fix-request-` and its line's place in the file,
  from 1, such as `fix-request-1`. It's done once `jobs.jsonl` has the finish of its `pull_request`
  job, or of a later fix request's.
- `progress.json`, for a run, with what the progress comment on its issue shows (FR-745-2):
  `started_at`, `resumed_at` with the time of each resume, the `time_zone` the times are shown in,
  and `jobs`, each with its `name`, `started_at`, `ended_at` and how it `ended`. It also holds the
  `comment_id`, the comment's ID on GitHub, `tried_to_post`, whether the run has sent a request to
  post it, and `run_ended`, how the run ended, or `null` while it
  goes. The times in it are in UTC.
- `planning.jsonl`, for the plan command, with a line for each result the planner, the plan
  reviewer and the doc reviewer hand back: the `role`, and the `result` it handed back. It holds a
  planner's result with the status `stopped` too, but not a plan reviewer's or a doc reviewer's
  result that aborts its job.
- `run.json`, with the factory version, the image, the arguments and the time the run started.
  Its `image_id` is the ID Docker gives the image the SFE started from, so it still names that
  image once a new image is built under the same name.
- `resumes.jsonl`, for a run that was resumed, with a line for each resume: `resumed_at`, the time
  in UTC, and `previous_end`, what `run-end.json` held before the resume, or `null` when there was
  none, such as after a machine stop. A resume removes `run-end.json`, so it holds only the
  run's last end.
- `run-end.json`, how the run ended (FR-429-2). Its `outcome` is one of these:
  - `refused`: the run was refused in its admission phase.
  - `ended_without_pr`: the run ended before it opened a PR.
  - `opened_pr`: the run opened its PR.
  - `updated_pr`: a continuation put its change on the run's PR.
  - `ended_before_pr_update`: a continuation ended before its change was on the run's PR.

  It also holds the `reason`, which is `null` when the run's work is on its PR, the URL of the run's
  PR as `pull_request`, or `null` when it has none, and `github_changes`, each `change` the run made
  on GitHub as it ended, with whether it `got_through` and the `error`. `usage_limit` and
  `usage_limit_resets_at` say which usage limit the run ended on and when it resets, in UTC, or are
  `null`. A run that's still going, that was stopped with Ctrl-C, or whose
  machine stopped, has no such file.
- `factory-changes.diff`, for a run with `--factory`, with the checkout's changes not committed,
  new files included. A PR's commits stay on GitHub under `refs/pull/<number>/head` after a squash
  merge, so a factory version's commit can still be fetched later once it's pushed.

A run of the implementation loop also gets a folder next to its run folder, with `-copies` after
the run folder's name, such as `20261127T143000Z-nimbusscale-dust-law-1-copies`. Only you can open
it. It holds one folder, `copies`, which the SFE mounts at `/home/sfe/copies`, for the run's copies
of the project's repo. When the SFE ends and `copies` is empty, `run-sfe.sh` removes the folder.
A resume of a run whose folder is gone makes it again.
The review command and the plan command get no such folder.

One image works for each owner, whoever built it (TR-689-1). As an SFE starts, its user takes on
your user ID, so the files in the run folder are yours. The image's start script,
`tools/start-sfe.sh`, does this. `run-sfe.sh` refuses an older image that has no start script.
`--resume` still takes one.

## Checks on a PR

GitHub Actions runs `make check` and the doc check on every PR. When the PR changes a file the SFE's
image or a run uses, such as in `src/`, `plugins/standards/` or `tools/`, it also builds the image
and runs `tools/test-in-sfe.sh` on Haiku, once for the tests that call Claude and once for the
container tests. The Claude Code token comes from the repo secret `FACTORY_CLAUDE_CODE_OAUTH_TOKEN`.
The workflow is `.github/workflows/checks.yml`.

In the merge queue, it runs `make check` and the doc check again, with the latest commits of `main`,
and doesn't build the image or run the tests on Haiku. `board/manual-settings.md` says how `main`
requires the merge queue.

## The published image

On each push to `main`, such as when a PR merges, GitHub Actions publishes the SFE's image as
`ghcr.io/nimbusscale-org/software-factory-sfe` (AD-689-1), for x86-64 only (AD-6). It builds the newest
commit on `main`, and tags the image with its factory version and as `latest`, which never moves back
to an older commit (TR-689-2). Builds don't overlap. When several commits merge while one goes, only
the newest of them gets an image, which holds the others' changes too. The tag `build-cache` holds
the build's cache, and isn't an image to run. The workflow is `.github/workflows/publish-image.yml`.

## The deployed apps

The projects' apps run on the owner's server, each at an address of its own such as
`https://<repo>.projects.jjk3.com`. `app-server/` holds what the server runs, and
`app-server/setting-up.md` says how to set the server up.

## A project's settings

A project can set each role's turn budget, the paths the doc check and the test check leave out,
its protected files (FR-647-1), the time zone of the times a run shows (FR-745-8), that it's
deployed (FR-774-1), and that the page check is off (FR-791-2), in `software-factory.toml`, at the
root of its repo. The `[settings]` table in
`src/software_factory/factory.toml` lists each setting and the factory's default for it. A run reads the file from the project's default branch,
and uses the default for each setting the file leaves out. For example:

```toml
time_zone = "Europe/Madrid"
deployed = true
check_deployed_page = false

[turn_budgets]
implementer = 60

[check_docs]
ignore = ["tests/fixtures/"]

[check_tests]
ignore = ["tests/fixtures/"]

[protected_files]
paths = ["ruff.toml", "lint/"]
```

With the operations plugin, only a main session or the run supervisor merges a PR. A merge by any
other subagent is refused (FR-812-1), and the subagent is told to hand it back to the session that
started it (FR-812-3). The owner is asked before any other merge of a PR that changes a protected
file, unless it's a run's PR whose description lists each one (FR-664-1).

## The factory's plugins

The factory's standards, their templates, the doc check script and the test check script are a
Claude Code plugin, `software-factory-standards`, in `plugins/standards/`, with one skill,
`software-factory-standards:standards`. `.claude-plugin/marketplace.json` lists the standards
plugin, so a session on any machine can install it from this repo on GitHub. A run loads it from
`/factory/plugins/standards` in the SFE. The marketplace also lists the operations plugin,
`software-factory-operations`, in `plugins/operations/`, which the SFE never loads. The
marketplace's `renames` map moves a project that turns on the standards plugin's old ID,
`software-factory@software-factory`, to the new one.

A project asks for the standards plugin and the operations plugin in its `.claude/settings.json`, so
each person's session in the project offers to install them. `uv run init-repo` adds each of these
entries the file lacks, and never removes or reorders an entry. It sets a plugin or an `autoUpdate`
that's `false` to `true`. The permission rules apply to anyone who works in the repo with Claude
Code.

```json
{
  "extraKnownMarketplaces": {
    "software-factory": {
      "source": { "source": "github", "repo": "nimbusscale-org/software-factory" },
      "autoUpdate": true
    }
  },
  "enabledPlugins": {
    "software-factory-standards@software-factory": true,
    "software-factory-operations@software-factory": true
  },
  "permissions": {
    "allow": ["Bash(gh pr merge:*)"],
    "ask": ["Edit(/.claude/settings.json)", "Edit(/.claude/hooks/**)"]
  }
}
```

To install the standards plugin by hand, run `/plugin install software-factory-standards
--marketplace nimbusscale-org/software-factory` in Claude Code.
