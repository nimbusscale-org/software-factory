# Issue size: what a run costs, and how big an issue can be

2026-12-26. A record of what was measured on this date. It isn't kept up to date.

Issue: #766. The guidance that came out of it is "An issue's size" in
`plugins/standards/skills/standards/github.md`.

## Why this was measured

The guidance suggested splitting an issue over about 650 words, 5 steps in Do or 10 spec items. It
came from `../implementer-turns/`, and was sized to the implementer's turn budget. The owner
thought it made issues too small, since each run pays again to learn the codebase. They would also
rather have the work cost less than finish sooner.

## What was measured

The 61 runs from 2026-12-22 to 2026-12-25 that opened a PR and ran on Opus 5.6: 42 on
software-factory and 19 on dust-law. The implementer ran at medium effort. `runs.csv` has a row
for each, and one for #784, a throwaway run that the numbers here leave out.

`runs.py` makes `runs.csv` from the run folders, the run supervisors' and acceptance test writers'
transcripts, and GitHub:

`python3 runs.py ~/.local/share/software-factory/runs ~/.claude/projects > runs.csv`

Costs are at API prices. A run's cost leaves out the run supervisor and the acceptance test
writer, which have columns of their own. When an issue had several runs, each row has the issue's
whole cost for those two. Context is the tokens in one model call: input, cache reads and cache
writes.

## Findings

1. **Turns don't limit size any more.** The implementer's first start took 19 replies at most,
   with a median of 9, against a budget of 100. In `../factory-runs-retro/`, on Opus 5.5 at high
   effort, it took up to 72.
2. **Context does.** Claude Code compacted the implementer's context at about 370,000 tokens in 3
   of the 61 runs: #745, #754 and #756, all on software-factory. It was during the first start in
   #756, and in the fixes after the reviews in the other two. After the first start, fixes added
   72,000 tokens at most, in runs that weren't compacted.
3. **Compaction didn't clearly hurt the work.** In #745 and #754 it came after the reviewers had
   reported, so it didn't cause their findings. The fix validator rejected 2 of the 39 answers in
   those three runs, and 14 of 189 in all of software-factory's. Three runs is too few to be sure.
4. **Much of a run's cost is fixed.** A straight-line fit gives $4.06 plus $4.07 per 1,000 lines
   on software-factory, and $2.96 plus $1.52 per 1,000 lines on dust-law. The run supervisor and
   the acceptance test writer add about $1.60 more per issue.
5. **Bigger issues cost less per spec item.** See the first table below.
6. **Up to about 1,300 lines, a run's time hardly depends on its size on software-factory.** See
   the second table. Dust-law's runs are faster, since its checks take about a minute, against
   nearly five.
7. **No run failed because of its size.** The runs that ended with no PR, or whose PR was closed
   for a new run, had other causes, such as a refused tool call.

Dust-law's issues by size, with the run supervisor and the acceptance test writer in the cost:

| Issues | Spec items | Cost each | Cost per spec item | Minutes to the PR | Important findings |
|---|---|---|---|---|---|
| #87, #88, #89, #90, #91 | 4 to 11 | $3.31 to $7.98 | $0.60 | 4 to 18 | 3 |
| #98, #99, #105 | 14 to 20 | $5.67 to $7.83 | $0.40 | 8 to 12 | 1 |
| #110, #116, #119 | 43 to 48 | $12.34 to $13.17 | $0.28 | 35 to 39 | 8 |

Software-factory's runs by the lines their PR added, as medians, from the start of the run:

| Lines added | Runs | Minutes to the PR | Minutes to the merge |
|---|---|---|---|
| Under 300 | 12 | 36 | 47 |
| 300 to 699 | 18 | 38 | 47 |
| 700 to 1,299 | 7 | 44 | 54 |
| 1,300 to 2,499 | 4 | 68 | 89 |
| 3,015 | 1 | 135 | 156 |

## What tracks the context

How closely each measure tracks the implementer's context after its first start, as a correlation
(r):

| Measure | software-factory | dust-law |
|---|---|---|
| Files the PR changed | 0.83 | 0.95 |
| Lines the PR added | 0.83 | 0.84 |
| Words in Design and Acceptance criteria | 0.81 | 0.89 |
| Words in the whole body | 0.73 | 0.89 |
| Spec items | 0.63 | 0.89 |
| Steps in Do | 0.18 | 0.70 |
| Words in Do | -0.05 | 0.69 |
| Words in Why | -0.11 | 0.57 |

Files and lines are counted after a run. The owner left files out of the guidance, since
estimating them means knowing the code, which makes an issue cost more to write.

## The limits `github.md` uses

- **1,000 words in Design and Acceptance criteria, for work that mostly changes existing code.**
  The five software-factory issues over it, with 1,011 to 1,392 words, are the five whose first
  starts used the most context, 294,000 tokens or more. Three were compacted. The next five, with
  900 to 974 words, peaked at 281,000 or less.
- **2,000 words for most work.** The three dust-law issues over it, with 2,103 to 2,357 words,
  peaked at 298,000 to 320,000 tokens, and none was compacted. The next longest, with 1,284 words,
  peaked at 174,000.

## Limits of this data

- The limits were picked from the same runs they're checked against, so only new runs can test
  them.
- The 2,000 rests on three issues, which merged the day before this was written. Bugs in them
  could still turn up.
- Dust-law was mostly new code. As it grows, more of its work will change existing code.
- The runs span four days, and the factory changed over them.
