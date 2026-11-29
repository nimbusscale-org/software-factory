---
status: active
retired:
---

# Testing a run's work

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans four changes to how the implementation loop tests a run's work. Each phase below is built
as its own task issue. Where this blueprint and a spec disagree, the spec wins.

## Why the change

A test is worth its cost when its expected value comes from somewhere the code's author didn't
write. A spec item is one such place. A test written before the work is another. A test that an
agent writes after its own code copies its expected values from that code. When the agent
misreads the issue, the code and the test are wrong in the same way, and the test passes.

The loop now lets the implementer write any tests it likes. The review rubric's label for a
missing test then asks for more of them. In the check of the quality reviewer, that label was 25 of
its 32 important findings. So the review rounds mostly ask the implementer for another test of the
code it just wrote.

The phases below make tests point back to the specs, cut the default rounds, try mutation testing
as a check on the tests, and add acceptance tests that are written before the work.

## The order

Phases 1, 2 and 3 can be built in any order. Phase 4 needs phase 1, since `tests.md` holds the
rules for writing acceptance tests.

```mermaid
flowchart LR
    P1[1. Test standards] --> P4[4. Acceptance tests]
    P2[2. Two rounds]
    P3[3. Mutation spike]
```

## Phase 1. The test standards

Add `tests.md` to the factory's standards, for a project's tests. Each run gets the
factory's own standards folder, so the implementer and the quality reviewer read the same rules.
The factory's own code follows them too.

`tests.md` says:

- **Each test names the rule it checks.** That's the ID of a spec item, such as an `FR`, `TR`,
  `TD` or `CS`, or the bug the test guards against. For example, FR-5 says the loop refuses a run
  with fewer than 1 round. A test that passes 0 and checks for the refusal names FR-5.
- **A test with no rule to name isn't written.** A test that checks a helper returns the same list
  it returns today names nothing, so it isn't written.
- **How an acceptance test is written,** for phase 4. It's written before the work, from the
  issue's acceptance criteria. It tests from the outside, through the project's commands, API or
  files, never its internals. It names the `FR` or `TR` it checks. It fails before the work is
  done.

The rules cover each test a change adds or changes. Tests already in a repo aren't changed to name
a rule.

Then:

- **The implementer's prompt** points to `tests.md` in its steps for doing the work.
- **The review rubric's labels for a missing test** are removed. Whether each spec item and bug
  fix the work calls for has a test is the purpose reviewer's check, since it's part
  of whether the work meets the issue. The quality reviewer doesn't read the specs to know which
  items apply. A new note label, N5, is for a test the change adds or changes that names no rule.
  It's a note, not a fix, so a test with no rule shows in the PR without costing a round.
- **The quality reviewer's prompt** has it read `tests.md` with the rubric. Where it says to look
  at the tests, it points to F5 and N5, and says not to look for missing tests.
- **The standards' README** lists `tests.md` among the files that aren't about docs, and
  says who reads it. The repo's `CLAUDE.md` adds it to the doc map, and says to read it before
  writing or changing a test.

## Phase 2. Two rounds by default

The factory's default number of rounds goes from 3 to 2. Round 1 reviews the work. Round 2 reviews
only the fixes, as TR-4 already has it.

- FR-32 holds the default of 2. It's a new item, not a change to the one with a default of 3,
  since a different default changes the item's meaning.
- Set `rounds = 2` in `factory.toml`, and change the tests that check the default.

Why 2: Joe, "Maybe 2 rounds is fine, 1 for the fix and then 1 for reviewing the fixes." FR-32's
Why gives the reason.

## Phase 3. A mutation testing spike

Mutation testing makes small changes that break the code, such as turning `<` into `<=`. Each
changed copy is a mutant. The tool runs the tests against each mutant. A mutant the tests still
pass on survives, and shows a gap in the tests.

The spike runs a Python mutation tool, starting with mutmut, on the changes of a few of the loop's
merged PRs in this repo. It measures:

- How long a run takes, on only the lines a change touched.
- How many mutants survive.
- Of those, how many show a real missing test, and how many change nothing a test could see.
- Whether the tool can limit itself to the lines a change touched, or needs help from a script.

The results go in `docs/research/mutation-spike/README.md`, like the code review spike's.

The spike decides whether the loop gets a mutation step, and its shape. The shape to try: after
each implementer result, the workflow runs the project's mutation command on the changed lines.
It gives the surviving mutants to the implementer with the round's findings. Each project names its
mutation command in its settings file, since the tool depends on the language. The spike also says
whether the purpose reviewer's check for a missing test stays once a mutation step runs.

## Phase 4. Acceptance tests written before the work

A run on an issue with acceptance tests takes them before the implementer starts, and the
implementer can't change them. The tests come from the planning session, where the owner agrees on
the issue. An issue without them runs as it does now.

An acceptance test is a test like any other. It differs only in being written before the work, and
in being locked while a run works on its issue. Once the issue's PR merges, nothing treats it
differently from the project's other tests.

```mermaid
flowchart TD
    A[Planning session: settle what the tests call, write the issue and its acceptance tests] --> B[Push the tests to acceptance/issue-N]
    B --> C[Run starts: run branch from the default branch]
    C --> R{Does the acceptance branch touch a file the default branch has?}
    R -- yes --> X[Run refused, issue to Needs attention]
    R -- no --> D[Code: copy in the acceptance tests, commit them]
    D --> E[Code: run each file, list any that already pass]
    E --> F[Implementer: do the work]
    F --> G[Code: put back any change to the tests, run them]
    G --> H[Rounds, with failing tests given to the implementer]
    H --> I{Any acceptance test failing at the end?}
    I -- yes --> J[PR opens, issue to Needs attention]
    I -- no --> K[PR opens as it does now]
```

### The planning session

"How an acceptance test is written" in the standards' `tests.md` says how the planning session
writes the tests: what they call is settled in the issue first, which items get one, and that they
go only in new files. "An issue's acceptance tests" in `github.md` says how it pushes them, to a
branch named `acceptance/issue-<number>`.

*Accepted gap:* the acceptance branch stays after the issue's PR merges, until a person deletes it.
A second run on the issue needs it until then, and nothing in the loop acts on a merge.

*Accepted gap:* an acceptance branch holds only test files, so a test keeps the data it needs in
its own file. A test that needs a lot of data can run into a project's limit on a file's length,
such as this repo's 300 lines. Acceptance tests check from the outside, so they rarely need much
data.

*Accepted gap:* a test already in the repo isn't locked, even when it checks an item the issue
lists. Say an issue reworks code that an existing test checks. The implementer can change that
test, and only the diff shows it to the quality reviewer. Locking existing files the planning
session names is more to build, and no implementer has been seen weakening an old test.

### The `test` target

The project contract gets a third target, so a run can run one file's tests:

- `make test` runs all the project's tests. `make test FILE=<path>` runs only the tests in that
  file.
- `make check` runs every test `make test` runs, plus the project's other checks, such as its
  linter. The implementer runs only `make check`, so a passing `make check` means every test passed,
  the acceptance tests too.
- It follows the rules the other targets follow: no GitHub token or Claude Code token, 10 minutes,
  and no change to a file git doesn't ignore.

Every project has it, and the factory refuses a run on a project without it, on any issue. At the
start of a run, the factory checks the target exists, and doesn't run it, since `make check`
already runs every test. The init script's new `Makefile` gets an empty `test` target. A repo
that already has a `Makefile` keeps it as it is (FR-56), and its runs are refused until the owner
adds the target.

*Why a target, and not a setting in the settings file:* the project contract keeps a project's
commands in the `Makefile`, with the rules for running them, so a new target gets those rules.

*Why it's named `test`:* acceptance tests are just tests. Joe: "They're just written ahead of time,
and they're not allowing the implementer to change, but that's the only difference."

*Why not `make check` with a file passed in:* `make check` runs the linter too. A lint error
anywhere, such as an unused import left mid-work, would count as a failing acceptance test. And
each project's `Makefile` would still need a change, so `check` knows what to do with the file.

### The run

1. **Taking the tests.** The workflow starts the run branch from the default branch, as it does
   now. When the acceptance branch exists, it copies in each file that branch adds since it left
   the default branch. It commits them as the run's first commit. Copying the files, not starting
   from the acceptance branch, keeps the run on the latest default branch when the acceptance
   branch is older.
2. **Refusing a branch that touches other files.** The workflow refuses the run when the acceptance
   branch changes or deletes a file the default branch has. It also refuses it when a file the
   branch adds is now on the default branch too, such as one merged after the branch was pushed.
   The refusal names the file. The issue goes to Needs attention, as for any run that ends without
   a PR. The run checks that the tests are only new files, rather than trusting the planning session.
3. **Before the work.** The workflow runs `make test FILE=<path>` once for each acceptance test
   file. An exit code of 0 means the file passes, and anything else means it fails. Each file that
   already passes is listed in the PR's comment, as FR-72 says. It goes by file and exit code since test tools don't share an output format, so no one
   reader could tell which single test failed in every project. A file with one passing test among
   failing ones isn't flagged. The planning session's own run of the tests covers that.
4. **Keeping them fixed.** An edit guard refuses the implementer's edits to the acceptance test
   files. A shell can still write to them, so after each implementer result the workflow also
   compares them with the first commit. It puts back any change, and the PR's comment says which
   files the implementer changed.
5. **A test the implementer thinks is wrong.** The implementer says so in a new field of its
   result, and leaves the test alone. The PR's description lists each one for the owner. Such a
   test still counts when it fails, and keeps the rounds going. At the default of 2 rounds that
   costs at most one round. Otherwise the implementer could flag any test it finds hard and end the
   rounds. When it still fails after the last round, the issue goes to Needs attention, as step 8
   says, with the flag in the PR for the owner.
6. **The quality reviewer.** Its prompt names the acceptance test files, and says the implementer
   can't change them. A problem it finds in one is a finding to check, which sends the issue to
   Needs attention under FR-29. As an important finding, it would cost a round that the
   implementer could only spend declining it.
7. **During the rounds.** After each implementer result, the workflow runs the acceptance tests.
   The failing files and their output go to the implementer with the next round's findings. A
   failing acceptance test keeps the rounds going, the same as an important finding.
8. **The end.** When an acceptance test still fails after the last round, the PR opens anyway. Its
   comment lists the failing tests, and the issue moves to Needs attention.

### The spec changes

The functional spec holds the new items: FR-65, FR-66, FR-67, FR-68, FR-69, FR-70, FR-71, FR-72,
FR-73, FR-74 and FR-75. The tasks that build them also make these changes:

- Replace FR-24, so a round with a failing acceptance test file isn't the last because its review
  found no important finding. A test the implementer thinks is wrong still counts.
- Replace FR-28, so a run with a failing acceptance test file doesn't show its PR as ready. Add an
  item next to FR-29, so it shows that the issue needs the owner.
- Change FR-54 so it cites FR-65 as well, so the init script's new `Makefile` has the `test`
  target a run needs.
- Replace FR-59, so the init script says the new `Makefile`'s `test` target does nothing too.
- In the standards' `project-contract.md`, add the `test` target, with the rules above.
- The implementer's prompt says which files are the acceptance tests, that it can run them with
  `make test FILE=<path>`, and that it can't change them.
- The quality reviewer's prompt, as step 6 of the run says.

## From the sources

- **The research report,** `docs/research/verification-report.md`. The rules above come from its
  "Oracle provenance determines value" and "Fix the oracle before the implementation". Its
  findings on mutation testing at Google and Meta are why phase 3 tries it. Its finding that LLM
  reviewers mostly find the same bugs is part of why phase 2 cuts a round. It also says to confirm
  a test fails before the work, which is step 3 of phase 4.
- **The ideation doc,** `docs/research/agentic-development-loop-ideation.html`. Its "Acceptance
  checks" kept the checks hidden from the implementer, in a private repo. This blueprint keeps
  them in the project's repo and locked, since a role's shell can read any file on the machine
  until roles run in containers. Hidden tests come after that.
- **The quality reviewer check,** `docs/research/quality-reviewer-check/README.md`. Its finding 8
  is the count of findings for a missing test above.
