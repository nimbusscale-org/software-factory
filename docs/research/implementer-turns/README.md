# Implementer turns: what the runs took, and what an issue that's too big looks like

2026-12-01. A record of what was measured on this date. It isn't kept up to date.

Issue: #174. The guidance that came out of it is "An issue's size" in
`plugin/skills/standards/github.md`.

## Why this was measured

The run on #109 reached the implementer's turn cap of 100 and ended with no PR. #174 asked to set
each role's default cap from the turns real runs take. The owner chose to keep the cap and treat a
run that reaches it as a sign its issue is too big. This measures how many turns the implementer
took, where they went, and what about an issue could warn that it's too big before a run starts.

## What was measured

Every run folder on the machine that started the runs, from 2026-11-27 to 2026-12-01, that has an
implementer: 18 runs on software-factory and 3 on dust-law. The review command's runs have no
implementer, so they're left out.

For each run, `turns.py` reads:

- **Turns,** from the run folder's `agents.jsonl`: Claude Code's `num_turns` for the implementer's
  first start and for each resume.
- **Calls before the first edit,** from the first start's transcript: the tool calls up to the
  first `Edit` or `Write`, or the first shell command that writes a file.
- **Check runs,** from the same transcript: each shell command that runs `tools/check-code.sh` or
  `make check`.
- **The PR's first commit,** from GitHub: its files and lines. The workflow commits after the
  implementer's first start, so this is the work that start did.
- **The issue,** from GitHub: its body's length in words and characters, the numbered steps in Do,
  and the distinct spec IDs it lists.

Every run used `claude-opus-5-5` at `high` effort. The prompts and the standards changed across
these days.

To make `runs.csv` again: `python3 turns.py ~/.local/share/software-factory/runs > runs.csv`. It
needs `gh` signed in.

## Results

The 21 runs, by the turns their first start took. Files and lines are the PR's first commit.

| Issue | First start | Resumes | Calls before first edit | Check runs | Files | Lines added | Words | Do steps | Spec items |
|---|---|---|---|---|---|---|---|---|---|
| sf #109 | 101, at the cap | | 47 | 2 | no PR | | 876 | 7 | 15 |
| sf #236 | 77 | 7, 5 | 35 | 6 | 15 | 695 | 450 | 7 | 7 |
| sf #183 | 76 | 14 | 28 | 6 | 19 | 848 | 712 | 7 | 22 |
| sf #181 | 72 | | 22 | 8 | 18 | 1,121 | 537 | 6 | 11 |
| sf #200 | 69 | 13, 14 | 26 | 13 | 24 | 418 | 658 | 6 | 9 |
| sf #152 | 68 | 12 | 32 | 8 | 12 | 921 | 547 | 2 | 5 |
| sf #199 | 57 | 8, 5 | 21 | 11 | 16 | 599 | 415 | 4 | 6 |
| sf #198 | 55 | | 26 | 3 | 9 | 466 | 532 | 5 | 6 |
| sf #197 | 54 | 9 | 17 | 9 | 10 | 234 | 500 | 5 | 7 |
| sf #165 | 47 | | 16 | 7 | 12 | 460 | 562 | 4 | 8 |
| sf #180 | 44 | 11, 12 | 16 | 4 | 4 | 55 | 265 | 4 | 2 |
| sf #182 | 42 | | 19 | 4 | 15 | 283 | 499 | 6 | 10 |
| sf #184 | 37 | | 19 | 6 | 12 | 351 | 483 | 5 | 8 |
| dl #26 | 36 | | 11 | 4 | 10 | 1,170 | 806 | 7 | 19 |
| sf #179 | 32 | | 15 | 4 | 6 | 150 | 321 | 4 | 3 |
| dl #25 | 28 | | 7 | 3 | 17 | 1,324 | 499 | 7 | 9 |
| sf #208 | 26 | | 13 | 3 | 1 | 9 | 304 | 0 | 0 |
| dl #25 | 24 | | 7 | 4 | 19 | 1,339 | 499 | 7 | 9 |
| sf #161 | 19 | 6, 10 | 10 | 5 | 3 | 49 | 376 | 2 | 2 |
| sf #213 | 17 | | 7 | 2 | 10 | 23 | 266 | 0 | 2 |
| sf #145 | 12 | | 6 | 1 | 1 | 9 | 273 | 0 | 1 |

`sf` is software-factory and `dl` is dust-law. The two dl #25 rows are two runs on the same issue.

How well each measure tracks the first start's turns, over the 20 runs with a PR, as a
correlation (r) and a straight-line fit:

| Measure | 17 software-factory runs | All 20 runs |
|---|---|---|
| Calls before the first edit | r = 0.92, turns ≈ 2 + 2.4 × calls | r = 0.92 |
| Lines added | r = 0.86, turns ≈ 27 + 0.05 × lines | r = 0.34 |
| Files changed | r = 0.78, turns ≈ 19 + 2.5 × files | r = 0.59 |
| Do steps | r = 0.78, turns ≈ 20 + 7 × steps | r = 0.51 |
| Words in the issue's body | r = 0.77, turns ≈ 0.12 × words − 7 | r = 0.53 |
| Spec items | r = 0.69, turns ≈ 29 + 2.8 × items | r = 0.46 |
| Check runs | r = 0.67, turns ≈ 21 + 4.4 × runs | r = 0.69 |

## Findings

1. **The first start is the one that has to fit.** The cap applies to each start and each resume
   on its own. The 13 resumes took 5 to 14 turns each. The first starts that finished took 12 to
   77, with a median of 43. Five of the 20 took 68 to 77.
2. **Reading before the first edit tracks turns most closely.** It took 6 to 35 calls in the runs
   that finished, and 47 in #109. It can't be seen before a run.
3. **Of what can be seen while the issue is written, its words, Do steps and spec items track
   turns, on one codebase.** On software-factory, r is 0.69 to 0.78. The files and lines a change
   touches track turns as well or better, but the implementer chooses them, so they can't be
   known while the issue is written.
4. **Lines changed track turns only on code with a lot around it.** On software-factory, lines
   added track turns well (r = 0.86). The dust-law runs wrote 1,170 to 1,339 lines of new code,
   with little existing code to read, in 24 to 36 turns. With them in, r drops to 0.34. The same
   runs pull down every other measure, since their issues were long and their turns were few.
5. **#109 ran out partway.** It read for 47 calls before its first edit. About 15 of those read the
   Agent SDK's own code to work out `session_store` and `cli_path`, or tried things out in a
   scratch folder. Its edits went into the Dockerfile, two new scripts, `tools/run-sfe.sh`,
   `tools/test-in-sfe.sh`, CI, the git copies, the contract, the transcripts code and the tests. At
   the cap it had run the full tests twice, and hadn't started on the docs. Its body was the
   longest of the 21, with 7 Do steps and 15 spec items.

## The thresholds `github.md` uses

`github.md` suggests a split when either of these holds:

1. The body is longer than about 650 words, has more than 5 steps in Do, or has more than about 10
   spec items. On software-factory, the fit for words puts 650 words at about 70 turns. Each
   issue over 650 words took 69 turns or more.
2. The work changes more than one layer of the system, such as the image, the scripts, CI and the
   app's code. Of the runs here, #109 is the clear case.

Against these runs, the first sign flags each of the 5 issues that took 69 turns or more: #109,
#236, #183, #181 and #200. It misses #152, which took 68 turns with 547 words, 2 Do steps and 5 spec
items. It flags one software-factory issue that took few turns: #182, with 6 Do steps and 42 turns.
It flags both dust-law issues, whose long lists of game rules took few turns as new code.

One sign is enough, not two, since the owner would rather have more, smaller issues than fewer,
larger ones. The thresholds fit the 100-turn default, so they'd need checking if the default
changes.

Left out of `github.md`:

- **Aiming for about 60 turns.** Nothing in the runs settles a number to aim for.
- **More than about 12 files.** Files track turns, but the implementer chooses which files to
  change, so the issue's writer can only guess at them.
- **A library or a system the implementer has to learn first.** It adds to the reading, but the
  work still has to be done after it, and #109 is the only case, which was big in every other way
  too.

## Limits

- 21 runs, 18 of them on one codebase, over five days. The prompts, the standards and the issues'
  style changed over that time.
- "Calls before the first edit" counts a shell command as an edit only when it matches a few
  patterns, such as `cat >` or `sed -i`. A run that writes files another way is counted as reading
  for longer.
- `turns.py` finds each run's PR by the run's branch, and takes the PR's first commit as the
  implementer's first start. A PR whose first commit was later rewritten would show the wrong
  files. None were checked by hand.
