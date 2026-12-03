# Factory runs retro: the runs of 2026-12-02 and 2026-12-03

2026-12-03. A record of a retro on the factory's runs, as they stood on this date. It isn't kept
up to date.

The owner went through the factory's runs from the first day and a half that many issues went
through it, in an interactive session. The retro looked at what the runs cost and how close they
came to the turn cap, how the implementer worked, what it decided on its own, how the acceptance
tests behaved, and what each reviewer found. Each section ends with what came of it. The issues
it opened are listed at the end.

## Takeaways

1. **The turn cap counts model replies, and `num_turns` doesn't.** `num_turns` in `agents.jsonl`
   roughly counts tool calls, and one reply can make several. No run came near the cap: the
   biggest first start took 72 replies.
2. **Spec items in the issue are the best sign of cost before a run.** Total cost tracks the
   implementer's first-start turns closely, and the reviews are about half of it. A second round
   adds about a fifth.
3. **The implementer decides about 4 or 5 open points per issue, and about half belong in a plan.**
   Edge cases, spec changes, test approach and new spec IDs are the planner's. Names and types can
   stay with the implementer.
4. **The acceptance tests worked as designed, and the implementer writes far fewer tests of its own
   when they exist.**
5. **The doc reviewer drives the fix rounds, mostly over code comments.** 31 of its 40 important
   findings in runs were about comments. Two kinds repeat: comments that state facts about other
   code, and test rule comments that name a spec item that doesn't hold the rule.
6. **The quality reviewer spends most of its effort checking suspicions that turn out false.** About
   a fifth of those were things `make check` or the doc check already settle, and nothing told it
   they had passed.
7. **A later round couldn't hand back a problem in the run's own earlier work.** It read as older
   than the change. A security gap merged that way.

## What was looked at

Every factory run on software-factory from midnight Eastern on 2026-12-02 to 15:00 UTC on
2026-12-03: 16 runs on 15 issues. They're #204, #281, #283 (twice), #285, #299, #300, #301, #302,
#303, #304, #305, #318, #319, #323 and #326. The first run on #283 hit the account's 5-hour usage
limit in its last resume, with three runs going at once, and ended with no PR. The sections on
decisions, tests and reviews also take in the run on #331, which finished later that day, and
leave out the first run on #283. The sections on reviews also take in 11 runs of the review
command on PRs written in sessions.

The sources are the run folders, on the machine that ran them: `agents.jsonl` for each agent
start's turns, cost and result, `reviews.jsonl` for each review, and the transcripts. GitHub gave
the issues, the PRs and their diffs. Every role ran on Opus 5.5.

Costs are what Claude Code reports at API prices, not what the subscription bills. The
implementer's `cost_usd` adds up over its resumes, so a start's cost is the difference from the one
before. Its `num_turns` doesn't add up.

## Turns and the cap

The implementer's turn cap is checked against model replies. The run on #109, from the day before,
was stopped with `error_max_turns` at exactly 100 replies. The `num_turns` that `agents.jsonl`
records roughly counts tool calls instead, and these runs often made several calls in one reply.
The run on #301 shows 124 `num_turns` in its first start, in 69 replies.

Measured in replies, the most any one start took:

| Issue | Build replies | Top reviewer start | Build $ | Round 1 $ (reviews + fixes) | Round 2 $ (reviews + fixes) | Total $ | Spec items | Words |
|---|---|---|---|---|---|---|---|---|
| #301 | 69 | 48 | 5.22 | 4.34 (4.01 + 0.33) | 1.67 (1.47 + 0.20) | 11.23 | 17 | 922 |
| #283 run 1 | 60 | 12 | 3.92 | 2.85 (1.81 + 1.04) | 2.18 (1.49 + 0.69) | 8.94 | 7 | 652 |
| #300 | 53 | 19 | 3.89 | 3.10 (1.94 + 1.16) | 1.81 (1.31 + 0.49) | 8.79 | 9 | 585 |
| #299 | 72 | 18 | 4.80 | 2.74 (2.18 + 0.56) | 0.97 (no fixes) | 8.51 | 16 | 780 |
| #285 | 48 | 13 | 2.61 | 2.38 (1.50 + 0.88) | 1.99 (1.23 + 0.76) | 6.98 | 8 | 504 |
| #318 | 48 | 18 | 2.51 | 2.61 (1.67 + 0.94) | 1.81 (1.62 + 0.18) | 6.93 | 10 | 769 |
| #283 run 2 | 43 | 18 | 2.40 | 2.36 (1.96 + 0.40) | 2.06 (1.61 + 0.45) | 6.81 | 7 | 652 |
| #304 | 63 | 23 | 4.11 | 2.37 (no fixes) | none | 6.48 | 4 | 781 |
| #303 | 47 | 23 | 2.50 | 1.98 (1.77 + 0.21) | 0.80 (no fixes) | 5.28 | 12 | 662 |
| #302 | 50 | 17 | 2.92 | 1.88 (1.62 + 0.25) | 0.43 (no fixes) | 5.23 | 11 | 876 |
| #326 | 48 | 17 | 2.47 | 1.81 (1.55 + 0.27) | 0.80 (no fixes) | 5.09 | 4 | 586 |
| #319 | 34 | 13 | 1.74 | 1.67 (1.49 + 0.18) | 0.75 (no fixes) | 4.15 | 10 | 724 |
| #323 | 29 | 19 | 1.09 | 1.67 (1.52 + 0.15) | 0.45 (no fixes) | 3.21 | 2 | 495 |
| #305 | 31 | 13 | 1.63 | 1.17 (1.02 + 0.15) | 0.37 (no fixes) | 3.18 | 3 | 329 |
| #281 | 12 | 11 | 0.83 | 1.11 (0.98 + 0.14) | 0.53 (no fixes) | 2.47 | 2 | 521 |
| #204 | 28 | 17 | 1.31 | 0.83 (no fixes) | none | 2.14 | 2 | 601 |

The build is the implementer's first start. A round is both reviews and the implementer's answer to
them. "No fixes" means the round's reviews had no important finding. The fix starts took at most 18
replies, and only one reviewer start, #301's quality reviewer in round 1, took more than 23.

### What tracks the build's replies

How closely each measure tracks the build's replies, as a correlation (r):

| Runs | Words in the issue | Spec items in the issue |
|---|---|---|
| These 15 runs with a PR | 0.66 | 0.74 |
| The 17 software-factory runs in `../implementer-turns/` | 0.84 | 0.77 |
| All 32 | 0.69 | 0.76 |

Which of the two leads changes from one set of runs to the next, so they're about as good as each
other. Tool calls before the first edit track `num_turns` at r = 0.92, as in the earlier study,
and files and lines changed at about 0.8. Those can't be known before a run.

Measured in replies, 650 words comes out at about 50, half the cap. The sizing rule in
`plugin/skills/standards/github.md` was fitted to `num_turns`, so it flags issues well short of the
cap. Eight of these issues were over its 650 words, and all finished well under the cap. The owner
kept the thresholds, since more, smaller issues are better than fewer, larger ones. The rule's Why
quoted counts from the earlier study, measured in `num_turns`. PR #330 rewrote it to give its
reasons in words.

`../implementer-turns/turns.py` takes a PR's first commit as the implementer's first start. With
acceptance tests, a PR's first commit is the tests, so the script needs to skip it.

## Cost

The 16 runs cost about $95. The review command's 11 runs cost about $18.

- **Cost tracks turns.** Total cost is about $0.30 plus 7 cents per first-start `num_turns`
  (r = 0.95).
- **Spec items are the best sign before a run** (r = 0.78 against total cost, against 0.58 for
  words). Total cost is about $2.60 plus 40 cents per spec item.
- **Three sizes show up.** Small, $2 to $3.50: 2 or 3 spec items, under about 150 lines. Medium, $4
  to $7: 4 to 12 spec items. Large, $8.50 to $11: work that adds a new role or tool, with 9 to 17
  spec items and 700 lines or more.
- **The build is 46% of the cost, round 1 37%, and round 2 17%.** Round 2 found something to fix in
  6 of the 14 runs that had one.
- **A second round's reviews cost about half of the first's,** $0.99 against $1.79 on average. Each
  reviewer starts from nothing in each round, but in round 2 it takes about half the replies, and
  reads about half as much from the cache. The cheapest reviewer start was $0.15.
- **The reviews never cost less than $0.83 for an issue,** so on a small issue they're most of the
  cost.

## How the implementer worked

- **Explore agents: never used.** The implementer could start them in each run, and the session
  listed them. It started none, in these runs or in any of the 22 runs since they were added. It
  searched with Grep and Read itself.
- **The task list: rarely used.** 3 of 16 runs used it: #299, #300 and #302, all large. Claude
  Code's reminders to use it were ignored, 11 times in #326 alone. The doc reviewer used it once
  in 41 starts, and the quality reviewer never. Skipping it didn't show as skipped steps: every
  run read each standards file it was meant to, and the three runs that changed a spec read
  `specs.md`.
- **Web tools: used only on Claude Code itself.** #301 fetched Claude Code's docs 5 times and
  searched once, #300 searched once, and #305 fetched once.
- **Reading with the Read tool works.** PR #238 had the implementer read the standards with the Read
  tool, one file per call, after batches read with `cat` came back cut off past about 30KB. Every
  run did. Only 4 outputs in 16 runs were cut off: 2 large web pages in #301 and 2 broad Grep
  searches. It still reads code files several at a time with `cat`, about 30 times in all, and
  none of those was cut off.
- **Structured output never failed.** Every agent start that finished made one structured output
  call, and none came back as an error.
- **`make check`: run every time.** The implementer ran it in all 39 of its starts, and its last
  run passed each time. Nothing in the workflow confirms that. The workflow's git turns hooks off,
  so lefthook never runs on a run's commits, and the workflow runs `make check` only when it
  admits a run.

## The implementer's decisions on open points

The implementer hands back a `decisions` list with each result. Each one quotes what the issue or
the docs say, says what they leave open, and gives the choice with its reason. The 16 issues, with
#331 and without the first run on #283, have 71, about 4 or 5 per issue. Almost all were made in
the build. The fix starts added 5.

| Kind | Count | Example |
|---|---|---|
| Edge cases and failures the issue didn't cover | 19 | #300: what the issue tool does when `gh` fails for a reason other than a missing issue |
| How to build it: names, types, where code goes | 17 | #300: naming the MCP server `workflow` and the tool `read_issue` |
| Spec and doc upkeep | 17 | #302: which lines in the reviewers' prompts "say the same" and need the same change |
| Output wording and layout | 6 | #299: the heading and order of a new list in the PR comment |
| How to test a criterion | 6 | #323: no acceptance tests were given, so it wrote its own |
| Left for the owner or a later issue | 4 | #302: whether a reviewer should see a finding the fact checker dropped |
| A security mechanism | 1 | #301: how to keep a role from reading Claude's token |
| Nothing open, listed for the record | 1 | #302: a code comment now gives the owner's reason |

Nearly all make sense. They follow patterns already in the code, name the other option, and say
when something wasn't checked. Flagging works: the question #302 left for the owner became #326.

The open points come from a few gaps that repeat in how issues are written:

- **Only the main path is covered.** A new input format doesn't say what's refused (#285, #304). A
  new call to an outside service doesn't say what happens when it fails (#300, #331). A rule about
  "the implementer's result" doesn't say which round's result counts (#319). When two conditions
  hold, nothing says which wins (#331).
- **A Do step points loosely at a place,** such as "each reviewer's prompt that says the same"
  (#302), so the implementer has to find every copy.
- **"Find a way"** hands the implementer a design choice (#301).
- **A criterion has no way to test it** (#204, #323).

### What the planner could take on

The planner could settle in its plan, before any code exists: the edge cases and failures, the spec
changes with every copy they touch, how each criterion is tested, any "find a way" mechanism, and
new spec IDs. Those are about half the decisions, and they change what the system does. The
build decisions, such as names, types and where code goes, are better left to the implementer,
since the planner would be guessing before it sees the code. Output wording is worth fixing in a
plan only where the owner would care how it reads.

New spec IDs need planning when issues run side by side. #318 and #319 ran at the same time and each
added an FR-119. #318's had to be renumbered to FR-121 when main was merged in.

### Four decisions bigger than the implementer should make alone

- **#301, a security change for every role: the owner's.** The issue asked to keep the fact checker
  from calling Claude. The implementer made the Claude Code program in the image unreadable, so no
  role's shell can read its token. That covers every role, not only the fact checker, and its
  container test hadn't run when the run ended. Later runs showed Claude Code still starts.
- **#318 and #319, two FR-119s: the planner's.** Adding the requirement was fine, since it held a
  decision the owner had made. The clash came from two runs each taking the next free ID.
- **#326, narrowing TR-20: the planner's.** The issue's own acceptance test called for it.
- **#331, which refusal wins when two settings are both bad: the planner's.** A small choice with a
  clear reason.

None of the four reached the owner during the runs. They were in each PR's list of decisions. This
section went to the session designing the planner (#320).

## Acceptance tests and other tests

Seven issues had acceptance tests: #301, #302, #303, #304, #318, #319 and #326, with 19 tests in 8
files. They behaved as designed:

- All failed before the work, and all passed after the implementer's first start, so no round had
  to hand one back.
- The implementer never tried to change one. It ran them itself with `make test FILE=` in 6 of the
  7 runs.
- In #318, the implementer listed one as wrong. Its behavior was right, but it cited older items,
  since it was written before the change added the FR it checks. It cites that FR on main now.

The path where a failing acceptance test goes back to the implementer after a round wasn't used.
The workflow runs the acceptance tests right after each implementer result, but hands a failing one
back only after the round's reviews end (FR-70).

Two slips were the planning session's: one of #304's acceptance tests cites "the issue's acceptance
criteria" in place of a spec ID, and the acceptance branches of the merged issues weren't deleted.

With acceptance tests, the implementer writes far fewer tests of its own:

| Runs | Implementer's own tests | Per run | Per 100 lines of new code |
|---|---|---|---|
| 7 with acceptance tests | 10 | 0 to 3 | about 1 |
| 6 code runs without | 54 | 1 to 19 | about 4 |

Counting the acceptance tests, the runs that had them come to about 3 tests per 100 lines. The
implementer's tests in those runs cover what an outside test can't easily reach, such as #302's test
that a finding left open isn't checked again in a later round. None repeat an acceptance test. The
runs with acceptance tests were mostly one series of issues, the fact checker's, so this isn't a
controlled comparison. The owner chose not to tell the implementer to write fewer tests, since under
the planner every run will have acceptance tests.

Every test the implementer wrote names a spec ID or a `Bug:` line. On main, 70 of 383 tests named
neither, nearly all from the factory's first build, before `tests.md` asked for one. Most of them
still check a rule a spec item holds, such as FR-3. #335 named the rule in each or deleted the test,
and main has none left that name no rule. The test suite takes about 50 seconds, so thin tests cost
little to keep, and the owner chose not to prune the rest.

## The quality reviewer

Across 43 reviews, runs and the review command together, it reported 47 findings, of which 6 were
important, and dropped 230 candidates, 221 of them as false claims.

| Kind | Count | Example |
|---|---|---|
| Edge cases the code accepts, outside normal use (NF1) | 13 | #285: an eval case can set an earlier finding no run could produce |
| Text agents read is unclear or contradicts other text (N3) | 6 | #326: the reason given for a drop is false in one of its two cases |
| A test names no rule, or the wrong one (N5) | 6 | #283: a test names TD-46, which doesn't cover what it checks |
| Cleaner code (N1) | 5 | #318: a list nothing reads any more |
| Security (F4, NF4) | 4 | #301: the fact checker could read GitHub with `curl` |
| Needs an outside fact (V1) | 4 | #301: will Claude Code still start once its program is unreadable? |
| Other (F1, F2, N4, NF2, NF3) | 9 | #302: a finding the fact checker dropped is hidden from the reviewer in later rounds |

The important ones were #283's eval counts (in both runs), #294's prompt naming a field its schema
lacks, #301's two holes in the fact checker's access, and #302's dropped finding that a reviewer
never saw, which became #326.

About 43 of the 230 dropped candidates were things `make check` or the doc check settle: a rename
that could break a caller, an import cycle, a view file that might not match its prompt, a spec ID
that might not exist. The reviewer's prompt tells it not to run `make check`, and nothing tells it
the checks passed.

Of its 4 V1s, none came from a run with the fact checker. With it, two would likely have been
settled, from Claude Code's docs and from a web search the fact checker can run. One needed an image
build, and later runs showed the answer. One needed a call to Claude. A tool that let the fact
checker call Haiku with limits would be possible, since the Agent SDK can fix the model, cap the
turns and cap the cost, but it couldn't have settled that one, which was about a Sonnet judge's
behavior. The owner chose not to pursue it.

Its findings repeat in three kinds that could be caught before a review: edge cases the code
accepts, which the planner can list; a changed rule left different somewhere else, such as a prompt
naming a field its schema lacks; and test rule comments. Only 5 clean-code notes came up, all fixed,
since its prompt looks for problems, not code quality.

## The doc reviewer

Across 43 reviews it reported 114 findings, of which 67 were important, and dropped 73 candidates.
69 findings came from runs and 45 from the review command, mostly on spec PRs written in sessions.

| Kind | Count | Example |
|---|---|---|
| Code comments (F9, N7, F11) | 57 | #300: a comment says "any one aborts the role's job", which describes code in another file |
| Specs don't line up (F8) | 17 | #319: FR-104 restates four other requirements' conditions instead of citing them |
| Spec items unclear, or something settled is missing (F7, F6, F10) | 16 | #295: FR-113 doesn't say how a finding the fact checker marks counts |
| Docs break a standard, but nothing changes (N6) | 11 | a README restates a spec item without citing it |
| A rule nothing settles (V2) | 9 | #331: which of two Whys about watching runs is true |
| Needs an outside fact (V1) | 4 | #301: does Claude Code pass its token to the shells it starts? |

In runs, 31 of its 40 important findings were about comments. Of the 14 runs whose round 1 had an
important finding from either reviewer, 5 had only comment findings, so their second round was for
comments alone. The comment findings fall into three kinds:

1. **A comment states a fact about other code,** about 18. `code-comments.md` rules these out, and
   the implementer reads it in every run.
2. **A test's rule comment names a spec item that doesn't hold what the test checks,** about 19,
   plus 6 from the quality reviewer. When no item covers a test's rule, the implementer names a
   nearby one. Even the acceptance tests for #318 did, since the FR they checked didn't exist yet.
3. **A comment repeats the code or the name,** about 7.

Few of these could go to a check, since each is a judgment. Of its 4 V1s, the fact checker would
likely settle 3: one needs an issue comment the issue tool can read, one the fact checker's own
shell environment, and one Claude Code's docs. The fourth is the quality reviewer's question about
the judge.

What could catch them before a review: the implementer checking each comment it adds before it hands
back its result, the planner naming the spec item each behavior is checked against, and the planner
listing every item a spec change touches. The eval runner couldn't run the implementer, so a fix to
its behavior couldn't be checked, and #352 adds implementer role runs for that.

## Labels the reviewers used unevenly

The same mistake, a test's rule comment naming a spec item that doesn't hold what the test checks,
came up 17 times. The doc reviewer made it F9 seven times and N7 six times, and the quality reviewer
made it N5 four times. The same comment in #270 was an important F9 to one reviewer and an N5 nit
to the other. `tests.md` already says such a comment is fixed wherever it's found, since a reader
trusts it. The owner chose to make it always F9, the doc reviewer's to judge, with the quality
reviewer keeping N5 for a test that names no rule. Each reviewer's prompt sets its scope through
its list of labels, and that stays.

## Notes

The two reviewers raised 68 notes: 64 nits and 4 pre-existing findings. A nit reaches the
implementer only when its round also has an important finding, which is luck, so each label was
judged on its own.

| Label | Count | Outcome |
|---|---|---|
| N7, a comment breaks a standard but misleads no one | 17 | Its near misses are covered by #364 |
| NF1, wrong behavior outside normal use | 13 | Mostly rightly notes. Two were normal use by the rubric's own words, a plausible slip by the app's own agents: #300's `7.0` input aborting a run (fixed), and #294's schema still taking F11 in the wrong list (an eval case watches it). One-off, no change |
| N6, a doc breaks a standard but nothing changes | 11 | 7 came from review-command runs on session-written specs. One was misjudged: #295's stale Why on TD-34 is the rubric's own F9 example. No change |
| N5, a test names no rule | 6 | Covered by #351 and #349 |
| N3, unclear text agents read | 6 | The labels fit. Five are fixed. Still open: the doc reviewer's prompt says a V1 finding gives its reason to doubt the item, but no V1 field has a place for it. Noted only |
| N1, N4, NF2, NF3, NF4 | 11 | Rightly notes. The merge permission `Bash(gh pr merge:*)` would allow `--admin`, but GitHub's rules block that bypass |
| Pre-existing | 4 | One was a real gap. See the next section |

The two eval tool problems in #283, a crashed run reading as a full pass and two eval cases with one
name losing a run, were notes outside normal use. The rubric already counts a crashed run as a
failure the code is meant to handle, so the reviewer read it narrowly. The owner chose no change for
one case.

## A later round couldn't hand back the run's own earlier work

In round 2 of #301, the quality reviewer found that the fact checker's web fetch deny list misses
hosts that serve the project's code. #301 had written that list in round 1. The finding was marked
pre-existing, so the implementer never got it, and it merged. #299 dropped a note the same way. Three
rules combine to do this: a later round reviews only the implementer's latest fixes (TR-4), the
review copy has no history (TD-28), and the rubric marks a problem by whether "the change" caused
it.

The owner chose to keep later rounds reviewing only the latest fixes, and to count a problem in any
of the run's work as caused by the change. Having round 2 review the whole run again would catch
more, at about the cost of round 1. #357 makes the change. The deny list gap itself is part of #325.

## What came of it

| Issue or PR | What it does |
|---|---|
| PR #330 | The issue size rule in `github.md` gives its reasons in words, with no counts |
| #335 | Each older test names its rule, or is deleted |
| #349 | The workflow runs `make check`, the acceptance tests and the doc check after each implementer result. A failure goes back to the implementer before any review, for two tries, then the run ends |
| #350 | Each reviewer in a run is told the checks passed, and not to raise what they settle |
| #351 | A script ships with the standards and finds each Python or TypeScript test that names no rule. In this repo, its ignore list covers only the eval cases |
| #352 | An eval case can run the implementer, and its judges see its result and its diff |
| #353 | The implementer checks its comments and its tests' rule comments before handing back, with an eval case for both |
| #357 | A problem a later round finds in the run's earlier work counts as caused by the change |
| #364 | A wrong rule comment is always F9. The quality reviewer leaves near misses to the doc reviewer. `doc-review-comment-mismatch` gets a grader for it and becomes core |

Looked at and left as they are: the issue size thresholds, a "write fewer tests" rule, pruning thin
tests, letting the fact checker call Haiku, the eval tool edge cases, and the misjudged NF1, N6 and
N3 notes.

## Limits

- 16 runs on one codebase over a day and a half, most of them from one series of issues. The
  prompts and standards changed during that time.
- The correlations are over 15 runs, with 32 for the combined ones.
- The kinds of decisions, findings and comments were sorted by reading them, and some counts come
  from keyword sorts checked by hand. They're about right, not exact.
- The scripts for the turns and cost tables were lost in a power outage during the session.
  `scripts/rounds.py` was written again afterward, and reproduces the table to within a cent.

## Files

Scripts, each run with Python 3 from the repo root:

- `scripts/rounds.py <runs folder> <first> <last>`: each run's build and rounds, with model replies
  and cost. Writes JSON to standard output.
- `scripts/findings.py <runs folder> <first> <last> <out folder>`: the reviewers' findings and
  dropped candidates, and the implementer's decisions.
- `scripts/tools.py <runs folder> <first> <last>`: each role's tool calls, cut-off outputs and shell
  reads.
- `scripts/tests.py`: the tests each PR added, with the acceptance tests counted apart. Needs `gh`.
- `scripts/norule.py <git ref>`: each test in the repo's Python test files that names no spec ID or
  bug.

The window used was `20261202T05` to `20261203T16`. Data, as the scripts wrote it:

- `data/rounds.json`: replies and cost by build and round, for the 16 runs and #331.
- `data/qr_findings.json`, `data/qr_dropped.json`, `data/dr_findings.json`, `data/dr_dropped.json`:
  each reviewer's findings and dropped candidates.
- `data/notes_findings.json`: the 68 notes, with whether each reached the implementer.
- `data/final_decisions.json`: the 71 decisions, without the first run on #283.
- `data/tools.json`, `data/tests.json`, `data/norule.json`: tool calls, tests per PR, and the
  tests on main that named no rule before #335.
