# The run supervisor's model: which model writes acceptance tests well enough

2026-12-05. A record of what was measured on this date. It isn't kept up to date.

Issue: #475, which sets the run supervisor to Opus at medium effort.

## Why this was measured

The run supervisor ran on Opus at high effort. Most of its job is set steps: start the run, wait,
settle the run's PR, merge. The one step that needs real judgment is writing the issue's
acceptance tests. The implementer can't change an acceptance test, so a test that asks for
something the issue doesn't ask for makes the run build it anyway. This measures whether a cheaper
setup writes acceptance tests as well as Opus at high effort, and what each one costs.

## What was measured

Three setups wrote the acceptance tests for three past issues, one session each:

- **Setups:** Sonnet 5.5 at high effort, Opus 5.5 at high effort, and Opus 5.5 at medium effort.
- **Issues:** #459 (easy: one test file, 75 lines when the supervisor wrote it), #468 (medium:
  154 lines) and #443 (hard: 337 lines in two files, for two new modules). All three were done
  through the factory, and their PRs merged.

Each session ran `claude -p` with `prompt.md` in this folder. The prompt is the run supervisor's
two sections on reading the issue and writing its tests, with three changes. It writes the tests
only. It commits them on a local branch, with no push. The issue's Design already names what the
tests call, since the run supervisor wrote those names into it just after pushing the tests.

Each session worked in a copy of the factory at the commit the issue's acceptance branch started
from, with one commit and no history, so nothing after that point was in it. It had no GitHub
access. Its prompt held its issue, the issue's parent and the parent's other sub-issues as they
read 5 minutes after the acceptance branch's commit, from GitHub's edit history, without comments
and without issues opened later. `snapshot.py` builds that text, and `run-one.sh` runs one
session.

`grade.sh` checks each session's tests:

- They fail on the code the session started from.
- They pass on the code as the issue's PR merged it. This is the strongest check: a test that
  fails on code that was reviewed and merged asks for something that code doesn't do.
- Ruff, mypy and the test check script pass on them. mypy reports the modules the work hasn't
  built yet, and nothing else.

The test sets were also read side by side.

The costs are Claude Code's estimates at API prices, from each session's result.

## Results

| Setup | Issue | Minutes | Turns | Cost | Output tokens | Cache reads | Cache writes | Tests | Pass on merged code |
|---|---|---|---|---|---|---|---|---|---|
| Sonnet high | #459 | 1.8 | 37 | $0.62 | 14,774 | 1,196,475 | 88,739 | 101 lines, 1 file | 6 of 6 |
| Sonnet high | #468 | 5.1 | 47 | $1.44 | 41,096 | 3,376,080 | 172,841 | 347 lines, 1 file | 13 of 13 |
| Sonnet high | #443 | 4.3 | 56 | $1.40 | 37,642 | 2,987,008 | 182,167 | 837 lines, 3 files | 22 of 23 |
| Opus high | #459 | 1.4 | 22 | $0.89 | 8,489 | 1,122,111 | 61,599 | 104 lines, 1 file | 5 of 5 |
| Opus high | #468 | 3.1 | 43 | $1.92 | 18,927 | 3,100,742 | 115,100 | 200 lines, 1 file | 3 of 3 |
| Opus high | #443 | 5.0 | 37 | $2.03 | 32,067 | 2,554,880 | 109,903 | 447 lines, 2 files | 9 of 9 |
| Opus medium | #459 | 1.0 | 21 | $0.65 | 6,101 | 740,268 | 47,652 | 82 lines, 1 file | 4 of 4 |
| Opus medium | #468 | 2.8 | 30 | $1.49 | 18,105 | 2,056,242 | 89,053 | 210 lines, 1 file | 4 of 4 |
| Opus medium | #443 | 3.4 | 27 | $1.50 | 22,278 | 1,821,353 | 86,175 | 460 lines, 2 files | 10 of 10 |

Totals for the three issues:

| Setup | Cost | Output tokens | Cache reads | Cache writes | Turns | Minutes |
|---|---|---|---|---|---|---|
| Sonnet high | $3.46 | 93,512 | 7,559,563 | 443,747 | 140 | 11.2 |
| Opus high | $4.84 | 59,483 | 6,777,733 | 286,602 | 102 | 9.5 |
| Opus medium | $3.64 | 46,484 | 4,617,863 | 222,880 | 78 | 7.2 |

Every session committed its tests, saw them fail on the starting code, and passed ruff, mypy and
the test check script. The doc check ran in 7 of the 9; both Opus sessions on #459 skipped it.

## Findings

**Opus at medium effort wrote tests as good as Opus at high effort, for about 25% less.** Every
test passed on the merged code, and the test sets covered the same acceptance criteria.

**Sonnet costs about what Opus at medium effort costs.** Its tokens are cheaper, but it took 80%
more turns and wrote twice the output.

**Sonnet made up a rule the issue didn't give, in both sessions on #443.** Its one failing test
expects the comment check's model call to leave out the Why of each spec item a comment cites.
Neither the issue nor the blueprint says so, and the merged code includes the Why. Neither Opus
session asked for it. A run given that test would have had to leave the Why out.

**Sonnet writes about twice as many tests,** and some of the extra ones ask for its own reading
of the issue. On #468 it asks that a retry message never name an item that passed the check,
which the issue doesn't say. On #443 it wrote 20 tests where Opus wrote 9 or 10. Each such test is
one more rule the implementer has to build to.

A first try, run before the setup above, gave Sonnet GitHub access. Its #443 session read a
comment on #443 and the body of #444, both written after the run, so its results aren't counted
here. Its #443 tests made the same guess about the Why.

## Limits

- One session per setup per issue, on three issues. A setup that does well here may do worse on
  another run of the same issue.
- The names the tests call were given. Choosing them is part of the run supervisor's job, and
  wasn't tested.
- Only writing acceptance tests was tested. The run supervisor's other judgment calls, such as
  settling a PR's findings to check, weren't.

## Tests not run

- Sonnet at high effort and Opus at medium effort on three more issues, such as #439, #440 and
  #448, to see whether the pattern holds.
- Each setup more than once on the same issue, to see how much its tests vary.
- Sessions that choose the names the tests call, with the issue's Design as it was before the run
  supervisor wrote them in.
- Sonnet with an added instruction not to test for anything the issue doesn't say, to see whether
  that stops its extra rules.
- The run supervisor's other judgment calls, such as settling a PR's findings to check, or
  deciding which findings left on a PR are real bugs, as #472 asks.

## Files

- `prompt.md`: the prompt each session got. `run-one.sh` puts the issue's number and its
  `issues.md` into it.
- `snapshot.py`: writes an issue, its parent and the parent's other sub-issues as they read at a
  time, from GitHub's edit history.
- `run-one.sh`: builds the copy of the repo and runs one session.
- `grade.sh`: checks each session's tests and prints its cost and tokens. It needs a copy of the
  repo at each issue's merged PR, in the issue's `merged` folder.
