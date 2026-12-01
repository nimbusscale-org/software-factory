# Findings: functional spec, F-SEC-2, F-SEC-3 and F-SEC-4

Agent `a1-functional-2-4`. Scope: FR-1, FR-2, FR-35, FR-36, FR-37, FR-38, FR-65, FR-66, FR-67
(F-SEC-2); FR-3, FR-32, FR-5, FR-26, FR-6, FR-7, FR-8, FR-61, FR-27, FR-71, FR-23, FR-9, FR-68,
FR-69, FR-70, FR-24, FR-10 (F-SEC-3); FR-11, FR-28, FR-29, FR-76, FR-13, FR-14, FR-34 (F-SEC-4).
33 items.

All of these are older problems, since nothing changed. The doc check script
(`check_docs.py docs main`, and with `--uncited`) printed nothing.

## Findings

### 1. Nothing says when a run "starts", so a builder can't tell what a refused run does

- **Where:** FR-11, FR-2, FR-67 (each triggered "When a run starts"), against the refusals FR-35,
  FR-36, FR-37, FR-38, FR-65, FR-66. It also reaches FR-13, FR-14, FR-34 ("When a run ends without
  opening a PR") and FR-44 outside my scope.
- **Label:** F7
- **Check:** "Each requirement can be tested from its own text and the Terms." The rule behind it
  is in `project-docs.md`, "How to write any doc": each item has to "say exactly what it means".
- **What's wrong:** FR-36 says "When the project setup fails before the run makes any change, the
  implementation loop shall refuse to start the run". So the run already exists, and has a copy of
  the repo, before it "starts". The Terms only say a run goes "from its start to its end". Nothing
  says where the start is. So the spec can't answer these questions about a refused run:
  - Does FR-11 already show the issue on the board as being worked on?
  - Is a refused run one that "ends without opening a PR"? If it is, FR-13 moves the issue to
    Needs attention, FR-14 posts a comment and FR-34 pushes a branch.

  Two readers have already read it in two ways. `docs/blueprints/testing-a-run.md` line 125 and
  line 194 say a refused run sends "the issue to Needs attention, as for any run that ends without
  a PR". The code does the opposite. `RunRefusedError` in `src/software_factory/loop/run.py` says
  "The run didn't start, so the issue and its board are as they were". And
  `docs/blueprints/running-on-a-project.md` line 157 says "What the board shows for a refused run
  is outside this blueprint". So nothing in the docs settles it.
- **Suggested rewrite:** first ask Joe one question: when a run is refused, should the issue and
  the board stay as they were, or should the issue go to Needs attention with a comment? Then
  write the answer as its own item in F-SEC-2. If the answer is what the code does:

  > **FR-new.** When the implementation loop refuses to start a run, the implementation loop shall
  > leave the issue and the board as they were.

  Then make "start" exact, so FR-11, FR-2 and FR-67 fire after every refusal check. One way is a
  term for whoever owns F-SEC-1: "Run start. The point in a run after no item in F-SEC-2 refuses
  it." Another way is to change each trigger, such as FR-11: "When no item in F-SEC-2 refuses a
  run, the implementation loop shall show on the board that the issue is being worked on."
- **Why the rewrite fixes it:** a builder then knows, from the spec alone, what the board and the
  issue show for a refused run. It also knows that FR-13, FR-14 and FR-34 don't apply to one. The
  testing-a-run blueprint's reading would then plainly disagree with the spec, so its task would
  fix it.

### 2. "And say why" is one rule written in eight items, as a second behavior in each

- **Where:** FR-5, FR-26, FR-35, FR-36, FR-37, FR-38, FR-65 ("refuse to start the run, and say
  why"), and FR-66 ("and say which file").
- **Label:** F8
- **Check:** "One item for each fact" (`specs.md`, "One item for each fact"). Also "Each item
  follows the rules for its kind of doc": `specs.md`, "Requirements: GEARS", says "One behavior per
  requirement". Each of these items has one "shall" but two behaviors: refuse, and say why.
- **What's wrong:** the rule "a refusal tells the owner why" is the same fact in all eight items.
  A real change, such as "also post the refusal's reason on the issue", or "say it in the
  command's output", would have to be made in all eight. The items also don't say where the reason
  goes. The code prints it as the command's exit message (`sys.exit` in
  `src/software_factory/loop/command.py`).
- **Suggested rewrite:** end each of the eight items at "shall refuse to start the run." Add one
  item to F-SEC-2:

  > **FR-new.** When the implementation loop refuses to start a run, the implementation loop shall
  > say why.

  Keep FR-66's extra detail as its own item, since it changes for its own reason:

  > **FR-new.** When the implementation loop refuses a run under FR-66, the reason shall name each
  > file FR-66 refuses it for.

  Where the reason goes isn't settled by any doc. The code's choice, the command's output, is a
  question for Joe before it's written into the item.
- **Why the rewrite fixes it:** each refusal item then holds one behavior. How a refusal is
  reported has one home, so changing it means changing one item.

### 3. FR-5 and FR-26 both refuse a project's setting of fewer than 1 round

- **Where:** FR-5 and FR-26, in F-SEC-3.
- **Label:** F8
- **Check:** "One item for each fact" (`specs.md`). Also "It's in the section whose readers need
  it" (`changing-items.md`).
- **What's wrong:** FR-26 says "When a setting the project sets isn't valid ... the implementation
  loop shall refuse to start the run". FR-5 says "When the command or the project sets fewer than 1
  round, the implementation loop shall refuse to start the run". A project's rounds setting of 0 is
  a setting that isn't valid, so both items cover it. The code shows this. The project's half of
  FR-5 is `rounds: int = Field(ge=1)` in `src/software_factory/config.py`, and it's refused through
  FR-26's path in `project_settings`. If FR-26 changed, such as to fall back to the default for a
  setting that isn't valid, FR-5 would have to change too. Both items are also refusals to start a
  run, but they sit in F-SEC-3, "How a run goes", not F-SEC-2, "Starting a run".
- **Suggested rewrite:** split what's valid from what happens when it isn't. FR-26 then covers
  both places a setting comes from:

  > **FR-26.** When a setting the command or the project sets isn't valid, such as a number of
  > rounds that isn't a whole number, the implementation loop shall refuse to start the run.

  > **FR-new.** The implementation loop shall take a number of rounds as valid only when it's 1 or
  > more.

  FR-5's meaning changes, so it's retired and gets a new ID. Move FR-26 to F-SEC-2. The new rounds
  item can stay next to FR-32.
- **Why the rewrite fixes it:** the refusal is written once, in FR-26. The rule for which numbers
  of rounds are allowed is written once, in the new item. Someone working on refusals finds every
  one of them in F-SEC-2.

### 4. The 10-minute limit on project setup and project checks isn't in the spec

- **Where:** FR-36 and FR-37. The limit is written in
  `plugin/skills/standards/project-contract.md` line 35, in
  `docs/blueprints/running-on-a-project.md` line 161, and in a comment on `TIME_LIMIT_SECONDS` in
  `src/software_factory/loop/contract.py`.
- **Label:** F10
- **Check:** "Every new item is in the right home", by question 6 in "Which doc a fact goes in"
  (`project-docs.md`): "Would a user notice if it changed? It's a functional requirement."
- **What's wrong:** the owner of a project whose setup takes 12 minutes would see every run
  refused. That is a behavior a user notices. But FR-36 and FR-37 only say "fails". A builder who
  reads only the spec wouldn't read "fails" as "runs for more than 10 minutes", and wouldn't build
  the limit. The reason for it is also only in the blueprint and the code comment.
- **Suggested rewrite:** add an item to F-SEC-2:

  > **FR-new.** When the project setup or the project checks run for more than 10 minutes before
  > the run makes any change, the implementation loop shall refuse to start the run.
  >
  > *Why:* every run waits for both before any work starts, so a slow setup or check slows every
  > issue.

  Its "say why" follows finding 2. The same limit for the review copy (TR-24) is the technical
  spec's, and is outside my scope.

  A related point I'm less sure of: `project-contract.md` also restates FR-35, FR-36, FR-37 and
  FR-38 ("It refuses the run when either one fails, or adds or changes a file that git doesn't
  ignore"). It doesn't yet hold the `test` target FR-65 needs. That's already the kind of drift a
  copy causes. The standards don't say whether the contract is a home of its own, so I didn't make
  it a separate finding.
- **Why the rewrite fixes it:** the limit is then in the spec that builders and test writers read,
  with the reason that stops an agent from raising it.

### 5. A failing acceptance test doesn't keep the rounds going, though the blueprint means it to

- **Where:** FR-24, with FR-70. The intended rule is in `docs/blueprints/testing-a-run.md`, step 7
  ("A failing acceptance test keeps the rounds going, the same as an important finding") and "The
  spec changes" ("Replace FR-24").
- **Label:** F10
- **Check:** "Every new item is in the right home". The rule behind it is in `project-docs.md`,
  "Is the code not written yet?": "Requirements ... go in the specs even before any code exists."
- **What's wrong:** FR-65 to FR-75 are already in the spec, before their code. But the changes to
  FR-24 and FR-28 that go with them are written only in the blueprint. As the spec stands, FR-24
  says "When a round's review reports no important finding, the implementation loop shall make that
  round the run's last". That stays true even when an acceptance test file fails. A builder
  working from the spec would end the rounds on a failing acceptance test. The blueprint means the
  opposite.
- **Suggested rewrite:** retire FR-24 and add, with a new ID:

  > **FR-new.** While no acceptance test file fails, when a round's review reports no important
  > finding, the implementation loop shall make that round the run's last.

  The blueprint says a test the implementer thinks is wrong still counts. The While covers that,
  since such a file still fails.
- **Why the rewrite fixes it:** the rule that a failing acceptance test keeps the rounds going is
  then in the spec, where the task that builds FR-70 reads it.

### 6. A run that opens its PR with a failing acceptance test shows its PR as ready

- **Where:** FR-28 and FR-29. The intended rule is in `docs/blueprints/testing-a-run.md`, step 8
  ("the PR opens anyway ... and the issue moves to Needs attention") and "The spec changes"
  ("Replace FR-28 ... Add an item next to FR-29").
- **Label:** F10
- **Check:** "Every new item is in the right home", as in finding 5.
- **What's wrong:** FR-28 shows "that the issue's PR is ready for the owner" whenever no review
  reported a finding to check. That includes a run whose acceptance tests still fail. The rule that
  such a run goes to Needs attention is written only in the blueprint.
- **Suggested rewrite:** add next to FR-29:

  > **FR-new.** While an acceptance test file fails, when the run opens its PR, the implementation
  > loop shall show on the board that the issue needs the owner before work on it can go on.

  Then change FR-28 as finding 7 says, so it cites FR-29 and this new item.
- **Why the rewrite fixes it:** the board rule for a failing acceptance test is in the spec. FR-28
  no longer says the PR is ready for a run that the new item sends to the owner.

### 7. FR-28 and FR-29 write one condition twice

- **Where:** FR-28 ("While no review in a run has reported a finding to check") and FR-29 ("While
  a review in a run has reported a finding to check").
- **Label:** F8
- **Check:** "One item for each fact" (`specs.md`): "Two items are the same fact if changing one
  would force a change to the other."
- **What's wrong:** which runs need the owner is stated in FR-29, and stated again, turned around,
  in FR-28. Any new reason for a run to need the owner changes both. Finding 6 is a real case of
  this. The blueprint already plans to "Replace FR-28" and to "Add an item next to FR-29" for the
  same reason.
- **Suggested rewrite:** have FR-28 cite the items that send a run to the owner, in place of
  repeating their condition:

  > **FR-28.** While neither FR-29 nor FR-new (finding 6) applies to the run, when the run opens
  > its PR, the implementation loop shall show on the board that the issue's PR is ready for the
  > owner.

  This changes FR-28's meaning, since it adds the case from finding 6. So it gets a new ID, and
  FR-28 is retired.
- **Why the rewrite fixes it:** the condition for needing the owner lives only in FR-29 and the
  items next to it. A new one is added in one place. FR-28 shows the reader where to look, like
  FR-73 does with FR-72 in the `specs.md` example.

### 8. The issue's comment names the run branch, but only the code says so

- **Where:** FR-14 and FR-34. The behavior is in `with_work_on_github` in
  `src/software_factory/loop/run.py`, which adds "The run's work is on the branch `...`" to the
  reason. When the push fails, it says so instead.
- **Label:** F10
- **Check:** "Every new item is in the right home", by question 6 (`project-docs.md`).
- **What's wrong:** FR-34 puts the run's work "on a branch on GitHub", and FR-14 posts a comment
  "that gives the reason". Neither says the owner is told which branch. The owner uses the comment
  to find the work, so they'd notice if the line went. FR-43 already does this for the run folder,
  so the branch is the odd one out. Fairly sure, not certain. The owner could also find the branch
  on GitHub by the issue number.
- **Suggested rewrite:** add to F-SEC-4, next to FR-34:

  > **FR-new.** When a run ends without opening a PR, the comment that FR-14 calls for shall name
  > the branch that FR-34 puts the run's work on.
- **Why the rewrite fixes it:** the line is then a requirement with a test, so it can't be lost as
  an unlisted extra in the code.

### 9. FR-9's Why holds a rule for the implementer's prompt

- **Where:** FR-9, third sentence of its Why.
- **Label:** N6
- **Check:** "Each item follows the rules for its kind of doc". `specs.md`, "Lines under an item":
  a paragraph that "holds a rule" puts the rule in a requirement, and a Why gives the reason behind
  the rule. And `specs.md`, "Functional spec": it "keeps out the prompt's or the code's level of
  detail".
- **What's wrong:** "A finding against a decision the implementer made on purpose isn't wrong for
  that reason alone, so the implementer keeps the decision only if its reasons outweigh the
  finding." That isn't a reason for FR-9. It's guidance on how to judge one finding. It's already
  in the implementer's prompt, `src/software_factory/prompts/implementer.md`, "Answering findings",
  step 2: "weigh its case against your reasons". It can't be tested as a requirement either. The
  prompt already holds it, so nothing different would get built.
- **Suggested rewrite:** cut the sentence. The Why becomes: "the implementer owns the work, and a
  review is feedback to it. A finding can be wrong, and then the implementer declines it."
- **Why the rewrite fixes it:** the Why then gives only the reason. The guidance stays in its home,
  the prompt.

## Notes for the curator design

- "One item for each fact" doesn't scale to a whole doc pair by pair. I checked items that share a
  trigger or limit the same action, such as all eight refusals and the two board items for an
  opened PR. A curator needs that same rule for which pairs to look at.
- The standards don't say how to treat a spec change that an active blueprint lists as "the tasks
  that build them also make these changes", such as "Replace FR-24". In a change review it's
  planned work. In a whole-doc review it leaves the spec inconsistent today (findings 5 and 6). A
  rule is needed.
- `project-contract.md` holds rules users notice, such as fixed paths, make targets and the time
  limit. It also restates FR-35 to FR-38. The standards don't say whether it's a home of its own or
  a copy of the functional spec, so I couldn't label that copy with confidence.
- Some problems need a question for Joe, not a rewrite (finding 1, and where finding 2's reason
  goes). The code often already picked an answer. A curator needs a place to collect owner
  questions apart from fixes it can make.
- Finding 1 depends on the Terms ("Run"), which another agent owns. A curator split by section
  needs a way to hand a Terms problem across, or the two halves of the fix get done apart.
