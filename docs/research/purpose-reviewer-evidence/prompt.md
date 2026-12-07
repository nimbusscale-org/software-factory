# Brief: find the problems that got past a factory run's reviewers

## Why

We're deciding whether to build a "purpose reviewer" for the software factory (issue #141 in
nimbusscale-org/software-factory). The factory runs an issue through an implementer, then
reviewers (a quality reviewer that checks the code works, a doc reviewer that checks docs and code
comments follow the doc standards), then opens a PR. Acceptance tests, written from the issue's
acceptance criteria before the run, are also in place. After the run, the run supervisor or an
interactive session with the owner may push more commits before merge.

The purpose reviewer would check four things nobody checks fully today:

1. **Criteria**: the work meets each acceptance criterion in the issue.
2. **Tests**: each spec item (FR-/TR-/TD-/CS- IDs) and bug fix the work calls for has a test.
3. **Code vs docs**: the code does what the docs (specs, blueprints, prompts, READMEs) say, and
   the docs say what the code does.
4. **Design and standards**: the work follows the issue's Design section and the factory's
   standards (`plugin/skills/standards/`, e.g. tests.md).

We want to know how often a problem under one of these four checks got past the run, and how bad
those problems were.

## Your job

You get a JSON file of factory PRs, from `scripts/signals.py`. For each PR it gives the issue number(s), the run
folder(s) on this machine, the commits pushed after the PR opened (these came from the run
supervisor or a session, not the run), and later issues/PRs/comments that mention the PR or issue.

For each PR, find every problem that:

- falls under one of the four checks above, and
- was in the run's work when the run finished, and
- was found only after the run, by a later commit on the PR, a later issue or PR, or a comment.

Sources to read (use `gh` with `-R nimbusscale-org/software-factory`; the factory's checkout is
read-only for you):

- The issue body (`gh issue view N`), especially Acceptance criteria and Design.
- The PR description and comments (`gh pr view N --comments`). The factory's PR comment lists the
  reviewers' findings.
- Each later commit: `gh api repos/nimbusscale-org/software-factory/commits/<sha>` or
  `git -C <checkout> show <sha>` (fetch first if missing). Read the message and diff, and work out
  why it was made. Many late commits just answer a reviewer's finding, rename, rewrap, merge main
  or start CI; those are not misses unless they reveal a four-check problem the reviewers didn't
  raise.
- Each later mention: read just enough to tell whether it reports a problem with this PR's work, or
  only cites it. Most are citations.
- The run folder's `reviews.jsonl` (each reviewer's findings per round). Use it to tell whether an
  existing reviewer already raised the problem. If a reviewer raised it and the run fixed it, it's
  not a miss.

Don't count: bugs in code logic that the quality reviewer's job covers (unless they also break a
criterion), doc-style problems, problems that arose from a later change on main, or changes in
direction the owner decided later.

## Grade each miss

Grades are tentative; the owner will calibrate them on examples, so give your reasoning.

- **Major**: the work doesn't do what the issue asked, in a way that would hurt a real run or a
  real project (wrong behaviour, a criterion not met, a security gap).
- **Moderate**: nothing breaks today but something misleads later: a spec item with no test, code
  that differs from a spec item agents will read.
- **Minor**: a corner case, wording slip, small standards break, cheap to catch later.

## Also note overlap

For each PR, from `reviews.jsonl`, count the existing reviewers' findings that fall under the four
checks (they caught a purpose-type problem). Give the count per check and one example ID.

## Output

Write a JSON file at the output path you're given: a list with one object per PR:

{"pr": 123, "issue": [122], "misses": [{"check": 1-4, "what": "plain one or two sentences",
  "evidence": "commit sha / issue or PR number / comment, and a short quote", "found_by":
  "late commit by session | run supervisor | later issue | later PR | comment", "grade":
  "major|moderate|minor", "why_grade": "...", "would_later_catch": "what else would have caught
  it, if anything"}], "overlap": {"1": n, "2": n, "3": n, "4": n, "example": "..."},
  "notes": "anything unclear"}

Be strict. A miss needs evidence you can point to. If unsure, put it in "notes", not in "misses".
When done, reply with a short summary: PRs looked at, misses by check and grade, and the two or
three most serious misses with one sentence each.
