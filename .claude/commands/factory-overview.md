---
description: Rebuild docs/factory-overview.html from the factory as it's built on main, and open a PR for it
---

# Rebuild the factory overview

`docs/factory-overview.html` shows the owner what the factory does today: one run from start to
finish, which steps are code, which are agents and which happen on GitHub, and what isn't built
yet. This command brings it up to date with `main` and opens a PR. The owner then tells you to
merge the PR, or gives you feedback to fix first.

The page describes the factory as built, not as planned. The specs say what the factory should
do, and the code says what it does. When they differ, the page follows the code and lists the gap
under "What's not built".

## 1. Make a worktree

Other sessions share the main checkout, so work in a new worktree from `origin/main`, in your
scratchpad. Name the branch `factory-overview-<UTC time>`, such as
`factory-overview-20261203T1630Z`.

```bash
git fetch origin
git worktree add -b factory-overview-<UTC time> <scratchpad>/wt-overview origin/main
```

Do every later step in that worktree.

## 2. Read what the factory does

Read all of these on `main`, in the worktree:

- `docs/functional-spec.md` and `docs/technical-spec.md`.
- The run's code: `src/software_factory/loop/` (start with `run.py` and `rounds.py`), and
  `src/software_factory/github/board.py` and `pull_request.py`.
- The review command: `src/software_factory/review/review.py`.
- Each role's view file: `src/software_factory/roles/*.view.md`.
- `tools/run-sfe.sh` and `.github/workflows/`.
- The open issues: `gh issue list --state open --limit 100`. Read the body of each one that adds
  or changes a step of a run.
- The front matter of each blueprint in `docs/blueprints/`.
- `git log` since the commit the page's top says it was read from. This shows what changed.

A spec item counts as built only when you found the code that does it. Most such code says so,
such as with "Meets FR-23" in a comment or docstring. An item with no code is not built, even if
its issue is closed.

## 3. Update the page

Change only these parts of `docs/factory-overview.html`:

- The opening paragraph, and the line under it that names the commit and date it was read from.
- The three blocks of the status row.
- The `steps` array in the script, which draws the run. Each step has a lane (`gh`, `code` or
  `agent`), a title, a short body and the items it cites. A step that isn't built gets the lane
  `gap`, and a `col` that says which lane it would be in.
- The "If a job fails" box.
- The "What's not built" list.

Leave the styles and the rest of the script as they are, unless the owner asked for a change to
them.

Write the way the owner's CLAUDE.md asks: plain words, short sentences, and one idea per sentence.
Cite spec items by ID, such as FR-23, and issues as `#123`. The page turns each one into a hover
card or a link.

## 4. Refresh the spec items and check the page

```bash
python3 tools/overview-spec-items.py
```

This writes every spec item's full entry into the page, for its hover cards. It fails when the page
cites an item the specs don't have. Fix the citation and run it again.

Then open the page in the owner's browser, with `xdg-open docs/factory-overview.html`.

## 5. Open the PR

When nothing changed but the commit and date line, the page is up to date. Tell the owner, remove
the worktree, and stop.

Otherwise, read `plugins/standards/skills/standards/github.md` for the PR's title and description.
Commit the page, push the branch, and open the PR. The PR has no issue. Its title is "Update the
factory overview". Its summary says what changed in the factory since the last version of the page,
such as a new step or a gap that's now built.

Give the owner the PR's link, and say in a few sentences what changed on the page.

## 6. Merge it or take feedback

Wait for the owner.

- When the owner says to merge it: `gh pr merge <number> --squash`. Then remove the worktree.
- When the owner gives feedback: make the change, run step 4 again, push, and open the page again.
  Then wait for the owner again.
