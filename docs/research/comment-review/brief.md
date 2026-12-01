# Comment review: shared brief

This is a one-time review of every code comment in `src/` against the factory's comment standards.
It's a manual run of what a "doc curator" would do: look at the code's comments as a whole, not at
one change. Nothing changed, so every comment in your scope is in scope, and every problem you find
counts as an older problem. Report it anyway. That's the point of this run.

## Where things are

- Snapshot of main to review (read only), at `dc27bdd`:
  `scratch/comment-review/snapshot`
- The code: `src/software_factory/` in the snapshot.
- The specs: `docs/functional-spec.md` and `docs/technical-spec.md` in the snapshot.
- The standards: `plugin/skills/standards/` in the snapshot. Read them from there with the Read
  tool. Don't load a skill for them; the installed plugin may be a different version.
- The doc check script's output over all of `src/`:
  `scratch/comment-review/script-output.txt`.
  It was run with the repo's first commit as the base, so every line counts as added. Lines that
  name a blueprint, a prompt, `README.md` or a tools script are outside this review. Use the rest
  as a starting list, not as findings.
- Your findings file:
  `scratch/comment-review/findings/<your agent name>.md`

## What's in scope

- Every comment in your scope: line comments, comments at the end of a line of code, docstrings,
  and each file's top comment.
- Test files are in, including `conftest.py` and the `fake_*.py` helpers. Check only their
  comments, against `code-comments.md` and `tests.md`. Don't judge whether a test should exist.
- The prompts in `src/software_factory/prompts/` are out. They're text an agent reads, not
  comments.

## What to do

1. Read, in full, with the Read tool: `SKILL.md`, `project-docs.md`, `code-comments.md`,
   `tests.md`, `reviewing.md` and `review-rubric.md`. Don't skim them with Grep.
2. Read both specs in full, so you know the terms they define and what their items say.
3. Read every file in your scope in full, and check each comment with the checks in "Checking
   comments" in `code-comments.md`:
   - If it were gone, what would the next reader get wrong? If nothing, it goes.
   - Does it hold only what "What a comment holds" allows?
   - Is each claim true, and from a source you checked? "Where a claim comes from" says what a
     source is. To find one, read the spec items, the blueprints in `docs/blueprints/` (including
     `factory-spec-notes.md`), and the code. You may also use `git log`, `git blame` and read-only
     `gh issue view` and `gh pr view` on `nimbusscale-org/software-factory`, to find where a choice
     was made.
   - Is it written and placed the way "Where it goes" and "How it's written" ask?
4. Your task names any extra checks, or a check to skip.
5. Edit nothing in the repo. Write only your findings file.

## How to write each finding

Number them. Each finding has:

- **Where:** file and line.
- **Label:** one of these, from `review-rubric.md`, picked the way the rubric says:
  - F9: the comment says something false, or only repeats what the code says.
  - F10: a fact whose home is a spec is written only in the comment.
  - V2: the comment gives a rule or a reason that nothing you can find settles.
  - N7: the comment breaks a comment standard, but says nothing false, such as history.
- **Check:** which check it fails, and the rule in the standards behind it.
- **What's wrong:** plain words, quoting the comment.
- **Suggested fix:** the new comment, or "delete", or a code change such as a better name, when
  that's the standards' answer.
- **Needs Joe:** "no" when the fix follows from the standards and the sources alone. Otherwise
  "yes", and the question for him in one sentence. These need him: a reason whose source you
  couldn't find, a test marker that no spec item fits, and a comment describing behavior that no
  spec item holds but probably should.
- **Source:** what you checked the claim against, such as a spec item's ID, a blueprint section, a
  commit or an issue.

Report only real problems. A finding you're unsure of is fine if you say so in one line. Don't pad
the list: a comment written the way the standards ask isn't a finding.

## End of your file

After the findings, add:

- **Counts:** how many files you read, and roughly how many comments you checked.
- **Notes for the curator design:** at most five short points. Which checks were hard to apply to
  code as a whole rather than a change, where the standards were unclear or contradicted each
  other, and anything a curator would need that you didn't have.

Your final reply to me is one line: how many findings, by label, how many need Joe, and the path of
your file.
