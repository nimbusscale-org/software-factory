# Spec review: the whole specs against the doc standards

2026-11-29 to 2026-11-30. A record of the first doc curator run, done by hand in #206. It isn't kept
up to date. The spec changes it led to are in #210, and what it taught us about the curator is in
`docs/blueprints/factory-spec-notes.md`.

While the run went on, these files were in `scratch/spec-review/`, so the paths in them say that.
The snapshot they name was a worktree of main at `008f3b7`, which isn't kept.

## The files, in the order they were written

- `brief.md`: the brief each of the seven review agents followed.
- `findings/`: each agent's findings, one file per agent, with its notes for the curator at the
  end.
- `checked.md`: every finding checked against the specs, with duplicates merged and the rest
  grouped into 15 topics.
- `verify-brief.md`, `verified-v1-topics-1-7.md` and `verified-v2-topics-8-15.md`: a second check
  of each finding and verdict, by two more agents.
- `decisions.md`: the change agreed with Joe for each topic, and the conflicts between them.
- `plan.md`: the plan for making the agreed spec changes.
