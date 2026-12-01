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
implementer: 17 runs on software-factory and 3 on dust-law. The review command's runs have no
implementer, so they're left out. A run on #236 started while this was written. Its implementer's
first start had ended, but it had no PR yet, so it's in `runs.csv` and left out of the numbers
below.

For each run, `turns.py` reads:

- **Turns,** from the run folder's `agents.jsonl`: Claude Code's `num_turns` for the implementer's
  first start and for each resume.
- **Calls before the first edit,** from the first start's transcript: the tool calls up to the
  first `Edit` or `Write`, or the first shell command that writes a file.
- **Check runs,** from the same transcript: each shell command that runs `tools/check-code.sh` or
  `make check`.
- **The PR's first commit,** from GitHub: its files and lines. The workflow commits after the
  implementer's first start, so this is the work that start did.
- **The issue,** from GitHub: its body's length, the numbered steps in Do, and the distinct spec
  IDs it lists.

Every run used `claude-opus-5-5` at `high` effort. The prompts and the standards changed across
these days.

To make `runs.csv` again: `python3 turns.py ~/.local/share/software-factory/runs > runs.csv`. It
needs `gh` signed in.

## Results

The 20 runs, by the turns their first start took. Files and lines are the PR's first commit.

| Issue | First start | Resumes | Calls before first edit | Check runs | Files | Lines added | Body chars | Do steps | Spec items |
|---|---|---|---|---|---|---|---|---|---|
| sf #109 | 101, at the cap | | 47 | 2 | no PR | | 5,080 | 7 | 15 |
| sf #183 | 76 | 14 | 28 | 6 | 19 | 848 | 4,149 | 7 | 22 |
| sf #181 | 72 | | 22 | 8 | 18 | 1,121 | 3,111 | 6 | 11 |
| sf #200 | 69 | 13, 14 | 26 | 13 | 24 | 418 | 3,746 | 6 | 9 |
| sf #152 | 68 | 12 | 32 | 8 | 12 | 921 | 3,360 | 2 | 5 |
| sf #199 | 57 | 8, 5 | 21 | 11 | 16 | 599 | 2,396 | 4 | 6 |
| sf #198 | 55 | | 26 | 3 | 9 | 466 | 2,974 | 5 | 6 |
| sf #197 | 54 | 9 | 17 | 9 | 10 | 234 | 2,803 | 5 | 7 |
| sf #165 | 47 | | 16 | 7 | 12 | 460 | 3,220 | 4 | 8 |
| sf #180 | 44 | 11, 12 | 16 | 4 | 4 | 55 | 1,582 | 4 | 2 |
| sf #182 | 42 | | 19 | 4 | 15 | 283 | 2,943 | 6 | 10 |
| sf #184 | 37 | | 19 | 6 | 12 | 351 | 2,664 | 5 | 8 |
| dl #26 | 36 | | 11 | 4 | 10 | 1,170 | 4,445 | 7 | 19 |
| sf #179 | 32 | | 15 | 4 | 6 | 150 | 1,933 | 4 | 3 |
| dl #25 | 28 | | 7 | 3 | 17 | 1,324 | 3,125 | 7 | 9 |
| sf #208 | 26 | | 13 | 3 | 1 | 9 | 2,236 | 0 | 0 |
| dl #25 | 24 | | 7 | 4 | 19 | 1,339 | 3,125 | 7 | 9 |
| sf #161 | 19 | 6, 10 | 10 | 5 | 3 | 49 | 2,116 | 2 | 2 |
| sf #213 | 17 | | 7 | 2 | 10 | 23 | 1,595 | 0 | 2 |
| sf #145 | 12 | | 6 | 1 | 1 | 9 | 1,913 | 0 | 1 |

`sf` is software-factory and `dl` is dust-law. The two dl #25 rows are two runs on the same issue.

How well each measure tracks the first start's turns, as a correlation (r) and a straight-line
fit:

| Measure | 16 software-factory runs | All 19 runs with a PR |
|---|---|---|
| Calls before the first edit | r = 0.91, turns ≈ 2.5 × calls | |
| Lines added | r = 0.86, turns ≈ 27 + 0.05 × lines | r = 0.33 |
| Issue body length | r = 0.82, turns ≈ 0.02 × chars − 14 | r = 0.56 |
| Files changed | r = 0.79, turns ≈ 19 + 2.4 × files | r = 0.59 |
| Do steps | r = 0.75, turns ≈ 20 + 6.7 × steps | |
| Spec items | r = 0.73, turns ≈ 28 + 2.8 × items | |
| Check runs | r = 0.71, turns ≈ 20 + 4.4 × runs | |

## Findings

1. **The first start is the one that has to fit.** The cap applies to each start and each resume
   on its own. The 11 resumes took 5 to 14 turns each. The first starts that finished took 12 to
   76, with a median of 42. Four of the 19 took 68 to 76.
2. **Reading before the first edit tracks turns most closely.** It took 6 to 32 calls in the runs
   that finished, and 47 in #109. It can't be seen before a run, but it's what an issue that needs
   learning a library or reading many parts drives up.
3. **What can be seen while planning tracks turns too, on one codebase.** On software-factory, the
   issue's body length, its Do steps, its spec items and the files the work changes each track
   turns with r from 0.73 to 0.82.
4. **Lines changed track turns only on code with a lot around it.** On software-factory, lines
   added track turns well (r = 0.86). The dust-law runs wrote 1,170 to 1,339 lines of new code,
   with little existing code to read, in 24 to 36 turns. With them in, the correlation drops to
   0.33.
5. **#109 ran out partway.** It read for 47 calls before its first edit. About 15 of those read the
   Agent SDK's own code to work out `session_store` and `cli_path`, or tried things out in a
   scratch folder. Its edits went into the
   Dockerfile, two new scripts, `tools/run-sfe.sh`, `tools/test-in-sfe.sh`, CI, the git copies, the
   contract, the transcripts code and the tests. At the cap it had run the full tests twice, and
   hadn't started on the docs. Its body was the longest of the 20, with 7 Do steps and 15 spec
   items. It met all three of the signs below.

## Rough thresholds

These came out of the numbers above. They're a guess from a few runs on mostly one codebase, and
they assume the 100-turn cap, so `github.md` gives the signs in words and leaves them out.

- Aim for about 60 turns on the first start, which leaves room for a run that goes badly.
- Suggest a split when two or more of these hold:
  - more than about 12 files, or more than one layer, such as the image, the scripts, CI and the
    app's code
  - a body longer than about 3,500 characters, more than 5 Do steps, or more than about 10 spec
    items
  - a library or a system the implementer has to learn first, which can take 15 to 20 turns
    alone

The owner chose two signs, not three, since more, smaller issues are better than fewer, larger
ones.

## Limits

- 20 runs, 17 of them on one codebase, over five days. The prompts, the standards and the issues'
  style changed over that time.
- "Calls before the first edit" counts a shell command as an edit only when it matches a few
  patterns, such as `cat >` or `sed -i`. A run that writes files another way is counted as reading
  for longer.
- `turns.py` finds each run's PR by the run's branch, and takes the PR's first commit as the
  implementer's first start. A PR whose first commit was later rewritten would show the wrong
  files. None were checked by hand.
