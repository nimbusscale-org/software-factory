# The factory's GitHub settings set by hand

A how-to doc: the settings of the factory's board that GitHub's API can't set, and the GitHub App
that adds issues to the board, and how to set them on GitHub. `uv run set-up-board` sets every other
setting of the board, from `board.toml` next to this file and the factory's config.

The API sets a view's name, layout, filter and visible fields, but not what its columns are, or how
it's grouped, sorted or sliced. It can't set the order of the views either. It can delete a built-in workflow, but can't turn one on or off, or choose the status it
sets. These settings rarely change, so they're set by hand, or by an agent working in a browser.

The board is at `https://github.com/orgs/<owner>/projects/<number>`, with the owner and number in
the `[board]` table of `src/software_factory/factory.toml`. Run `uv run set-up-board --check`
first. If it lists anything, run `uv run set-up-board`, since the views below must exist before
they can be set.

## Views

Open each view by its tab, and change its settings from the View menu at the right of the filter
bar. Then save the view, from Save view in the same menu, and choose Save when GitHub asks to
confirm. GitHub keeps a change to a view only once it's saved.

| View | Column by | Group by | Sort by | Slice by | Field added |
|---|---|---|---|---|---|
| Factory | Status | none | none | none | Type |
| Mine | Status | none | none | none | Type |
| All | Status | none | none | none | Type |

Each view shows its issues as columns, one for each status. All shows every issue, and Factory and
Mine split them by the `factory` label. Each view also shows each issue's type. Add the Type field
from Fields in the View menu. GitHub's API can't see the Type field, so `board.toml` can't list it,
and when `uv run set-up-board` changes a view's fields, Type has to be added to that view again.

Then drag the All tab to the first place in the row of tabs, so the board opens on it. GitHub
opens a board on its first view, and its API can't set the order of the views.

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
