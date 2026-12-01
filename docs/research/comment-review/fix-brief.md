# Comment review: shared brief for the fixes

The comment review of `src/` is done, and every finding is checked and decided. Your job is to make
the agreed fixes in the files your task gives you.

## Where things are

- The branch to edit, in its own worktree:
  `a worktree of the fix branch`.
  Edit files only there. Other agents edit other folders of the same worktree at the same time,
  so never run git commands that change the tree (no checkout, stash, reset, commit or add).
- The findings, one file per review agent:
  `scratch/comment-review/findings/`. Their
  line numbers are from main at `dc27bdd`, which the worktree started from.
- The verdict on each finding:
  `scratch/comment-review/checked.md`. A
  finding marked **merged** is fixed as part of the one it's merged into, using both findings'
  text and the note. **Dropped** findings aren't fixed.
- Joe's decisions on the findings that needed him:
  `scratch/comment-review/decisions.md`. They
  win over a finding's own suggested fix.
- Two new spec items, already in the worktree's `docs/functional-spec.md`:
  - **FR-99.** When a run or the review command reads the settings a project sets, the factory
    shall read them from the commit the work started from, not from the work.
  - **FR-100.** When the factory can't put a run's run branch on GitHub, the comment that FR-14
    calls for shall say that the run branch isn't on GitHub, and why.
  - FR-86 is narrowed to a run that puts its run branch on GitHub.

## What to read first

In the worktree, with the Read tool, in full: `plugin/skills/standards/code-comments.md` and
`plugin/skills/standards/tests.md`. `tests.md` has two new rules near the top and under "Each test
names the rule it checks": a marker that's false, or in the wrong place or form, is fixed even in
an older test, and a marker for a detail no spec item holds names the item, then the detail.

## What to do

1. Find every finding that touches a file your task owns, in any of the six findings files, and
   its verdict in `checked.md`. Copy the list into your task list.
2. For each one, read the code around it in the worktree, then make the fix. The suggested fix is a
   starting point, not text to paste. Check it against the code, and write the comment the way
   `code-comments.md` asks: plain words, one idea per sentence, the specs' terms, an ID cited
   rather than restated. When a fix renames something, change every use of the name in your files.
3. Don't fix anything that isn't a finding, and don't change behavior. The one exception is a fix
   whose finding asks for a small code change, such as a rename, a query's `first: 1`, or pulling
   a check into a named function.
4. When your task says another agent or Joe's session handles part of a finding, leave that part.
5. Check your work: run `uv run --locked ruff format src/software_factory/<folder>`,
   `uv run --locked ruff check --ignore-noqa src/software_factory/<folder>`, and
   `uv run --locked pytest src/software_factory/<folder>` from the worktree root, for each folder
   you own. Fix what fails. The full check runs once all agents are done.

## Your reply

A short list: each finding you fixed, by agent and number, and anything you couldn't fix or did
differently from its suggestion, with why. Keep it under 30 lines.
