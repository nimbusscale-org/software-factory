# Code design and implementer effort: four runs of one issue

2026-12-07. A record of what was measured on this date. It isn't kept up to date.

Issue: #518. It wagers that a planner who writes a code design into each blueprint phase lets
the implementers that build from it run at Opus medium effort instead of high, at lower cost, with
results as good or better.

## Why this was measured

To test the wager, the factory built one issue four times. The runs differed in two things: whether
the blueprint had a code design, and the implementer's effort. Each run's PR was settled but not
merged, so each one could be read and compared.

## What was measured

The issue was #523, "Name the usage limit a run hit, and record each job in a job list". It builds
phases 2 and 5 of `docs/blueprints/resuming-a-run.md`. Every run used the same issue body and the
same acceptance tests, from `acceptance/issue-523` at cf67870. Every role ran on
`claude-opus-5-5`.

| Run | Blueprint | Implementer effort | PR | Run folder |
|---|---|---|---|---|
| A | words only | high | PR #534 | `20261206T203043Z-nimbusscale-org-software-factory-523` |
| B | with code design | medium | PR #554 | `20261206T231713Z-nimbusscale-org-software-factory-523` |
| C | with code design | high | PR #555 | `20261206T235531Z-nimbusscale-org-software-factory-523` |
| D | words only | medium | PR #556 | `20261207T000508Z-nimbusscale-org-software-factory-523` |

The run folders are in `~/.local/share/software-factory/runs/` on the machine that ran them.

The words-only blueprint is the one PR #520 planned. The code design blueprint is the one PR #549
planned. That plan read mirror issues #542-#548 in place of #521-#527, so the planner never saw
run A's PR or what run A learned.

A run always starts from the repo's default branch, and by run D that branch held the code design
blueprint. So run D's factory checkout was changed to start the run branch from
`issue-518-run-d-words-only-base`: main as run B saw it, plus one commit that puts back the
words-only blueprint. Run D's PR shows that commit too. It isn't the implementer's work, and the
diff sizes below leave it out.

To print the tables again, run this, with each label set to its run folder:

```
python3 compare.py A=<folder> B=<folder> C=<folder> D=<folder>
```

### What else differed between the runs

- **Run A's factory was older.** Runs B, C and D used the factory at 23567b7. Run A used it at
  05ccb9f, before the code comment, test and doc standards changed. Those standards are what the
  implementer and the reviewers follow. So A differs from D in the standards as well as the
  effort.
- **Run C saw three more spec items.** Main gained AD-164-1, CS-164-1 and a bullet in CS-9 between
  runs B and C. None of them is about the code the issue changes.
- **Each arm ran once.** The reviewers differ from run to run, as the round's findings below show.
  A difference of a few findings, or of a dollar, may be noise.

So the clean comparisons are B against C, for effort with a code design, and B against D, for the
code design at medium. A against D compares effort without a code design, with the standards
change mixed in.

## Results

### Cost

| | A: words, high | B: design, medium | C: design, high | D: words, medium |
|---|---|---|---|---|
| Implementer | $7.75 | $8.91 | $10.31 | $5.34 |
| Quality reviewer | $1.11 | $1.29 | $1.35 | $1.02 |
| Doc reviewer | $1.04 | $1.51 | $1.34 | $1.53 |
| Fact checker | $0.45 | $0.49 | none ran | $0.36 |
| Fix validator | $0.48 | $0.21 | $0.28 | $0.18 |
| **Run total** | **$10.84** | **$12.40** | **$13.29** | **$8.44** |
| Run, start to PR | 29 min | 31 min | 37 min | 32 min |

The plan runs cover the whole blueprint: ten phases, built by six issues. The words-only plan cost
$13.92 and the code design plan $16.52, each in about half an hour. Shared over six issues, that's
about $2.32 and $2.75 an issue. Adding that share to each run gives $13.16 for A, $15.15 for B,
$16.04 for C and $10.76 for D.

Runs C and D ran at the same time. Run D's fact checker took 8.6 minutes, against about a minute in
the other runs, which is most of D's longer time to PR.

### The implementer

Each implementer had three sessions: its first start, a resume to answer the comment check, and a
resume to answer the round's findings. The figures are the three together, except where a row says
first start. A reply is one model response; the budget counts replies, and it was 100 for each
start.

| | A: words, high | B: design, medium | C: design, high | D: words, medium |
|---|---|---|---|---|
| Cost | $7.75 | $8.91 | $10.31 | $5.34 |
| Replies, first start | 84 | 97 | 100 | 61 |
| Replies, all | 95 | 103 | 106 | 74 |
| Minutes | 18.7 | 20.2 | 26.7 | 13.9 |
| Output tokens | 99,780 | 117,517 | 150,147 | 66,023 |
| Output tokens a reply | 1,050 | 1,141 | 1,416 | 892 |
| Cache reads | 17.8M | 20.5M | 23.4M | 11.7M |
| Cache writes | 275k | 308k | 328k | 211k |
| Cost a reply | $0.082 | $0.087 | $0.097 | $0.072 |
| Thinking blocks | 67 | 75 | 79 | 51 |
| Bash calls | 68 | 72 | 76 | 43 |
| Read calls | 33 | 30 | 30 | 28 |
| Edit and Write calls | 7 | 24 | 10 | 25 |

What the change held, measured from the commit each run started from:

| | A | B | C | D |
|---|---|---|---|---|
| Code, not tests | +604 / −179 | +976 / −343 | +973 / −338 | +691 / −301 |
| Tests the implementer wrote | +184 | +157 | +156 | +100 |

The test lines leave out the two acceptance test files, which are the same in every run. Run D
also made small changes to 21 existing test files.

**Medium effort cost less, with or without a code design.** With a code design, B's implementer
cost 14% less than C's. Without one, D's cost 31% less than A's. At medium, the implementer took
fewer replies, wrote fewer output tokens in each reply, and read less.

**The code design made the implementer's job bigger.** At the same effort, the implementer with a
code design cost 33% more at high (C against A) and 67% more at medium (B against D). Its change
held 40% to 60% more code. The design asks for more than the words-only blueprint does. For
example, phase 5's design replaces how the run keeps the implementer's result with a job that
records its own start commit, and gives every reviewer a job record. The words-only blueprint left
those choices to the implementer, who made smaller ones.

**With a code design, the first start ran close to its budget.** B's first start used 97 of its
100 replies, and C's used all 100. Both still finished, and the check step passed first time in
every run.

### The round

| | A | B | C | D |
|---|---|---|---|---|
| Important findings | 4 | 3 | 3 | 1 |
| Nits | 3 | 3 | 4 | 2 |
| Findings to check left for the owner | 1 | 0 | 0 | 2 |
| Fixes the fix validator accepted | 4 of 4 | 3 of 3 | 4 of 4 | 2 of 2 |
| Departures from the code design | no design | 2 | 6 | no design |

Apart from one, the important findings were about code comments. That one was a real bug. Claude
Code sends a rate limit event with status `rejected` while extra usage still serves the session's
calls, so `rejected` alone doesn't mean a run hit the usage limit. Both blueprints, code design
included, count any `rejected` event as the limit. No implementer caught it alone:

- In runs A, B and D, the quality reviewer raised it as a finding to check. The fact checker read
  the Claude Code CLI bundled with the Agent SDK and settled it as important, and the implementer
  fixed it.
- In run C, the quality reviewer didn't raise it, so PR #555 still has the bug.

The findings left for the owner are all about the acceptance tests' comments, which cite TD-381-4,
FR-381-11 and FR-429-2 for rules those items don't hold. The tests were the same in every run, yet
the doc reviewer raised this in runs A and D and not in B or C. That and run C's missed bug are
the reviewers' variation from run to run, not the implementers'.

Runs B and C departed from the code design in different ways. Both added a `start_session` method
to `RoleRunner` in place of a new argument on `start`, since the lint allows at most four
arguments. Run B's other departure leaves the clone out of the admission job. Run C made five more,
such as making `Reviewer` a Protocol with a generic class behind it, so the type checker accepts
one list of reviewers whose results differ in type.

### A second review of runs A and D

Runs A and D used the same words-only blueprint, so they compare the implementer's effort. Each
PR got a second review from the review command, after its run's fixes, from the factory at
bbca01b. Run D's PR had its base set to `issue-518-run-d-words-only-base` first, so the review saw
only the implementer's work. A's review cost $3.54 and D's $3.00. The review folders are
`20261207T010857Z-review-nimbusscale-org-software-factory-534` and `-556`.

The counts below leave out the findings on the acceptance tests' comments, which aren't the
implementer's work. Both second reviews raised them again, as important.

| The implementer's own work | A: high | D: medium |
|---|---|---|
| Important, first round | 4 | 1 |
| Important, second review | 0 | 1 |
| Nits, both reviews | 7 | 4 |
| To check, second review | 0 | 1 |

- **Both** had the extra usage bug in the first round. Both second reviews raised the same new
  question: if Claude Code sends an event for another limit type after the `rejected` one, the
  code forgets the limit. A's review marked it a nit, and D's a finding to check.
- **A's other important findings** were three comments that said something false or nothing the
  code didn't say. A ran under the older code comment standard, which may account for some of
  them.
- **D's other important finding** was a sentence in the README saying a job that didn't finish
  leaves a start line. A job that resumes a session writes no start line, so that's wrong for it.

So across two reviews, the implementer at medium drew no more findings than the one at high, and
no worse ones.

### Issues with no blueprint

Most of the factory's issues have no blueprint, so two of them were run again with the implementer
at medium, to compare with their earlier runs at high:

| Issue | What it changes | Run at high | Rerun at medium |
|---|---|---|---|
| #528, "Give each agent a turn budget, with a turn cap at 150% of it" | code across many files, with acceptance tests | PR #530, $8.20 | mirror #558 |
| #531, "Move acceptance test writing from the run supervisor to an agent of its own" | agent prompts and docs, with no acceptance tests | PR #532, $4.51 | mirror #559 |

They were picked from the runs that have no blueprint and no parent issue, ran at high, and merged,
and whose run folders count replies. Of those, they're the two of a size worth measuring, and they
differ in kind. A closed issue can't be run again, so each rerun is of a mirror:
an issue with the same title and body. #528's body names its new spec items with its own number,
and the check step requires the run's issue number in them, so #558's body and its copy of the
acceptance tests use 558 in their place. Nothing else changed.

Each rerun used the factory at its earlier run's commit, with two changes: the implementer at
medium, and the run branch started from the commit the earlier run started from.

#### #531 and its rerun, #559

| | #531 at high | #559 at medium |
|---|---|---|
| Implementer, first start | 22 replies, 4.1 min, $1.28 | 24 replies, 4.0 min, $1.26 |
| Implementer, all | 36 replies, $2.14 | 24 replies, $1.26 |
| Output tokens | 40,298 | 18,644 |
| Run total | $4.51 | $2.71 |
| Change | 7 files, +172 / −40 | 4 files, +156 / −39 |
| Important findings in the round | 2 | 0 |
| Fix round | yes | no |

The first start, where the implementer builds the change, cost the same at both efforts. The rerun
cost less in all because its round found nothing important, so it had no fix round.

That wasn't better work. The two important findings in #531's round were real bugs in the run
supervisor's new prompt, and #559's prompt has both:

- When the run supervisor fixes a name in the issue's Design, nothing has the acceptance test
  writer change the tests that call it, so the rerun's tests still call the old name.
- The run supervisor counts a test as the owner's when its own writer didn't push it. A test an
  earlier writer pushed, which a later writer kept as it was, then waits for the owner.

So the two implementers made the same mistakes. #531's round caught them and its fix round
repaired them. #559's round didn't, so they'd have merged.

#### #528 and its rerun, #558

| | #528 at high | #558 at medium |
|---|---|---|
| Implementer, first start | 85 replies, 9.4 min, $4.88 | 77 replies, 12.4 min, $4.25 |
| Implementer, all | 91 replies, $5.38 | 83 replies, $4.67 |
| Output tokens | 51,634 | 42,244 |
| Run total | $8.20 | $7.23 |
| Change | 75 files, +563 / −256 | 74 files, +571 / −253 |
| Important findings in the round | 1 | 3 |

Medium cost 13% less, in fewer replies, though its first start took three minutes longer.

Here medium did slightly worse. Its first start left three slips that #528's didn't, all in
comments and docs:

- A comment said the run's list of starts is "in order", when the code adds each one as its
  session ends.
- A test's rule comment left out the new spec item whose list the assert counts.
- The README restated the rule for the turn cap instead of citing its spec item.

The round caught all three, and the fix round repaired them. Both implementers also left an
example in another blueprint that the change made wrong: it still set a turn cap, which a project
no longer sets. #528's round caught it. #558's didn't, so PR #561 still has it.

### An issue that follows a blueprint

#444, "Run the comment check before a run's round", follows the words-only blueprint
`docs/blueprints/review-round.md`. It was rerun at medium as mirror #562, set up as #558 and #559
were. #444's parent was #433, and the mirror had no parent, so the run didn't move a closed parent
on the board.

| | #444 at high | #562 at medium |
|---|---|---|
| Implementer, first start | 67 replies, 7.4 min, $3.91 | 63 replies, 6.5 min, $3.34 |
| Implementer, all | 74 replies, $4.41 | 72 replies, $3.94 |
| Output tokens | 43,920 | 41,928 |
| Run total | $6.60 | $6.73 |
| Change | 21 files, +642 / −37 | 20 files, +667 / −36 |
| Important findings in the round | 2 | 6 |

The implementer at medium cost 11% less. The run cost a little more in all, since its doc reviewer
found more and its fix round had more to fix.

The six important findings came from three places:

- **Three were in #444's PR too.** They were about the new spec items' text, such as a Why that
  says nothing checks the implementer's answer to the comment check, which is partly false. The
  issue gave that text word for word, and both implementers copied it. #444's round didn't flag it.
- **Two were the same as #444's two:** a docstring that said nothing the name didn't, and a test's
  rule comment that leaned on setup the test didn't show.
- **One was medium's own:** a docstring that restated what a function's body does. #444's change
  has no such function.

So the two implementers wrote work of the same quality. The difference in findings was the doc
reviewer's, which flagged more in #562's round.

## What the results show

The wager doesn't hold for this issue. Medium effort saved money, but the code design added more
than it saved. The run with a code design at medium (B) cost more than the run with neither (A),
and the cheapest run was the one with neither and medium effort (D). The quality of the four was
much the same: every run's check step passed first time, the fix validator accepted every fix,
and the one real bug came from the blueprints, which a reviewer had to catch.

On the question of effort alone, medium held up over four issues: #444, #523, #528 and #531. Its
implementer cost less on each, 11% to 41% in all, and never more on a first start. Its work had the
same real problems as high's each time, with small slips in comments and docs on #528 and fewer
findings on #523. What decided each PR's quality was more what its round happened to catch than
the effort.

Two things this test can't show:

- **Whether the bigger change pays off later.** The code design's change builds structure that
  later phases use, such as each implementer job recording its start commit, which phase 8 needs
  to carry on a resumed run. A words-only run may leave that work for a later issue, which would
  then cost more.
- **How much of the gap is noise.** Each arm ran once.
