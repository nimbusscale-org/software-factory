# Spec review: checked findings

The seven agents' 100 findings, checked against the specs at main `008f3b7` and against the code.
Finding refs are `<agent>#<number>`, such as `a4#8` for finding 8 in `findings/a4-technical-4.md`.

## Where it stands

- 100 findings.
- 5 dropped, because they flag spec changes that an active blueprint already plans (list at the end).
- About 20 are duplicates. The same problem was often found by two or three agents.
- About 8 are weak: real but small, or a close call. Each is marked **weak** below.
- The rest are real. They're grouped into 15 topics below, in the order I'd suggest going through
  them with Joe: the ones that would change what gets built come first.

Code claims I checked by hand, and found true: `RunRefusedError` leaves the board alone, the
10-minute limit, the comment naming the run branch, the run folder made `--mode 700` under FR-39,
the review comment naming the commit, factory version and reviewers, roles getting empty GitHub
tokens, the plugin script needing Python 3.10, every role getting the whole standards skill,
`REVIEW_ENDING_ERRORS`, the reviewers running at the same time under TD-22, the leftover commit's
own message, the board code setting repo labels, the init script refusing an empty repo, and the
README's stale "one quality review".

## Changes after the second check

Two agents then checked every ref against the specs and the code: `verified-v1-topics-1-7.md` and
`verified-v2-topics-8-15.md`. Of 102 refs, 95 hold, 7 partly hold, and none fail. These changes to
the verdicts below come from them, and win over the text below where they differ.

- **Topic 1:** if TR-15 takes TR-29's shape, it needs one exception. When GitHub's reply to the
  review command posting its own comment doesn't fit, the review isn't ended. The code prints the
  comment instead (`review.py:139`).
- **Topic 6:** a5#1 and a5#3 are rewrites of TD-9 and TD-14, not new items. a3#11 is a missing code
  standard, not behavior the owner sees. a2#2 isn't F10, since the fact is in FR-39's accepted gap.
  Its real problem is that a test and a code comment cite FR-39 for a rule FR-39's text doesn't
  state.
- **Topic 7:** the merge of a3#4 hid a second choice in AD-11's Why: "one review process, not one
  tuned to each project". Its only reason restates the choice, so it needs its own line and a
  reason from Joe. TD-21's "very sparingly" versus "never" is weak.
- **Topic 8:** seven refusals say "say why", not eight. a1#2 also raises a separate point: no item
  says where a refusal's reason goes.
- **Topic 9:** TR-28 is a requirement, so the "carried out in one place" test doesn't apply to it
  (a7#9). TD-6 may be a real choice, since the implementer can read the issue number from the run
  branch's name (a5#14).
- **Topic 11:** TR-10's reason is already in TR-21's Why, and FR-9's fix is a cut. Neither needs a
  reason from Joe.
- **Topic 12:** TR-12 is real, not weak. `reviewing.md` covers only checks of docs. Running
  `make check` is only in the implementer's prompt. TD-12 should keep FR-18 and add FR-63 and FR-76,
  since the declined list matches findings by ID (a4#12).
- **Topic 15:** add a7#13's point that the "Project contract" term is used by no item.
- **Dropped:** a5#16 comes back. The blueprint never names TD-4, so the planned-change rule doesn't
  cover it. It's a question for Joe: does FR-74's list come from the implementer's last result, or
  is it kept from every result?

## Topics, in review order

### 1. The review command is left out of many rules written for a run

Refs: a2#1, a3#9, a4#3, a5#2, a7#1. Five agents found parts of it. Real (F7).

The review command uses roles, git, GitHub, turn caps, settings, an SFE and a run folder. Most rules
only say what a run does. The code already does the same for both. Items: FR-6, FR-7, FR-26, FR-39,
FR-40, FR-44, FR-45, FR-46, AD-12, TR-2, TR-15, TR-18. TR-29 shows the shape that covers both: "end
the run, or the review command's review, that the role is part of."

Question for Joe: rewrite them all in TR-29's shape? Some may need new IDs, since their meaning
widens.

### 2. TR-24 and TR-27 are one rule

Refs: a4#8, a5#5, a7#2. Three agents found it. Real (F8).

Both say a project setup failure in a review copy ends the work. TR-24 says "a review copy", but
only the quality reviewer's copy runs the setup (TR-23). The code meets both on one line. Fix: one
item, in TR-29's shape, naming the quality reviewer's review copy. Folds into topic 1.

### 3. Nothing says when a run "starts", or what a refused run does

Ref: a1#1. Real (F7), and a question for Joe.

FR-36 refuses a run that already has a copy of the repo, so "start" isn't a clear point. Nothing
says whether a refused run "ends without opening a PR". If it does, FR-13, FR-14 and FR-34 send it
to Needs attention. The code leaves the board alone (`RunRefusedError`). The testing-a-run
blueprint says it goes to Needs attention.

Question for Joe: when a run is refused, should the issue and the board stay as they were?

### 4. The terms for the marks don't match the rubric

Refs: a6#2, a7#4. Real (F7).

"Nit" leaves out a minor problem the work makes worse or exposes again, so that finding fits no
mark. "Pre-existing finding" includes minor older problems, which the rubric drops. No requirement
says which mark a finding gets, so the terms are the rule. Fix: either fix the two terms, or write
the marking rule in an FR next to FR-27 and have the terms cite it.

### 5. What the roles may read is out of step with what they get

Refs: a4#1, a4#2, a6#1. Real (F7).

- TR-21 and TR-22 allow "the factory's doc standards". By its term, that's only the rules for docs.
  But the reviewers need the rubric, and the implementer and quality reviewer need the test
  standards. The code gives every role the whole skill.
- TR-22 doesn't allow the failing acceptance test output that FR-70 gives the implementer.

Fix: a term for the whole set, such as "factory standards", used in TR-21, TR-22, AD-12, AD-13,
AD-14 and the Factory plugin term. Add FR-70's output to TR-22's list.

### 6. Behavior the owner sees, written only in the code or outside the specs

Real (F10). Each needs a new item.

- The 10-minute limit on project setup and project checks (a1#4, a7#14).
- Only the owner can read a run folder. Today it's only in FR-39's accepted gap (a2#2).
- The issue's comment names the run branch (a1#8).
- The review command's comment names the commit it reviewed, the factory version and the run
  folder (a2#7).
- Both PR comments name every reviewer, so one that found nothing still shows it ran (a2#8).
- The init script refuses a repo with no commits (a7#15).
- Plugin scripts run on Python 3.10 or newer, with only the standard library (a3#11). A CS.
- TD-9 doesn't cover the commit of changes left when a run ends without a result (a5#1).
- TD-14 doesn't say the board code also sets each linked repo's labels (a5#3).

### 7. Items that state two facts, or two items that state one

Real (F8), unless marked weak.

- AD-4: "Python, with strict type checking" is two choices. It's the standard's own example shape
  (a3#2).
- AD-11 and AD-15 both decide that reviewers label findings with a rubric (a3#4, a7#5).
- AD-3's first sentence repeats AD-2 (a3#1).
- TD-22's line repeats TR-21. Its real choice, running the reviewers at the same time, is only in
  its Why (a4#4, a7#7).
- TD-2: a repo with no history, and the diff left uncommitted, are two choices (a4#9).
- TD-14: own code instead of Pulumi, and the check mode, are two choices with two reasons (a5#4).
- TD-21: a new branch per PR, and adding commits to the open PR, are two choices. The Why says
  force pushes are used "very sparingly", but the line says "never" (a5#7).
- FR-5 and FR-26 both refuse a project's rounds setting of 0 (a1#3).
- FR-54 lists FR-35, FR-36 and FR-37 instead of citing the set they belong to (a2#3, a7#3). The
  missing FR-65 is planned in the testing-a-run blueprint, so only the list-versus-set part counts.
- TR-6 follows from TR-21, since a resumed session would hold context TR-21 doesn't allow (a4#7).
  **Weak:** it depends on reading TR-21 as covering a session's context.
- CS-8 explains how TD-1 works instead of naming result schemas (a3#12). **Weak.**
- FR-28 and FR-29 each state the same condition, one turned around (a1#7). **Weak:** that's the
  normal way to write two branches in GEARS.

### 8. When is a second verb a second behavior?

Refs: a1#2, a2#9, a2#10. A question about the standards, not just the specs.

- Eight refusals say "refuse to start the run, and say why".
- FR-57 says "list each part ... and change nothing".
- Five items each "post a comment on the PR that lists ...", which reads as five comments.

The GEARS rule says one behavior per requirement. The standards don't say when a second verb is
part of the behavior and when it's a second one. Two agents raised this in their notes too.

### 9. Items that are the wrong kind, or belong somewhere other than the spec

Real (N6), unless marked weak.

- AD-8, AD-11 and AD-15 don't shape most of the system, so they're TDs (a3#3, a3#8, a7#6). AD-8
  meets no requirement, so it has no clean home.
- CS-7 is only an exception to the other code standards (a3#10, a7#8). Its Why covers only the
  Python-version rules.
- CS-9 ("a role gets only the tools its task needs") is a decision about roles, not a code standard
  (a3#13, a7#8). The standards' own worked example sorts it as a TD.
- Decisions carried out in one place in the code, whose home is now a comment there: TD-1 and TD-11
  (`role_options`), TD-13 (the Dockerfile), TD-15 and TD-16 (the `WORKFLOW` text), TD-21 (the init
  script's PR function), TR-28 (the doc reviewer's permission rules) (a5#8, a5#9, a5#11, a5#13,
  a7#9).
- TD-6 has no other option, since TR-22 never gives the implementer the issue number (a5#14).
- TR-16 and TR-19 are about branches the owner sees on GitHub, so they may be FRs (a7#10).
- TR-19 deletes a local run branch that TR-8 already removed with the working copy (a4#6).

### 10. History and plans in a Why

Real (N6).

- AD-4's Why: "Static typing was what drew the owner to TypeScript" (a3#2).
- AD-8's Why: "made to work before it's made cheaper" is a plan (a3#8).
- AD-11: "started from road-trip-agent's reviewer" (a3#3, a6#17).
- TD-13's Why: "lets the factory be used on both sooner" and "will later let each project build its
  own SFE image" (a5#12).
- TD-16's Why ends with a record of a test: "the issue lands in Backlog" (a5#10).
- FR-44's and TR-28's Whys state a fact about the rest of the docs today (a2#12, a4#11).
- FR-58's Why names `main` and its protection, but the item covers any repo (a2#13). Question for
  Joe: is the PR there only because the default branch is protected?

### 11. Whys with a part missing

Each needs a reason only Joe can give. Real (N6).

- AD-1: says why not a shell script, not why the Agent SDK (a3#5).
- AD-7's accepted gap: doesn't say why starting runs by hand makes the token gap OK (a3#7).
- TD-20: gives a reason for leaving out the issue types, not the board's settings (a5#15).
- TD-21: no reason for adding commits to the open PR (a5#7).
- TR-10: doesn't say why the decline reason is left out. TR-21's Why already gives it (a4#10).
- FR-9's Why holds guidance on judging a finding, not a reason (a1#9).

### 12. Wording that could be built two ways

Real (F7), unless marked weak.

- AD-7: "access to GitHub" doesn't say whether a role's web fetch of github.com counts (a3#6).
- FR-19: "each disagreement ... the run left in place" reads as every one in the repo (a2#6).
- FR-51: "has set up" reads as "has run", but issues are only added once the init PR merges (a2#4).
- TD-12 cites FR-18, but FR-63 and FR-76 are the ones that need a finding's ID (a4#12). N6.
- FR-55 is a bare ban (a2#11). N6.
- TR-12: "check its own change" doesn't say what a check is (a4#5). **Weak:** `reviewing.md`
  defines it.

### 13. Names and terms

Mostly N6. Cheap to fix in one pass.

- "Owner" used for the organization that owns the board, in TD-14 and TD-20 (a6#3).
- The "Factory version" term holds the rule that it's named for a commit (a6#4).
- The "Role" term copies AD-3's "that the workflow starts" (a6#5). The "SFE" term says more than its
  main job (a6#6). **Both weak.**
- "Session", "Run branch" and "Working copy" are used in the functional spec but defined only in
  the technical spec (a6#7, a6#8).
- "Run", "project", "workflow" and "reviewer" used with other meanings (a6#9).
- The run's own command has no name. "The command" also means a shell command (a6#10).
- "Label" means both a GitHub issue label and a finding label (a6#11).
- "Mark" in TR-10 and TR-20 isn't one of FR-27's marks (a6#12).
- "Round" says one review, while each reviewer has its own (a6#13). **Weak.**
- "The issue's PR" in FR-28 and FR-76, where an issue can have several runs (a6#14).
- No terms for spec, blueprint and docs. Question for Joe: do "the docs" include code comments?
  (a6#15)
- "Candidate" has no term, though AD-11 and TR-23 use it (a6#16).
- "Dust Law" and "road-trip-agent" have no term (a6#17).
- "GitHub Free" is a fact written in four places, with no item of its own (a5#6, a2#5). Related:
  the choices that the board belongs to an organization, and one board serves every project, are
  only in the notes (a7#18).

### 14. Section layout

Real (N6). Moving an item keeps its ID.

- Functional spec: FR-5 and FR-26 belong with the other refusals in F-SEC-2. FR-42 belongs with the
  PR's description in F-SEC-5. FR-43 belongs next to FR-14 in F-SEC-4 (a7#11).
- Technical spec: a section for the working copy and run branch (TR-8, TR-16, TR-18, TR-19, TD-7,
  TD-8, TD-9). And one for the init script (TD-20, TD-21, maybe TD-15 to TD-19) (a7#12).

### 15. Copies outside the specs

- `project-contract.md` restates FR-36, FR-37, FR-38 and TR-24, with FR-38's Why word for word
  (a7#13). The standards don't say whether the contract is a home of its own.
- The README says the review command "runs one quality review". It runs every reviewer. Stale
  (a7#16).
- `board/manual-settings.md` restates TD-15's Why (a7#16).
- The built phases of running-on-a-project and testing-a-run still copy what's now in the specs
  (a7#20). The standards don't cover a blueprint that's partly built.

## Dropped

Each of these flags a spec change that an active blueprint already plans and names by ID. The doc
reviewer's prompt says that's a planned change, not a problem. The agents didn't see that rule,
since it's only in the prompt.

- a1#5: FR-24 doesn't keep the rounds going on a failing acceptance test. Planned in testing-a-run.
- a1#6: FR-28 shows the PR as ready when an acceptance test fails. Planned in testing-a-run.
- a7#17: the same two, together.
- a7#19: the notes' quality reviewer skip disagrees with FR-61. The notes name FR-61 as the item
  it changes.
- a5#16: TD-4 doesn't list FR-74. The blueprint plans FR-74 as a new field of the implementer's
  result, though it doesn't name TD-4.

## What this run teaches about the doc curator

1. **The rule on planned changes is in the wrong place.** It's only in the doc reviewer's prompt,
   so any other user of the standards gets it wrong. It belongs in the standards.
2. **Split by pattern, not by section.** The best finds crossed section lines: TR-24 and TR-27
   (three agents), and the review command's gaps (five agents). A curator should look for pairs by
   shared action ("end the run", "refuse to start"), shared trigger and lists of IDs.
3. **The check script needs a whole-doc mode.** Its history and copy checks only look at lines a
   change added, so it found nothing here. One agent wrote its own copy finder. A mode like
   `--uncited` would fix it.
4. **A curator has to read the code.** Many findings came from the code: user-visible behavior
   with no item, a test that cites an ID for something the item doesn't say, and decisions now
   carried out in one place.
5. **The standards have gaps that a whole-doc review hits:** when a second verb is a second
   behavior, partly built blueprints, whether `project-contract.md` is a home of its own, whether a
   rule in an accepted gap counts, and whether an item that changes kind (AD to TD) keeps its ID.
6. **Questions for the owner need their own list.** Many fixes wait on a reason or a choice only Joe
   can give. The rubric has no label for an open decision in a whole-doc review.
