---
name: set-up-repo
description: Set up a project's GitHub repo for the software factory, and check that this machine can run the factory. Use when the owner asks to set up a repo, add a project to the factory, or run the init script on a repo.
#
# Which parts of the skill meet which items:
# - "The machine has what the factory needs" meets FR-689-14.
# - "The owner has agreed to the changes" meets FR-689-12.
# - "The PR has merged" and "The init script has run again" meet FR-689-13.
#
# What "The machine has what the factory needs" checks restates the list under "Running the factory
# with no checkout" in README.md, and its command finds the settings file as tools/run-sfe.sh does.
# Each other place that restates items:
# - The opening, on what the init script does: FR-58. On the standards plugin: FR-50.
# - "The owner has agreed to the changes", on `--check`: FR-57. On what the second run does, and when
#   it doesn't: FR-590-8, FR-590-9, FR-590-10 and FR-623-1.
# - "The init script has run", on running it again: FR-56. On the `Makefile`'s targets: FR-102.
# - "The PR has merged", on the lines wait-for-merge ends with: TR-607-1 and TR-688-1. On when the
#   owner is asked at the merge: FR-664-1, and FR-664-3 for a machine with no Python 3.
# - "The init script has run again", on when the default branch requires the merge queue: FR-590-8 and
#   FR-590-9.
#
# Notes for whoever edits this skill:
# - The machine is checked before the first init-repo, `--check` included. The end of "The machine
#   has what the factory needs" says which missing things init-repo can run without.
# - "The PR has merged" watches the PR's state as well as running wait-for-merge, because the wait
#   can end with the PR still open (TR-607-1, TR-688-1).
# - The session merges the PR without asking the owner (FR-664-4). With no Python 3, the hook can't
#   tell whether the PR changes a protected file, so the owner merges it (FR-664-3).
---

# Setting up a project's repo

This skill sets up one repo on GitHub for the software factory, with this plugin's `init-repo` and
`wait-for-merge` commands. Run each by its name, from any folder. `init-repo` runs the factory's
init script, which changes the repo's settings on GitHub and opens a PR with the files it adds.

The repo is the one the owner names, as `<owner/name>`. When the owner names none, take the repo of
the checkout this session is in, and say which repo that is. When there's no such checkout, ask.
Never run `init-repo` on the factory's own repo, `nimbusscale-org/software-factory`. It would turn
on the standards plugin there, which gives that repo's sessions a second copy of the standards. Tell
the owner so, and stop.

Copy this checklist into your task list, and tick off each one once it holds:

```
- [ ] The machine has what the factory needs
- [ ] The owner has agreed to the changes
- [ ] The init script has run
- [ ] The PR has merged
- [ ] The init script has run again
- [ ] The owner has the final report
```

## The machine has what the factory needs

Never ask the owner for the Claude Code token, and never read or print it. Don't open the machine's
settings file, or print any line of it. The command below checks only that the token's line is
there.

Run this:

```bash
uname -m
bash --version | head -n 1
for tool in mv sed grep find; do "$tool" --version 2>&1 | head -n 1; done
docker ps --quiet >/dev/null && echo "Docker works"
gh auth status --hostname github.com
echo "git name: $(git config --get user.name)"
echo "git email: $(git config --get user.email)"
python3 --version
settings="${FACTORY_ENV_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/software-factory/.env}"
if sed -n 's/^FACTORY_CLAUDE_CODE_OAUTH_TOKEN=//p' "$settings" | tail -n 1 | grep -qE '^"?[^"]'; then
  echo "$settings has the token's line"
else
  echo "$settings doesn't have the token's line"
fi
```

Go through the whole table, then tell the owner everything the machine lacks in one message, with
how to add each thing. When it lacks nothing, say so.

| What the machine needs | How to add it |
|---|---|
| An x86-64 processor: `uname -m` prints `x86_64` | Nothing adds it. The owner needs another machine. |
| bash 4 or newer | Install a newer bash, and put it first on the PATH. |
| The GNU command line tools: each tool prints a version. macOS's own tools don't work. | Use a Linux machine, or install the GNU tools and put them first on the PATH. |
| Docker, which this user can run | Install Docker and start it. When Docker refuses this user, let the user run it, such as by adding them to the `docker` group and logging in again. |
| `gh`, logged in to github.com | Install the GitHub CLI, then run `gh auth login --scopes project`. |
| The `project` scope on the active login. `read:project` isn't enough. | `gh auth refresh --hostname github.com --scopes project`. When the login comes from the variable `GH_TOKEN` or `GITHUB_TOKEN`, the owner gives that token the scope on GitHub's site. |
| git, with a name and an email | Install git, then run `git config --global user.name "<name>"` and `git config --global user.email "<email>"`. |
| Python 3 | Install Python 3. |
| The machine's settings file, with the token's line | The steps below. |

The owner does the steps for the token in a terminal of their own, since what runs in this session
reaches you, with `!` too. Give the owner these steps, with the path the command printed:

1. Make the file, readable only by them:
   `mkdir -p "<the file's folder>" && touch "<file>" && chmod 600 "<file>"`
2. Make a token with `claude setup-token`.
3. Open the file in an editor, and add the line `FACTORY_CLAUDE_CODE_OAUTH_TOKEN=<token>`.

`init-repo` runs without the GNU tools, Python 3 and the token. When the machine lacks only some of
those, go on, and leave them for the final report. When it lacks anything else, wait until the owner
says it's there, then run the check again before you go on.

## The owner has agreed to the changes

See what the init script would change. It changes nothing with `--check`:

```bash
init-repo <owner/name> --check
```

Give each `init-repo` call a time limit of 10 minutes, since it first downloads the factory's image.

It prints a line for each thing it would change, then its warnings. It exits with 1 when there's
something to change, so that status alone isn't a failure. It failed when it printed an error in
place of those lines. Then tell the owner the error and how to fix it, and stop until it's fixed.

Act on what it printed:

- **Something to change:** show the owner every change and every warning, and leave none out. When
  it also names an open PR, that's the init script's own from an earlier run, and new files go into
  it. Say that you'll run the init script a second time once its PR merges. Say what that run does
  where the repo is public and the checks workflow on its default branch runs the checks job on each
  PR and in the merge queue: it has the default branch require the merge queue, with the checks job
  as a required check, and turns on auto-merge. When a warning says the repo is private, or what its
  checks workflow lacks, say that the second run won't do that for this repo as it is. Say too that
  you'll merge the PR once its checks pass. Ask whether to go ahead, and wait for the answer. The
  owner asking you to set up the repo isn't that answer, since the owner hadn't seen the changes yet.
- **Nothing to change, but an open PR of the init script's:** give the owner the PR and each
  warning. Say that you'll merge it once its checks pass, and what the second run then does, as
  above. Ask whether to go ahead.
  Once the owner agrees, go on to "The PR has merged".
- **The repo is set up already:** go on to the final report, with each warning.

When the owner says no, stop, and change nothing.

## The init script has run

Once the owner agrees, run it:

```bash
init-repo <owner/name>
```

Give the owner the link to the PR, each warning, and each thing the output says is left for the
project to do, such as giving the `Makefile`'s targets their commands.

When it fails, tell the owner the error and how to fix it. Once it's fixed, run it again. That's
safe, since it leaves what's already set up as it is. When GitHub refuses the push because the login
lacks the `workflow` scope, which a push of a GitHub Actions workflow needs, the owner adds it with
`gh auth refresh --hostname github.com --scopes workflow`.

When the output names no PR, there's nothing to merge. Go on to the final report.

## The PR has merged

Merge the PR yourself, without asking the owner again. When the PR changes a protected file, this
plugin's hook has Claude Code ask the owner at the merge command.

Leave the merge to the owner in two cases. Tell the owner the PR waits for them, and keep the
commands below running, so you know when it merges:

- **The machine has no Python 3.** The hook needs it, so ask the owner to merge the PR on GitHub's
  site.
- **The owner turns the merge down** when the hook has Claude Code ask.

Start both of these with the Bash tool in the background, each in a call of its own. Wait for Claude
Code's notice that one ended, and don't check on them while they run.

This one ends once the PR is merged or closed, whoever does it, and prints which. It also ends when
`gh` fails 10 times in a row, and prints `gh failed`:

```bash
failures=0
while ((failures < 10)); do
  if state="$(gh pr view <PR number> --repo <owner/name> --json state --jq .state)"; then
    failures=0
    [[ "$state" == OPEN ]] || break
  else
    failures=$((failures + 1))
    state="gh failed"
  fi
  sleep 60
done
echo "$state"
```

This one watches the PR's checks too:

```bash
wait-for-merge <owner/name> <PR number>
```

The last line of its output says how it ended. Leave the first command running, whatever this one
says:

- **`merged` or `closed`:** the first command ends too. Act on that one.
- **`checks passed`:** the PR hasn't merged yet. Merge it, as below.
- **`waited 60 minutes`:** find out why the PR hasn't merged. When no check runs on the repo's PRs,
  such as when the checks workflow doesn't run on them, there's nothing to wait for, so merge the PR,
  as below. Otherwise tell the owner what it waits on, unless you've told them already, and start
  `wait-for-merge` again, so you hear of it when a check fails or the merge queue removes the PR.
- **Anything else, or an error:** find out why, and tell the owner, with how to fix it. Once it's
  fixed, start `wait-for-merge` again. When the merge queue removed the PR, add the PR to the queue
  again first, as below. Otherwise the wait ends on the old removal.

Whether the PR's base branch requires the merge queue is the PR's `isMergeQueueEnabled`:

```bash
gh api graphql -f query='query($owner: String!, $name: String!, $number: Int!) { repository(owner: $owner, name: $name) { pullRequest(number: $number) { isMergeQueueEnabled } } }' -F owner=<owner> -F name=<name> -F number=<PR number>
```

When it's `true`, add the PR to the merge queue as soon as both commands above run. GitHub merges it
once its checks pass:

```bash
gh pr merge <PR number> --repo <owner/name>
```

When it's `false`, wait for `checks passed`, then merge the PR:

```bash
gh pr merge <PR number> --repo <owner/name> --merge
```

When GitHub refuses because the repo doesn't allow merge commits, use `--squash` or `--rebase` in
place of `--merge`, whichever the repo allows. When it refuses for another reason, tell the owner,
with how to fix it.

Once the merge command works, start `wait-for-merge` again if it isn't running, since the merge queue
can still remove the PR.

When the first command ends, act on what it printed:

- **`MERGED`:** go on to the next step.
- **`CLOSED`:** the PR was turned down. Go on to the final report, and say the repo isn't fully set
  up.
- **`gh failed`:** tell the owner the error and how to fix it, such as with `gh auth login`. Once
  it's fixed, start the command again.

## The init script has run again

As soon as the PR has merged, run the init script again, without asking the owner again:

```bash
init-repo <owner/name>
```

The first run couldn't have the default branch require the merge queue when the checks workflow
wasn't on that branch yet.

Give the owner what it changed, and each warning. When it fails, act as "The init script has run"
says. When it names an open PR, go back to "The PR has merged" with that one. When a warning says
what the repo's checks workflow lacks, the default branch won't require the merge queue until the
workflow on it is fixed and the init script runs once more. Tell the owner that, and offer to do
both.

## The owner has the final report

Tell the owner:

- whether the repo is set up, with its PR
- what the last run of the init script changed, such as the default branch requiring the merge queue
- each warning that still holds, and each thing left for the project to do
- each thing the machine still lacks to run the factory, and how to add it
