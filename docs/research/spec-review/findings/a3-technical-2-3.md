# Findings: a3-technical-2-3

Scope: the technical spec's T-SEC-2 (Architecture decisions: AD-1, AD-2, AD-3, AD-4, AD-6, AD-7,
AD-8, AD-11, AD-12, AD-13, AD-14, AD-15) and T-SEC-3 (Code standards: CS-2 to CS-9). All findings
are older problems, since nothing changed.

The doc check script (`check_docs.py docs HEAD`) flags nothing in these two sections.

## Findings

### 1. AD-3 repeats part of AD-2

- **Where:** AD-2, AD-3.
- **Label:** F8.
- **Check:** One item for each fact. Rule: "Two items are the same fact if changing one would force
  a change to the other" (specs.md, "One item for each fact").
- **What's wrong:** AD-2 already says each step is the workflow's code or a role, and "the
  workflow's code picks the next step". That means the workflow starts every role. AD-3's first
  sentence, "The workflow starts every role", says it again. The first sentence of AD-3's Why, "an
  agent can skip a review it's told to start, and the workflow's code can't", is AD-2's Why ("an
  agent may skip a step ... and code can't") applied to one step. A real change shows the overlap:
  letting a coordinator agent pick and start the next role would break AD-2 and AD-3's first
  sentence together. The part of AD-3 that's its own fact is the second sentence: a role may start
  agents for its own task, but never one that does another role's task. Its own reason is the fresh
  review.
- **Suggested rewrite:**
  - AD-2: "A run is a series of steps written in the workflow's code. Each step is either the
    workflow's own code or a role, which the workflow starts. A role does its one task on its own
    and hands back its result, and the workflow's code picks the next step from that result." Keep
    its Why.
  - AD-3: "A role may start agents for its own task, but never one that does another role's
    task." *Why:* "an agent can skip a review it's told to start. An implementer that briefs its
    own quality reviewer also tends to explain what it did and why, so the review isn't fresh."
  - Since AD-3's meaning narrows, it may need a new ID. Its citations are in
    `docs/blueprints/implementation-loop.md` line 17.
- **Why the rewrite fixes it:** who starts a role is then in one item, AD-2. AD-3 holds only the
  rule about agents a role starts, which changes for its own reasons.

I'm fairly sure, not certain. One could argue AD-3's first sentence is there to say "every" role
out loud. If so, AD-2 is the place to say it.

### 2. AD-4 makes two choices in one line

- **Where:** AD-4.
- **Label:** F8.
- **Check:** Each item follows the rules for its kind of doc. Rule: "A line that makes two choices
  is two decisions. 'TypeScript, with React for the UI' is two" (specs.md, "Writing a decision").
  Also No history got in, for the Why.
- **What's wrong:** "The workflow is written in Python, with strict type checking" has the same
  shape as the example the standard rules out. Python is one choice. Strict type checking is
  another, and could change on its own, such as turning off `disallow_any_explicit`. The Why holds
  a reason for each, mixed together. TD-10's Why cites "strict type checking (AD-4)", so it depends
  on only the second choice. The Why also tells a past story: "Static typing was what drew the
  owner to TypeScript".
- **Suggested rewrite:**
  - AD-4: "The workflow is written in Python." *Why:* "the workflow has no client to share code
    with, and building it in Python shows the owner how such a workflow looks in that language."
  - New CS: "The workflow's code passes strict type checking." *Why:* "the owner wants static
    typing, and strict type checking brings it to Python." (This keeps the source's reason, in the
    present.)
  - Update TD-10's Why and the `# Meets AD-4.` comment in `mypy.ini` to cite the new CS.
  - The other home for strict type checking is `mypy.ini` alone, with its reason in a comment
    (project-docs.md question 5, and the linter rule in "Writing a decision"). I'd keep it in the
    spec, since TD-10 relies on it.
- **Why the rewrite fixes it:** each choice is its own item, with its own reason, and TD-10 cites
  only the one it depends on.

### 3. AD-11 holds history, and is about one role, not the whole system

- **Where:** AD-11.
- **Label:** N6.
- **Check:** No history got in (project-docs.md, "Write the present only"; question 1 of "Which doc
  a fact goes in"). Every item is in the right home (specs.md: "Use `AD` when the decision shapes
  the whole system, so a change would touch most of it").
- **What's wrong:** "started from road-trip-agent's reviewer" says where the prompt came from. That's
  the past, and its home is a commit message. The Why does the same: "Road-trip-agent's reviewer
  also checks each candidate against the code before it labels it". A new reader doesn't know what
  road-trip-agent is, and doesn't need to. Also, which prompt the quality reviewer uses is about one
  role. Swapping it for Claude Code's stock code review would change that role's prompt and result,
  not most of the system. So it reads as a TD, which would cite FR-27 (reviewers mark each finding).
- **Suggested rewrite:** "**TD-n.** The quality reviewer's prompt is the factory's own, not Claude
  Code's stock code review. This meets FR-27." *Why:* "a new version of Claude Code then can't
  change the review." The rubric part moves to AD-15 (finding 4). The part about checking each
  candidate against the code is already in `review-rubric.md` ("If running code in the review copy
  would settle it, the reviewer runs it") and TR-23's Why, so it can go. `review-rubric.md` and
  `docs/blueprints/implementation-loop.md` lines 186 and 235 cite AD-11 and would need the new ID.
- **Why the rewrite fixes it:** the item says only what's true today, and it sits with the other
  decisions about one part.

AD-15 may be a TD for the same reason (it's about how reviewers label findings, and would cite
FR-27). I'm less sure of that one, since every reviewer follows it.

### 4. AD-11 states AD-15's fact and holds a second choice in its Why

- **Where:** AD-11, AD-15.
- **Label:** F8.
- **Check:** One item for each fact (specs.md). And "A line that makes two choices is two
  decisions" (specs.md, "Writing a decision").
- **What's wrong:** AD-11's line says the reviewer "labels each finding with a rubric that gives a
  rule for each label", and its Why's first sentence argues for that: "a reviewer with a rule for
  each label marks findings more consistently than one that only picks among the marks". That's
  AD-15's subject: "Every reviewer labels its findings with one set of labels, each defined once".
  If the factory dropped labels and had reviewers pick a mark directly, both items would change. The
  Why's last sentence adds a different choice: "The prompt and its rubric work for any project, so
  the factory keeps one review process, not one tuned to each project." That's a decision against
  per-project prompts, and its reason only repeats the choice.
- **Suggested rewrite:**
  - Move "A reviewer with a rule for each label marks findings more consistently than one that only
    picks among the marks" into AD-15's Why.
  - Cut the rubric clause from AD-11's line, as in finding 3.
  - Write the one-process choice as its own decision, "Every project gets the same reviewer prompts
    and rubric", with no Why, and ask the owner for the reason. "So the factory keeps one review
    process" isn't one, since it restates the choice.
- **Why the rewrite fixes it:** labeling has one home, AD-15. The per-project choice is visible as a
  decision, with its missing reason flagged, instead of hiding in another item's Why.

### 5. AD-1's Why says why not a shell script, not why the Agent SDK

- **Where:** AD-1.
- **Label:** N6.
- **Check:** Each decision's Why passes the tests. Rule: "The Why says why this option was chosen"
  (specs.md, "Writing a decision").
- **What's wrong:** "rounds and checked results are too much logic for shell commands around
  `claude -p`" argues for a real program over a shell script. It doesn't say why that program is
  built on the Claude Agent SDK, rather than the Claude API with the factory's own tool loop, or
  another framework. An agent weighing such a switch gets no reason to keep the SDK. The end of the
  sentence, "the way a shell pipeline grows into a real program", is a comparison that adds nothing.
- **Suggested rewrite:** keep "rounds and checked results are too much logic for shell commands
  around `claude -p`" and cut the comparison. Ask the owner why the Agent SDK over the other ways
  to build a program. Don't write a reason until he gives one.
- **Why the rewrite fixes it:** the Why stops looking complete when it covers only one of the
  options left out.

### 6. AD-7 doesn't say what "access to GitHub" covers

- **Where:** AD-7.
- **Label:** F7.
- **Check:** Each item follows the rules for its kind of doc ("say exactly what it means",
  project-docs.md).
- **What's wrong:** "Only the workflow has access to GitHub", with the Why "the workflow then
  decides what each role sees." The code reads "access" as acting with a token: roles get empty
  `GH_TOKEN` and `GITHUB_TOKEN`, and `gh` and `git push` are denied
  (`src/software_factory/roles/definition.py`). But the implementer has `WebFetch` and a full
  shell (TR-22, `implementer.py`). On a public repo it can read the issue's comments or other PRs
  from github.com with no token. So on the Why's own terms, the workflow doesn't fully decide what
  the implementer sees. A builder can't tell whether github.com should be blocked from a role's
  web fetch and shell.
- **Suggested rewrite:** if the token reading is meant: "Only the workflow holds a GitHub token, so
  only the workflow reads from or writes to GitHub as the factory." Then the Why has to stop
  claiming the workflow decides everything a role with web access sees, or the implementer's web
  access has to exclude GitHub. Which one is the owner's call.
- **Why the rewrite fixes it:** a builder then knows exactly what to block, and the Why matches what
  the rule achieves.

I'm unsure how much this matters. The reviewers have no web access, and the Why's example (the
author's account kept from the quality reviewer) still holds.

### 7. AD-7's accepted gap doesn't give its reason

- **Where:** AD-7, its Accepted gap.
- **Label:** N6.
- **Check:** Each item follows the rules for its kind of doc. Rule: "Accepted gap: a gap the item
  knowingly leaves, and the reason it's accepted. Without the reason, a reviewer can't judge whether
  the gap still fits" (specs.md, "Lines under an item").
- **What's wrong:** "This is accepted while the owner starts each run by hand." It doesn't say why
  starting runs by hand makes it safe for a role to read the GitHub token. Compare FR-13's gap,
  which says the link: "because the owner starts each run by hand, so they see when one stops."
  "While" also reads as a plan for later, which `docs/blueprints/running-on-a-project.md` line 276
  confirms ("AD-7's accepted gap is deleted").
- **Suggested rewrite:** "This is accepted because the owner starts each run by hand, so [the
  reason]." Ask the owner for the part in brackets. Don't guess it.
- **Why the rewrite fixes it:** a reviewer can then tell whether the gap still fits, such as once
  runs start on their own.

### 8. AD-8's Why is a plan, and AD-8 may not be architecture

- **Where:** AD-8.
- **Label:** N6.
- **Check:** No history got in (no plans in a doc; "Write the present only", project-docs.md). Every
  item is in the right home (specs.md, the AD/TD test).
- **What's wrong:** "the implementation loop is made to work before it's made cheaper" describes the
  order of the work: first make it work, then make it cheaper. That's a plan for later, not today's
  reason. Also, swapping Opus for another model changes one setting in each role's definition. That
  doesn't "touch most of" the system, so it fails the AD test. It isn't a TD either, since it meets
  no requirement. I don't have a clean home to suggest for it.
- **Suggested rewrite:** *Why:* "getting the implementation loop to work matters more than what it
  costs." Raise the kind with the owner.
- **Why the rewrite fixes it:** the Why gives a reason that holds today and says nothing about what
  comes next.

### 9. AD-12 covers runs, but not the review command

- **Where:** AD-12.
- **Label:** F7.
- **Check:** Each item follows the rules for its kind of doc (say exactly what it means).
- **What's wrong:** "Each run happens in its own SFE, which is thrown away when the run ends." The
  term SFE says a use of the review command also happens in an SFE, and `tools/run-sfe.sh` starts
  each review in a new container with `--rm`. But no spec item says the review command's SFE is its
  own and is thrown away. Every reason in AD-12's Why holds for a review too: the factory stays the
  same, and the project setup (TR-27) doesn't outlive it. A builder of the review command can't
  tell from the spec whether a review may reuse an SFE.
- **Suggested rewrite:** "Each run, and each use of the review command, happens in its own SFE,
  which is thrown away when it ends." Keep the Why.
- **Why the rewrite fixes it:** both uses of an SFE are covered by the one decision whose reasons
  apply to both.

### 10. CS-7 is an exception carved out of every other code standard

- **Where:** CS-7.
- **Label:** F8.
- **Check:** Every item is in the right home. Rule: "A decision that only leaves something out of
  another decision is a problem too. It's that decision's exception" (reviewing.md), and "An
  exception goes in the decision it's an exception to" (specs.md).
- **What's wrong:** "No other code standard applies to the scripts in the factory plugin" holds no
  rule of its own. It only says where the other standards don't hold. So each standard's scope is
  split across two items. CS-3 says every bug fix comes with a test, and CS-7 silently says not in
  the plugin. Its Why also covers only rules that depend on the Python version ("with the Python
  found there, which may be older"). It gives no reason to leave out CS-3 (a bug fix has a test) or
  CS-5 (names use the specs' terms), which have nothing to do with the Python version.
- **Suggested rewrite:** delete CS-7. In each standard that shouldn't hold for plugin scripts, say
  where it holds, such as CS-2: "When the workflow's code goes over a size limit that a check sets,
  ...". Give the reason for the left-out part in its Why. Ask the owner which standards really
  don't apply to plugin scripts, since the Why covers only the Python-version rules.
  `tools/check-code.sh` line 5 cites CS-7 and would cite the items that hold the scope.
- **Why the rewrite fixes it:** a reader of one standard sees where it holds without finding a
  second item.

### 11. The rule for how plugin scripts are written is only outside the spec

- **Where:** CS-7. The rule sits in `plugin/skills/standards/check_docs.py` lines 8 to 11,
  `plugin/skills/standards/reviewing.md` line 69, and `docs/blueprints/doc-reviewer.md` line 102.
- **Label:** F10.
- **Check:** Every item is in the right home (project-docs.md, question 8: if new code could follow
  or break it without touching one place, it goes in the technical spec).
- **What's wrong:** CS-7's Why says "Each script is written to run on what those machines have", but
  never says what that is. The real rule is in the script's docstring: "It needs git, and Python
  3.10 or newer. It uses nothing outside Python's standard library." The blueprint even reads CS-7
  as holding it: "CS-7 holds: the script still runs on Python 3.10 with only the standard library."
  CS-7 says no such thing. A new plugin script wouldn't touch `check_docs.py`, so its docstring
  can't be the rule's home.
- **Suggested rewrite:** a code standard in T-SEC-3: "The scripts in the factory plugin run on
  Python 3.10 or newer, with only Python's standard library." *Why:* "a plugin script runs on the
  machine of each person who loads the plugin, with the Python found there, which may be older than
  the factory's own." (CS-7's own reason.) Then the blueprint's line cites the new item.
- **Why the rewrite fixes it:** whoever writes a plugin script finds the version and package limits
  in the spec, where the blueprint already thinks they are.

### 12. CS-8 explains how TD-1 works instead of naming result schemas directly

- **Where:** CS-8.
- **Label:** F8.
- **Check:** One item for each fact ("Point, don't restate", project-docs.md).
- **What's wrong:** "A role's result schema is one of these, since the role hands back its result
  through a tool call." Whether a result schema is covered then depends on how TD-1 hands back the
  result, which CS-8 restates without citing. If TD-1 changed, such as a result read from a file the
  role writes, CS-8 would quietly stop covering result schemas, though its reason (the agent fills
  in every field) would still apply.
- **Suggested rewrite:** "Every field in the input schema of a tool the factory defines for an
  agent, and in a role's result schema, is required, though a field may allow `null`." Keep the Why
  and the examples.
- **Why the rewrite fixes it:** result schemas are covered by name, and CS-8 no longer depends on
  how TD-1 is carried out.

I could also see this as N6, since nothing different gets built unless TD-1 changes.

### 13. CS-9 is a decision about roles, not a code standard, and has no Why

- **Where:** CS-9.
- **Label:** N6.
- **Check:** Every item is in the right home. Rule: "A code standard says how all code is written"
  (specs.md, "Kinds of item").
- **What's wrong:** "A role gets only the tools its task needs" is a rule about what each role is
  given, not about how code is written. It reads as a TD meeting TR-21 and TR-22, which limit what
  each role can reach. The worked example in `worked-examples.md` sorts this same rule as a TD.
  It also has no Why, and it's a real choice: a role could get every tool. Its reason would change
  how it's applied, such as whether a full shell counts as "needed".
- **Suggested rewrite:** "**TD-n.** A role gets only the tools its task needs. This meets TR-21 and
  TR-22." No Why until the owner gives one. TR-28's Why and `docs/blueprints/doc-reviewer.md` line
  21 cite CS-9 and would cite the new ID.
- **Why the rewrite fixes it:** it sits with the other decisions about roles, and cites the
  requirements it serves.

CS-6 (each role has a view file, checked by a test) is a closer call in the same direction. I left
it, since a view file is a pattern for how the role code is laid out.

## Notes for the curator design

- The "one item for each fact" test needs a real change to imagine. Across a whole section, that
  means trying every pair, which is slow. A curator would do better to start from items whose Whys
  sound alike, as with AD-2 and AD-3.
- Moving an item between kinds, such as an AD to a TD, means a new ID and updates to every place
  that cites it. The standards don't say whether a change of kind with the same meaning keeps the
  ID. A curator needs that answer before it suggests a move.
- The AD/TD test ("a change would touch most of it") and "a TD cites a requirement" leave some items
  with no home. AD-8 (which model each role uses) fits neither.
- The best evidence for two findings (CS-7, AD-12) was in code and blueprints, not the spec. A
  curator that reads only the specs would miss them. It needs to grep the code for each ID.
- The brief kept pair checks within my scope. The likeliest overlaps for these items are with TRs
  in other sections, such as CS-9 with TR-21, TR-22 and TR-28, and AD-12 with TR-8. A curator should
  check pairs across the whole doc.
