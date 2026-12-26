# The factory's GitHub settings set by hand

A how-to doc: the GitHub settings of the factory that are set by hand, and how to set them on
GitHub. They're the settings of the factory's board that GitHub's API can't set, the GitHub App that
adds issues to the board, and the merge queue that the factory's own repo requires on `main`, with
the setting that lets a PR join it.
`uv run set-up-board` sets every other setting of the board, from `board.toml` next to this file
and the factory's config.

The API sets a view's name, layout, filter and visible fields, but not what its columns are, or how
it's grouped, sorted or sliced. It can delete a built-in workflow, but can't turn one on or off,
or choose the status it sets. These settings rarely change, so they're set by hand, or by an agent
working in a browser.

The board is at `https://github.com/orgs/<owner>/projects/<number>`, with the owner and number in
the `[board]` table of `src/software_factory/factory.toml`. Run `uv run set-up-board --check`
first. If it lists anything, run `uv run set-up-board`, since the view below must exist before
it can be set.

## Views

Open the view by its tab, and change its settings from the View menu at the right of the filter
bar. Then save the view, from Save view in the same menu, and choose Save when GitHub asks to
confirm. GitHub keeps a change to a view only once it's saved.

| View | Column by | Group by | Sort by | Slice by | Field added |
|---|---|---|---|---|---|
| All | Status | none | none | none | Type |
| Top-level | Status | none | none | none | Type |

The board has two views. Both show issues as columns, one for each status. All shows every issue.
Top-level shows only the issues that aren't a sub-issue of another, so the owner can see the work
without the sub-issues under each parent. Both views also show each issue's type. Add the Type
field from Fields in the View menu. GitHub's API can't see the Type field, so `board.toml` can't
list it, and when `uv run set-up-board` changes a view's fields, Type has to be added to it again.

Drag the Top-level tab to the left of the All tab. The first tab is the view the board opens on,
and GitHub's API can't set the order of the tabs.

## Built-in workflows

Open the board's menu, then Workflows. Set each built-in workflow as the table says, and save it.

| Workflow | Setting |
|---|---|
| Item added to project | On. When an issue is added, set the status to Backlog. |
| Item closed | On. Set the status to Done. |
| Pull request merged | On. Set the status to Done. |
| Auto-close issue | On. Close the issue when its status is set to Done. |
| Auto-add sub-issues to project | On. |
| Auto-add to project | Off, or not there. |
| Pull request linked to issue | Not there. `uv run set-up-board` deletes it. |

A new issue starts in Backlog, so the factory never takes an issue the owner hasn't looked at. The
workflows left on add an issue to the board or move it to Done, and none changes a status the
factory sets. Auto-close issue is how the owner finishes an issue with sub-issues, by moving it to
Done.

Auto-add to project isn't used, since each repo's own GitHub Actions workflow adds its issues. The
comment on `WORKFLOW` in `src/software_factory/repo_init/files.py` says why.

## The App that adds issues to the board

Each repo's add-to-board workflow, which the init script writes, adds a new issue to the board with
a token from the GitHub App `nimbusscale-sfe-board`. Set the App up once, in the settings of the
organization nimbusscale-org.

- **The App.** An App of its own that belongs to nimbusscale-org, apart from the App the factory
  acts as. Its only permissions are GitHub's Projects permission for the organization, read and
  write, and the Issues permission, read. Its private key is stored in GitHub, where every GitHub
  Actions workflow in a repo can read it. With only these permissions, someone who gets the key can
  add issues to the board, but can't push code or open PRs. The App the factory acts as needs much
  wider permissions, such as writing code and PRs.
- **Its install.** Install it on all of nimbusscale-org's repos. The init script then doesn't have
  to add each repo to the App's install, which takes a user's token.
- **Its client ID and key.** Save the client ID as the organization variable
  `SFE_BOARD_APP_CLIENT_ID`, and the private key as the organization secret
  `SFE_BOARD_APP_PRIVATE_KEY`, both open to all of the organization's repos. On GitHub Free
  (AD-17), a public repo can read the organization's secrets and variables, so the init script
  saves nothing in each repo.

## The merge queue on the factory's own repo

The factory's own repo has `main` require GitHub's merge queue, so each PR merges only once its
checks pass with the latest commits of `main`, and a run's clean PR merges with nobody acting on it
(FR-590-1). On GitHub Free (AD-17), an organization's public repo can have a merge queue.

Set it in a ruleset on the repo. Open the repo's Settings, then Rules, then Rulesets, and choose New
ruleset, then New branch ruleset. Name it `main`, and set its Enforcement status to Active. Under
Target branches, choose Add target, then Include default branch. Under Branch rules, set the rules
the table gives, and leave every other setting as GitHub gives it. Then choose Create.

| Rule | Setting |
|---|---|
| Require merge queue | On. Merge method: Merge commit. Only merge non-failing pull requests: on. Status check timeout: 30 minutes. |
| Require status checks to pass | On. Add the checks `make-check`, `doc-check` and `claude-tests`, each from GitHub Actions. |

- **Merge commit.** The merge queue merges as the run supervisor's `gh pr merge --merge` does. The
  first parent of the commit the CI's jobs check
  in the merge queue is then `main`, with the PRs ahead in the queue. The `doc-check` job, and the
  `claude-tests` job's check of whether the change can affect a run, diff against that parent.
- **Only merge non-failing pull requests.** A PR whose check fails is removed from the queue,
  rather than merged with the PRs after it whose checks pass.
- **The required checks.** They're the jobs of the CI workflow, `.github/workflows/checks.yml`,
  which runs each of them on the PR and on the merge queue's `merge_group` event. GitHub adds a PR
  to the merge queue only once its required checks have passed on the PR. In the merge queue,
  `claude-tests` passes without running the tests that call Claude or the container tests, since
  the ones the PR's change calls for passed on the PR. The other jobs run in full.
- **30 minutes.** GitHub removes a PR whose checks don't report within the timeout, so a timeout
  shorter than a job would remove every PR. The CI's slowest job, `claude-tests` with its tests,
  takes well under a third of it in the CI's recent runs, which leaves room to spare.

Then turn on the repo's own setting that allows auto-merge. Open the repo's Settings, then General,
then Pull Requests, and set the setting the table gives.

| Setting | Value |
|---|---|
| Allow auto-merge | On. |

- **Allow auto-merge.** A PR joins the merge queue through auto-merge, both through `gh pr merge` and
  through a run's request for its clean PR (FR-590-1). GitHub refuses auto-merge while this setting
  is off, even on a branch that requires the merge queue, with "Auto merge is not allowed for this
  repository", so no PR could join the queue. On a project's repo, the init script turns it
  on (FR-623-1).
