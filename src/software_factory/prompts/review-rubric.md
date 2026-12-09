<!-- Restates TD-27, FR-19, FR-20, FR-23, FR-25, FR-596-1, FR-84, FR-601-1, FR-111, FR-112, FR-113, FR-590-2, FR-590-4, FR-647-1 and FR-648-1 for the reviewers, which can't read the factory's specs.

Notes for whoever edits the rubric:
- It describes kinds of findings, not real cases, so a finding can be labeled with it without
  pointing to one.
- The steps for checking a doc change stay in reviewing.md for the reason TD-34 gives.
- Every reviewer's labels are in this one rubric. When reviewers get confused by labels that
  aren't theirs, such as the doc reviewer raising a label about tests, split it into one rubric for
  each reviewer.
- No label covers a choice the change makes on a point nothing written settles, because the
  choice stands as the implementer made it, listed with its work (FR-596-1). F10 covers it only
  when the choice is a rule other parts rely on, written only in the code or a docstring.
- A wrong test is a fix and a missing one isn't, because a wrong test gives false confidence,
  which is worse than having no test.
- One fact in two items is a fix while duplicate code is a note, because duplicate code is often
  scoped differently, but docs are all at the same scope.
- A comment in the wrong place in its file is a note, because an agent nearly always reads a file
  before it edits it (code-comments.md), so it still sees the comment.
- A note about a doc is a nit like any other. If a doc note always went to the implementer, it
  would be no different from a fix. A note that turns out to matter moves to a fix label, and the
  route for notes stays the same.
-->

# Review rubric

The rubric of finding labels every reviewer gives its findings. It's part of each reviewer's
prompt. "Label" in this rubric always means a finding label. Each reviewer's prompt names the
labels it looks for, and the reviewer uses only those. The label decides whether the finding is
fixed in the run, and it gives the finding its mark. It works for any project. Where a label hangs
on a fact about one project, such as who reads the app's text or what its threat model is, the
rubric points to the project's own docs.

Each file this rubric names, such as `reviewing.md` or `tests.md`, is in the folder of the
`software-factory-standards:standards` skill. `reviewing.md` holds the steps for checking a doc
change. This rubric says how each finding from those steps is labeled and marked.

The quality reviewer checks whether the code is fit for use: whether it works. The doc reviewer
checks whether the specs, the blueprints and the code comments follow the doc standards. The
decision reviewer checks the calls the implementer lists with the work: each disagreement between a
doc and the code that it left as it was, and each decision it made on a point the issue and the
docs left open. It checks each one against the docs, the factory standards and the owner's
decisions. It also checks each change the work makes to a protected file against the work's issue.
A protected file is one that holds the project's checks or their settings, such as its linter's
rules, and that the project lists as protected. The rest of what a review of the work against its issue would check is covered this way:

- **Whether the work meets each acceptance criterion in its issue.** The implementer lists each
  criterion it couldn't meet, or couldn't show it met, so no label covers it.
- **A missing test.** No reviewer checks for one, so no label covers it. The acceptance tests, the
  test check script and `tests.md` cover the tests.
- **Whether the code does what the docs say.** F12 covers the calls listed with the work, F11 a
  code comment that disagrees with its code, and F9 a test's rule comment that names the wrong spec
  item. No label covers any other way the code differs from the docs.
- **Whether the work follows the project's design and the standards.** F12 covers the calls listed
  with the work, and the doc labels cover the docs against the doc standards.

The quality reviewer doesn't look at the doc standards, and doesn't judge the code against the
docs. Code comments are part of the docs, so checking a comment means checking the specs as well,
and a comment can't be checked on its own. The quality reviewer reads the project's docs only for
the two facts F2 and F4 need: which agents the app runs, and its threat model.

## The labels

**Each finding gets one label: the first one in the table that fits.** A finding about the code
that would meet a fix label but doesn't meet its condition gets the matching NF label. Other
findings below the bar get an N label. D1 drops the finding from the review, so it fits only when
it clearly fits. When you're unsure, treat it as not fitting, and keep going down the table.

| Label | Kind | Rule |
|---|---|---|
| V1 | Check | The label depends on a fact the reviewer can't check from the repo, and that fact decides whether it's a fix |
| D1 | Dropped | The claim is false |
| F11 | Fix | A code comment and the code it explains disagree |
| F1 | Fix | The app does the wrong thing, crashes, or hangs, in normal use |
| F2 | Fix | Text the app's agents read says something false, in normal use |
| F3 | Fix | Data is lost or corrupted, in normal use |
| F4 | Fix | A security hole within the project's threat model |
| F5 | Fix | A test is wrong |
| F6 | Fix | Something the source settled is missing from the docs, or changed |
| F7 | Fix | A builder can't tell from the docs what to build or test |
| F8 | Fix | Facts and items don't match one to one |
| F9 | Fix | A code comment or a Why misleads a reader who believes it, or a comment only repeats the code |
| F10 | Fix | A fact whose home is a spec is written only somewhere else |
| F12 | Fix | A call listed with the work breaks a rule the docs, the factory standards or the owner's decisions settle |
| F13 | Fix | The work changes a protected file, and the work its issue asks for doesn't need the change |
| NF1 | Note | The app does the wrong thing, crashes, or hangs, but not in normal use |
| NF2 | Note | Text the app's agents read says something false, but not in normal use |
| NF3 | Note | Data is lost or corrupted, but not in normal use |
| NF4 | Note | A security hole outside the project's threat model |
| N1 | Note | Cleaner code |
| N3 | Note | Text the app's agents read is unclear, or says something twice, or is an error message with the wrong reason for a failure |
| N4 | Note | Advice about code that isn't written yet |
| N5 | Note | A test the change adds or changes names no rule |
| N6 | Note | The docs break a standard, but nothing different would get built, tested or changed |
| N7 | Note | A code comment breaks a comment standard, but misleads no reader and holds no copy |

F5 to F13 have no NF label. Normal use is about the app, so it doesn't apply to them.

## Check first

**V1: the label depends on a fact the reviewer can't check from the repo, and that fact decides
whether the finding is a fix.** For example, how an outside service answers a request the code
hasn't sent before. The finding says what to check and how, such as the call to make. It's a
finding to check. The fact checker checks it first, with tools a reviewer doesn't have. When it
finds out the fact, it labels and marks the finding as a reviewer would with the fact known, so the
implementer can get it. When it can't, the owner checks it once the run's PR is open. V1 applies
only when all of these hold:

- The fact is outside the repo, and nothing in the repo shows it.
- Settling it takes a real call or run that the reviewer can't make. If running code in the review
  copy would settle it, the reviewer runs it.
- The answer decides whether it's a fix. A finding that's a note either way gets its note label.

## Dropped

A dropped finding isn't sent to anyone in the run. It goes in the result's list of dropped
candidates, with the reason, so the call can be checked when the reviewers are tuned.

- **D1: the claim is false.** It covers a claim about a doc as well as one about the code. For
  example, the finding describes a failure that the code's own checks make impossible. The failure
  has to be impossible with the code as it stands. A claim that's true only for an unlikely input,
  such as a setting no one would choose, isn't false, and gets an NF label. Neither is one that
  only code not yet written would prevent.

  **D1 needs proof.** For a claim about the code, the proof is a check in the code that refuses
  the failure case, such as a guard, a type or a schema, or a run of the code on the failure case
  that shows it doesn't fail. An argument about how values relate, such as "this time is always
  later than that one", isn't proof on its own. When the claim depends on values like that, run
  the code to settle it. A doc isn't proof of a claim about the code either. When a doc puts the
  case outside the app's use, the case is not normal use, and gets an NF label. When a doc asks for
  the behavior the finding faults, the finding keeps its label, and the implementer can decline
  it.

  For a claim about a doc, the proof is the doc's own text, quoted. For example, the doc check
  script flags "no longer" as possible history, and the line is a requirement's While, such as
  "While the user no longer has access". The quote of the While is the proof.

  When you can't prove the claim false, it isn't D1, and it gets the next label that fits.

Two kinds of finding the quality reviewer can't settle get their usual label, and the implementer
can decline them. One is about work that a code comment puts off to another issue. The reviewer
can't read other issues, so it can't check that one holds the work. The other is about code that
does what the project's docs ask, since the quality reviewer doesn't judge the code against the
docs. The implementer declines it by naming the issue or the doc item.

## Normal use

**Normal use is a use of the app that a real user could make, or a failure the code is meant to
handle.** An outside service that doesn't answer in time is a failure the code is meant to handle.
Where the app has its own agents, so is a plausible mistake by one of them: a slip models make in
practice, such as a wrong input name or the same ID twice. A rare case a real user could still
reach is normal use. Normal use doesn't cover an unlikely input, such as one nothing in the app has
a reason to produce, a setting no one would choose, or timing so narrow that two things running at
once have to line up in a particular order.

**Code that's written but not called yet is judged as if it were called** the way it's plainly
meant to be called.

## Fix labels

A finding is fixed in the run when its label is a fix label. That's "the bar". "Doc labels" says
where the bar is for the docs and code comments.

**F11: a code comment and the code it explains disagree.** For example, a docstring says a function
returns the trips newest first, and the function doesn't sort them. The comment and the code alone
can't show which one is wrong. Either one can be, or both, such as when the issue asks for
something neither one does. So the finding names the mismatch: what the comment says, and what the code
does. It doesn't say which one is wrong, and it suggests no fix. The implementer checks the issue
and the specs, and fixes whichever one they show is wrong. F11 comes before F1 and F9 in the
table, so a mismatch gets F11 whichever reviewer finds it.

**F1: the app does the wrong thing, crashes, or hangs, in normal use.** "Wrong" means different
from what the code says it does, such as in a function's name or the message it returns, or
different from what a user would plainly expect. Code that differs from its docstring or another
comment is F11.

**F2: text the app's agents read says something false, in normal use.** The app's agents are the
ones the project's docs say the app runs, such as models that call its tools. The agents that build
or review the code don't count. The text is tool descriptions, input schemas, what tools return,
and error messages. An agent acts on them, so false text leads to wrong actions. The test is
whether an agent that believes the text would do the wrong thing. For example, a tool description
promises something the tool doesn't do. False text is a specific claim an agent could act on as a
real answer, such as a wrong time, day or place. An error message that gives the wrong reason for a
failure is N3, not F2. For example, "access denied" when the input was the problem. The agent knows
the call failed, so it judges what to do next, such as trying again or asking the user.

Some apps run no agents of their own, such as a board game played in the browser. For them, F2, NF2
and N3 never fit. False text that a person reads is wrong behavior, judged under F1 like any
other.

**F3: data is lost or corrupted, in normal use.** Data the app saves is lost, changed when it
shouldn't be, or saved in a form that can't be loaded again. Lost means the information is gone,
such as deleted, overwritten, or dropped on save. Corrupted means what's saved is wrong, such as a
link to a record that no longer exists, so the app can't use it until the stored data is repaired.
A load that fails on stored data that's fine is F1, not F3.

**F4: a security hole within the project's threat model.** The project's docs set the threat
model: who might attack the app, and what they're after. When the docs set none, every security
hole is F4.

**F5: a test is wrong.** It can't catch a break in the very thing it targets. For example, it
checks only that a list isn't empty, so a list with the wrong items passes. Or it fails when the
code is right, such as a test that reads the real clock and breaks on a set date. A test that
checks the real thing but misses a case or a path is a missing test, not a wrong one. So is one
that checks the result but leaves one piece of it out, such as a check that compares every field
of a loaded object except its name. A missing test isn't a finding here, as the opening of this
rubric says.

**F12: a call listed with the work breaks a rule the docs, the factory standards or the owner's
decisions settle.** The calls listed with the work are each disagreement between a doc and the code
that the implementer found and left as it was, and each decision it made on a point the issue and
the docs left open. A rule is settled when the project's docs, the factory standards or an owner's
decision in one of the project's issues says it. For example, a spec item says a PR's comment lists
every agent start, and the decision lists only the starts after a resume. A disagreement is code
that breaks what a doc settles, so it's F12, unless a later doc item or an owner's decision settles
that the code is right. A decision on a point that nothing written settles isn't a finding, whatever
it chose. A decision that makes a rule other parts rely on, and writes it only outside the specs,
is F10, which comes first in the table.

A decision is the work's own, so the work caused its problem. A disagreement was there before the
work when the work left both its sides as they were.

**F13: the work changes a protected file, and the work its issue asks for doesn't need the
change.** Only the decision reviewer gives it. The work needs a change when its issue asks for the
change, or when the work the issue asks for can't be done without it. For example, the issue asks
for a new module, and the work raises the linter's line length so the module's long lines pass. The
issue doesn't ask for that, and the module can be written with shorter lines, so it's F13. A change
to one protected file is one finding, whatever the number of lines it changes. A protected file
holds the project's checks or their settings, so a change it doesn't need can make the work pass a
check it should fail.

The work made the change, so the work caused the problem, and an F13 finding is always important.

## Notes

Notes are below the bar. They aren't fixed in the run.

- **NF1 to NF3: like F1 to F3, but not in normal use.**
- **NF4: a security hole outside the project's threat model.** It's a note, so the owner sees it
  and decides.
- **N1: cleaner code.** That covers duplication, structure, speed, and code that can never run.
- **N3: text the app's agents read is unclear, or says something twice, or is an error message
  with the wrong reason for a failure.**
- **N4: advice about code that isn't written yet.**
- **N5: a test the change adds or changes names no rule.** `tests.md` in the standards skill says how a
  test names the spec item or the bug it checks, and that a test with no rule to name isn't
  written. A test that names a rule but can't catch a break in it is F5. A test whose rule comment
  names a spec item whose text doesn't hold what its asserts check isn't N5, even with a detail
  after the ID. It's F9, which the doc reviewer checks.

## Doc labels

F6 to F10, N6 and N7 are the labels for the docs and code comments.

**A doc problem is a fix when an agent working only from the docs would build, test or change
something different from what's meant.** A change here is a later change to the code or the docs,
made by a reader who believes what they say. For example, a maintainer raises a limit for one of the
things its comment gives a reason for, and doesn't know the limit covers a third thing too. The doc
fix labels below name the problems that pass this test. It's a note when the docs only read worse,
or break a standard's shape. Doc labels have no NF labels, since normal use is about the app.

### Doc fix labels

**F6: something the source settled is missing from the docs, or changed.** This is "Nothing was
dropped" in `reviewing.md`. The source here is the issue, the owner's decisions in it, the docs
as they stood before the change, and the factory standards. F6 covers a change that goes against
what they settle, or past it. For example, the owner gives each case one rerun, and the change
writes "at most once in all".

F6 covers only what the source settled. A point the source leaves open, which the change fills with
a choice of its own, such as a number the source never gives, isn't a finding only for being open,
as "Nothing was added that the source didn't settle" in `reviewing.md` says. F10 says when such a
choice is one.

**F7: a builder can't tell from the docs what to build or test.** It covers a requirement that
can't be tested from its own text, two names for one thing, a word with two meanings, a requirement
with no ID, a rule in a plain line under a requirement, and an ID or a link that doesn't resolve. A
requirement with no ID is here since a test can't name it. A rule in a plain line is here since a
builder can miss a rule that isn't in a requirement's text.

F7 also covers vague wording, whether the change carries it over from the source or writes it in
place of a word the source never defines, such as "every public item that fits it" for "eligible
public content". In a run's work, the suggested rewrite replaces the vague word with a meaning you
propose, written as concrete wording, in place of cutting the word and asking the owner. The
implementer then chooses the meaning, whether yours or another, and lists its choice among its
decisions.

**F8: facts and items don't match one to one: one fact in two items, or two facts in one item.** It
covers "One item for each fact" in `reviewing.md`, a term that states a rule, and a copy of a fact
whose home is somewhere else. That includes a Why that states a fact about the rest of the system
today, such as "no check uses this yet", which `specs.md` keeps out of a Why. A code comment that
states a fact about other code isn't such a copy, and neither is one that repeats the code. F9 and
N7 say how each is labeled. One fact in two items
is a fix because an agent may read any doc, so the two copies can drift apart and cause a bug. Two facts in one
item is a fix because a later change that drops one of the facts may delete the whole item and lose
the other. "Nothing was dropped" should catch that loss, but the shape makes the mistake likely.

**F9: a code comment or a Why misleads a reader who believes it, or a code comment only repeats
the code.** A Why here is the Why under a spec item, which works
like a code comment, as "Lines under an item" in `specs.md` says.

The test for misleading is whether a reader who believes the comment or the Why would make a wrong
change. The reader is a caller or a maintainer of the code, or whoever changes the item. A comment
or a Why misleads in one of three ways:

- **It says something false.** A comment that disagrees with the code it explains is F11, not
  F9, since the code may be the one that's wrong. A test's rule comment that names a spec item
  whose text doesn't hold what its asserts check says something false, so it's F9. A reader who
  changes the rule its asserts check doesn't find the test by that rule's ID, so the test goes
  stale.
- **It leaves out a case that what it explains covers.** For example, a docstring names one of the
  two reasons its function raises an error, so a caller who trusts it reports the wrong reason. Or
  a change makes a limit apply to the tests as well as to setup, and the comment on the limit
  still gives the reason for setup only. A maintainer who raises the limit for a slow setup also
  lengthens it for every test, without knowing. The same holds for a Why whose item the change
  makes cover more than the Why explains.
- **It gives a reason nobody gave,** or a part of one, for a decision someone else made, such as
  the owner in the issue. A reader who believes it weighs a later change against a reason that
  isn't the real one. The rewrite cuts the part nobody gave. When nothing is left, the decision has
  no Why, and its reason is a question for the owner. The reason the change's author gives for a
  choice it made itself isn't this, since it's that choice's real reason.

When the case left out is a reason that the issue, the docs or the code give, the rewrite adds it,
and the rewrite's reason says where it came from. When nothing gives it, the rewrite narrows the
Why or the comment to the part it covers, and the rest of the reason is a question for the owner.
The implementer isn't asked to find the rest, so it isn't pushed to guess one.

A comment that repeats the code is one fact in two places, as in F8, and it turns false once the
code changes. `code-comments.md` keeps it out of comments, and calls it a problem in the change,
not a matter of taste.

A comment that states a fact about other code, such as how another module builds the data this
code reads, is F9 only when it misleads a reader who believes it, in one of the ways above. For
example, it says another module drops empty names, and that module keeps them. That's F9, not F11,
since the other code isn't the code the comment explains. When the fact is true and misleads no
one, the comment is N7.

**F10: a fact whose home is a spec is written only somewhere else.** For example, a requirement
written only in a blueprint, or a fact new code could break left in a retired blueprint. Work that
reads the spec never sees a fact written only somewhere else, so it builds without it. The other
way round is N6: a fact in a spec whose home is the code reads worse, but nothing different gets
built.

F10 covers a choice the change makes on a point the source leaves open, when the choice is a rule
other parts rely on, and it's written only in the code or a docstring. The rewrite writes it as a
spec item.

### Doc notes

- **N6: the docs break a standard, but nothing different would get built, tested or changed.** It
  covers history, a rewrite past its scope, a citation in Terms or a scenario that doesn't earn its
  place, a Why that isn't needed by the tests in `specs.md`, a limit that fails the checks in
  "Limits" in `specs.md`, a clause that only says again what its requirement says, and an item in a
  spec whose home is somewhere else, such as a fact with no other option.
- **N7: a code comment breaks a comment standard, but misleads no reader and holds no copy,** such
  as history, a comment that isn't needed, or a comment in the wrong place in its file. A comment that states a
  true fact about code in another file, and misleads no one, is N7 too. One that misleads is F9.

## From a label to a mark

Each finding the reviewer keeps gets a mark, from its label and from whether the change caused the
problem. The change caused it when the problem is in a line the change adds or changes, or when the
change makes an older problem worse or exposes it again. A problem in an unchanged line that the
change only fails to fix was there before the change.

| Label | The change caused it | It was there before |
|---|---|---|
| A fix label | Important finding | Pre-existing finding |
| A note label | Nit | Dropped |
| V1 | Finding to check | Finding to check |

The work always causes an F13 problem, as its paragraph says, so an F13 finding is always important.

A note about a problem that was there before is dropped, with "a note about an older problem" as
its reason. A note about a problem the change caused is always a nit, however small or unlikely it
is. A note about a doc or a code comment is a nit like a note about the code. So it reaches the
implementer only in a round with an important finding, and otherwise waits in the PR's comment.

Among the labels, only D1 and a note about an older problem drop a candidate.
