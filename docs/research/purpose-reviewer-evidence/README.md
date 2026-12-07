# Purpose reviewer evidence: what got past the factory's reviewers

2026-12-07. A record of what was found on this date. It isn't kept up to date.

Issue: #141, the purpose reviewer.

## Why this was looked at

The purpose reviewer would be one more reviewer in every round of every run, at about the cost of
the other two. Before building it, the owner wanted to know how often a problem it's meant to catch
got past the factory's runs, and how much those problems mattered.

The purpose reviewer's four checks, as #141 lists them:

1. **Criteria:** the work meets each acceptance criterion in the issue.
2. **Tests:** each spec item and bug fix the work calls for has a test.
3. **Code and docs:** the code does what the docs say, and the docs say what the code does.
4. **Design and standards:** the work follows the issue's Design and the factory's standards.

## What was looked at

Every merged factory PR on software-factory up to 2026-12-07: 109 PRs, from runs on 113 issues.
A factory PR is one whose branch starts with `factory/`.

`scripts/signals.py` lists, for each PR, the commits pushed after the PR opened and the later
issues, comments and PRs that mention it or its issue. 40 of 117 factory PRs got commits after
they opened, and 81 of the 109 merged ones were mentioned later. Most of both were routine, such as
an answer to a reviewer's finding or a citation. Merge commits that changed content were checked
by hand. Each was a fix for a clash with work that merged at the same time, such as a renumbered
spec item.

Four agents then read 27 or 28 PRs each, with `prompt.md`. For each PR they read the issue, the
PR's description and comments, the run folder's review records, each later commit and each later
mention. They listed each problem under one of the four checks that was in the run's work when the
run ended, and that the run's reviewers didn't raise. `data/prs.json` holds what they found.

A fifth agent traced how each problem was first raised, from the PRs and the sessions'
transcripts. `data/channels.json` holds the traces. The moderate problems and every trace were
checked by hand against the PRs, issues and transcripts. Where this README and the data differ,
this README holds the checked answer.

### Grades

Each problem got one of three grades. The owner checked them on three examples: PR #571
(moderate), PR #511 (not counted) and PR #397 (minor).

- **Major:** the work doesn't do what the issue asked, in a way that would hurt a real run or a
  real project.
- **Moderate:** nothing breaks today, but something misleads later. For example, a behavior with
  no spec item or test, or code that differs from a spec item agents will read.
- **Minor:** a corner case, a wording slip, or a small break from the standards, cheap to catch
  later.

### What doesn't count

A problem doesn't count when catching it would mean judging the issue itself, since no reviewer of
the work judges the issue. Nor does one that no reviewer of the work could check, such as a
criterion only an eval run can show.

## Results

13 problems were found in 11 PRs. 3 don't count. The other 10, in 9 PRs, are below. None is major.
4 are moderate and 6 are minor.

| PR | Check | Grade | The problem | Raised first by | Reached main |
|---|---|---|---|---|---|
| PR #571 | 3 | Moderate | A resumed run's PR comment listed only the agents started after the resume. FR-528-3 says it lists every start or resume past its turn budget. | The implementer, under "Decisions on open points" | No. The run supervisor fixed it. |
| PR #385 | 3 | Moderate | The new plan reviewer had no way to stop when the factory or the SFE kept it from a step, as TR-31 requires of every role. | The implementer, under "Doc and code disagreements" | No. The issue orchestrator session fixed it. |
| PR #532 | 3 | Moderate | The implementer added the `Written-by: acceptance-test-writer` commit line, which two agents came to rely on. No spec item recorded it. Issue #531 never asked for it. | The owner, a day later: "is that documented as like a technical decision or requirement?" | Yes. Issue #576 added TR-576-1. |
| PR #186 | 3 | Moderate | The review rubric told the quality reviewer both to judge code against its docstring and not to judge code against docs. | The quality reviewer, as nit R1-1, in a later review command on PR #193 | Yes. PR #294 removed it for another reason. |
| PR #186 | 3 | Minor | `label_reason` asked the quality reviewer to say why the labels above its pick don't fit, when the table put labels it may not use above them. | The quality reviewer, as nit R1-3, on PR #193 | Yes. The same wording is in the prompt today. |
| PR #185 | 3 | Minor | The implementer's "When to stop" section didn't say that a failed command from the role's own mistake isn't a reason to stop, against TR-29. | The quality reviewer, as nit R1-1, but only on its own prompt | No. Fixed when the owner asked to fix the nit. |
| PR #511 | 4 | Minor | A spec notes entry stayed after its decision went into the spec. | The implementer, under "Decisions on open points" | No. The run supervisor deleted it. |
| PR #556 | 3 | Minor | The new README said an unfinished job leaves a start line, which is false for a job that resumes a session. | The doc reviewer, as R1-3, in a review command the owner asked for | No |
| PR #375 | 3 | Minor | The run changed how a new spec item's ID is made, and an eval case's prompt still named no issue, so the agent stopped to ask for one. | The eval case's first run after merge, which the owner asked for | Yes. PR #378 fixed it. |
| PR #397 | 3 | Minor | The run wrote an eval case whose planted open point was already settled by FR-6 in the case's own made-up spec. The implementer wrote that the specs "don't say". | The eval case's first run after merge, which the issue planned | Yes. PR #404 fixed it. |

The three that don't count:

- **PR #511, a refused run's silence on GitHub.** Issue #428 said to delete FR-123, FR-124 and
  FR-125 and asked for nothing in their place, so no spec item or test kept a refused run from
  changing GitHub. The implementer flagged it, the run supervisor passed it up, and the owner had
  issue #514 add FR-514-1.
- **PR #463, a blueprint's list of issues.** The issue asked the run to list sub-issues that a run
  can't read. The implementer flagged it, and the run supervisor added the missing one.
- **PR #291, a criterion only an eval could show.** The implementer said it couldn't run the eval
  to check it. The owner then dropped that half of the criterion.

## How problems are caught today

- **The implementer's own notes catch the most before merge.** The implementer flagged 3 of the
  10, and all 3 of the ones that don't count. Each time, the run supervisor or the issue
  orchestrator session fixed it or passed it to the owner, and nothing it flagged reached main.
  The run supervisor's instructions limit it to what's already on the PR: the nits and older
  findings the implementer didn't get, the findings to check, and the implementer's calls on open
  points. It doesn't read the change for problems nobody raised.
- **What nobody flagged in the run mostly reached main.** 6 problems weren't raised by the
  implementer or the run's reviewers. Later review commands, eval runs and the owner found them. 5
  of those 6 reached main.
- **A later check catches some problems before they matter.** The two eval case problems were
  found by the eval's first run, within hours. The two moderate problems that reached main, PR
  #532 and PR #186, had no later check. One was found only because the owner asked a question, and
  the other went away by chance.
- **A finding can be lost on the way to the owner.** On PR #193, the quality reviewer raised both
  PR #186 problems as nits. The session reported that the doc reviewer found nothing on PR #186's
  work, and the nits went no further.
- **The tests check found nothing here,** since a missing test rarely makes anyone stumble. "Spec
  items with no test" below measures it another way.

## Spec items with no test

`scripts/untested_items.py` finds each spec item a merged factory PR added, and whether a test at
the PR's merge commit names it in a comment, as `tests.md` in the factory standards asks. It leaves
out the made-up projects in eval cases. `data/tests.json` holds each item, with a hand sort of the
untested ones.

- **Requirements:** 34 PRs added 91 FR and TR items. At merge, 6 had no test naming them. Five of
  those can't be checked by a test: they're about an agent's judgment or a cost, such as FR-440-2,
  when the fix validator accepts a fix. The sixth, TR-54, had a test that checked it but didn't
  name it, since the acceptance test was written before the item had an ID.
- **Decisions:** 15 PRs added 25 TD and CS items. At merge, 9 had no test naming them. Four could
  have had one, such as TD-527-3: "No two jobs of the same kind run at the same time." Three can't,
  such as a GitHub App setting, and two are covered by tests that name another item.

So a requirement with no test almost never merges. The acceptance tests and the test standards
already make each test name its rule. A test counts here when it names the item, so this doesn't
show whether the test checks the item well.

## What the existing reviewers already catch

The four agents also counted the run's own reviewer findings that fall under the four checks. They
drew the edges a little differently, so the counts are rough. Across the 109 PRs there were about
27 under criteria, 21 under tests, 145 under code and docs, and 31 under design and standards.
Most of the code-and-docs findings were the doc reviewer catching a blueprint or prompt that
disagrees with a spec item, or a test comment that cites a spec item that doesn't hold its rule.

## Cost

Each start of these roles, averaged over the software-factory run folders:

| Role | Starts | Average cost |
|---|---|---|
| Quality reviewer | 175 | $0.62 |
| Doc reviewer | 162 | $0.98 |

A purpose reviewer would likely cost about the same, in every round.

No measurement splits out what the run supervisor spends settling a PR. Issue #531 measured it at
about $2.28 a run over 36 runs, about 60% of that before the run starts. Issue #580 measured $1.37
a run for the run supervisor alone once the acceptance test writer split off, over five issues.
So settling the PR costs the run supervisor well under $1 a run.

## Limits

- Only problems that someone later noticed are counted. Problems no one has tripped over aren't.
- The PRs were first read by agents. Their grades and channels were checked by hand for the
  moderate problems and the traces, not for every PR with no problem found.
- Dust Law's four runs aren't included.

## Files

- `scripts/signals.py` lists each merged factory PR's later commits and later mentions.
- `prompt.md` is the prompt the four agents read the PRs with.
- `data/prs.json` holds each PR's problems, grades and overlap counts, as the agents found them.
- `data/channels.json` holds the trace of how each problem was first raised.
- `scripts/untested_items.py` finds the spec items each PR added and the tests that name them.
- `data/tests.json` holds each new spec item, whether a test names it, and the hand sort.
