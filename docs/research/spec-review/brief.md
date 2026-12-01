# Spec review: shared brief

This is a one-time review of the whole functional spec and technical spec against the factory's
doc standards. It's a first, manual run of what a "doc curator" would do: look at the docs as a
whole, not at one change. Nothing changed, so every item in your scope is in scope, and every
problem you find counts as an older problem. Report it anyway. That's the point of this run.

## Where things are

- Snapshot of main to review (read only):
  `scratch/spec-review/snapshot`
- The specs: `docs/functional-spec.md` and `docs/technical-spec.md` in the snapshot.
- The standards: `plugin/skills/standards/` in the snapshot. Read them from there with the Read
  tool. Don't load a skill for them; the installed plugin may be a different version.
- Your findings file: `scratch/spec-review/findings/<your agent name>.md`

## What to do

1. Read, in full, with the Read tool: `SKILL.md`, `project-docs.md`, `specs.md`,
   `changing-items.md`, `reviewing.md`, `review-rubric.md` and `worked-examples.md`. Don't skim
   them with Grep.
2. Read both specs in full, so you have the context for your scope.
3. Do the checks your task names, from "Then check by reading" in `reviewing.md`, on your scope
   only. Skip "Nothing was dropped", "Nothing was added that the source didn't settle" and "The
   rewrite stayed in scope": there's no source and no change. Grep the rest of the repo
   (blueprints, prompts, code) when a check needs it, such as finding every use of a name.
4. Edit nothing in the repo. Write only your findings file.

## How to write each finding

Number them. Each finding has:

- **Where:** the item ID, or file and line.
- **Label:** one of V1, D1, F7, F8, F10, N6 from `review-rubric.md`, picked the way the rubric
  says. (F7: a builder can't tell what to build or test. F8: facts and items don't match one to
  one. F10: a fact whose home is a spec is written only somewhere else. N6: breaks a standard, but
  nothing different would get built.)
- **Check:** which check in `reviewing.md` it fails, and the rule in the standards behind it.
- **What's wrong:** plain words, quoting the text.
- **Suggested rewrite:** the new text, or which items to merge, split or move, and where.
- **Why the rewrite fixes it.**

Report only real problems. A finding you're unsure of is fine if you say so in one line. Don't pad
the list: an item written the way the standards ask isn't a finding.

## End of your file

After the findings, add a section "Notes for the curator design" with at most five short points:
which checks were hard to apply to a whole doc rather than a change, where the standards were
unclear or contradicted each other, and anything a curator would need that you didn't have.

Your final reply to me is one line: how many findings, by label, and the path of your file.
