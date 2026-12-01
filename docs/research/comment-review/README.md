# Comment review: the code comments in `src/` against the comment standards

2026-11-30. A record of the second doc curator run, done by hand in #215. It isn't kept up to date.
The fixes it led to are in the PR that closes #215, and what it taught us about the curator is in
`docs/blueprints/factory-spec-notes.md`. The first run, on the specs, is in `../spec-review/`.

While the run went on, these files were in `scratch/comment-review/`, so the paths in them say
that. The snapshot they name was a worktree of main at `dc27bdd`, which isn't kept.

## The files, in the order they were written

- `script-output.txt`: the doc check script's output over all of `src/`, run with the repo's first
  commit as the base, so every line counted as added.
- `brief.md`: the brief each of the six review agents followed.
- `findings/`: each agent's findings, one file per agent, with its notes for the curator at the
  end. Five agents each took a group of folders. The sixth checked every cited spec ID.
- `checked.md`: every finding checked once against the code and the specs, with repeats merged,
  and the questions for Joe.
- `decisions.md`: Joe's answer to each question.
- `fix-brief.md`: the brief the five agents that made the fixes followed, one folder group each.
