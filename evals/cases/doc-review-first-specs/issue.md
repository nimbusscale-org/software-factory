## Why

The first step of the implementation loop: write its part of the factory's functional and technical specs. The factory has no specs yet, so this starts them. Later parts of the factory add their own sections.

Read #69 first. It holds the plan this issue is part of: what the loop is, how it's built by hand and proved on Dust Law, and the stages it grows through.

The specs go where the doc map in `CLAUDE.md` says: `docs/functional-spec.md` and `docs/technical-spec.md`.

## Scope

Joe narrowed the scope on 2026-11-23 to the smallest loop that works:

- It's started by hand on one issue, by a local command that Joe, or a session on his behalf, runs.
- The implementer does the work.
- The quality reviewer reviews it, and the implementer handles the findings. This repeats for a set number of rounds, which can be changed.
- The loop opens a PR. That's the end.

Left out of this version, to come in later iterations: the issue checker, the simplifier, the purpose reviewer, the drift checker, a doc reviewer, acceptance checks, attempts and retries, CI, the decision reviewer, labels and merging. Their entries stay in `factory-spec-notes.md`.

Joe is the user of the factory's functional spec. What he sees on the board, in issues and in PRs goes in functional requirements. How the workflow runs goes in the technical spec.

The answers to the design questions for this scope are in the round 1 comment on this issue.

## Sources

- The ideation doc, `docs/research/agentic-development-loop-ideation.html`. "How it runs", "The flow", "Who does what", "Code review inside the loop" and "When things go wrong" are the parts about the loop.
- `docs/blueprints/factory-spec-notes.md`, for decisions already made about the loop.
- The GitHub retro, in `docs/research/github-retro/`, for the issue and PR shapes it drafted.
- The road-trip-agent repo, as a reference for how its loop actually worked.

## Do

1. Write this version of the loop's functional and technical specs, following the doc standards in `docs/standards/`.
2. Decide what an issue holds when it reaches the loop, since that's the loop's input. This is the issue-shape part of #8.
3. Decide which board statuses the loop sets, and when.
4. Decide what the loop's agents need to know about GitHub, such as how to write the PR summary. #71 writes this down.
5. Move the notes entries about this version of the loop into the specs, and take them out of `factory-spec-notes.md`.

## Acceptance criteria

- The factory's functional and technical specs exist, cover this version of the loop, and meet the doc standards.
- The specs say what issue the loop takes, and which statuses it sets.
- No entry about the parts of the loop in this version is left in `factory-spec-notes.md`.

