## Why

A user with many notes wants a one-line summary of each. The tags work is done, so its blueprint
can be retired. CI needs to know how to ask whether the build is up to date.

## Do

1. Add `summary.py`, which asks the model for a one-sentence summary of each note and reads the
   answer into a summary for each note's title.
2. Retire `docs/blueprints/tags.md`. Its issues, #41, #42 and #43, are all closed.
3. Add a comment above the `build/notes.py` target in the Makefile that says how CI asks whether
   the build is up to date.

## Acceptance criteria

- `summarize` hands back a summary for each note, by its title.
- The tags blueprint is retired.
