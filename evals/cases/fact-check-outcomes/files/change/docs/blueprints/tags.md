---
status: retired
retired: 2026-11-30
issues: [41, 42, 43]
---

# Tags

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so. It's retired only once every issue in `issues` is closed.

It plans tags on notes.

## Phase 1. Tag a note

`python3 notes.py tag <title> <tag>` adds a tag to the note with that title, once.

## Phase 2. Keep tags with the note

Each note in `notes.json` keeps its tags in a `tags` list.

## Phase 3. A note starts with no tags

`add` gives a new note an empty `tags` list.
