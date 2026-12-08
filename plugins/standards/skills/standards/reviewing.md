<!-- Restates FR-20 for projects, which can't read the factory's specs. -->

# Checking a change

Do these checks in two cases. When you change a doc, or change code a doc describes, check your own
change before you count the work as done. When you review someone else's change, check that
change.

## Your change or someone else's

- **Your own change:** fix each problem the change caused, then check again. You're done when
  nothing the change caused is left. Leave older problems alone, and don't mention them, even when
  the check script still flags them. They aren't part of your change, so a report on your change
  has nothing to say about them. When you report what the script found, say it found nothing from
  your change, and stop there. A decision with no Why, whose reason you asked for in your report,
  isn't yours to fix: the script flags it until the reason is known. Say in your report which flag
  goes with which question.
- **Someone else's change:** edit nothing, and report each problem you find. Put each problem in
  one of two lists. **Problems in this change** go back to whoever made it. **Older problems** were
  there before the change. Each problem in either list says four things:
  - Where it is: the file and line, or the item ID.
  - What's wrong, and which check it fails.
  - A suggested rewrite.
  - Why the rewrite fixes it.

  The task says how to deliver the two lists, such as in chat, as JSON or through a tool, and what
  happens to the older problems. When it doesn't say, give both lists in your reply.

## What to check

Check what the change added or changed since the branch it will merge into. For a new doc, that's
the whole doc. Some checks also look past the change, such as grepping every doc for a term's other
uses. When the change touches code, grep the docs for the names of what it touched, such as a
function, a setting or a behavior. Read each item that comes up, and check it still holds.

These checks cover the docs, and whether the code does what the docs say. Nothing else about the
code is part of them, such as a bug that doesn't make a doc wrong, a missing test, or whether code
outside the repo does its part. Leave it out of your report, even as a note after the two lists.

A problem belongs to the change only if the change caused it. To tell, look at the same place on the
branch the change will merge into. If the problem is there too, it's older than the change. For
example, if a change to the code leaves a doc saying something the code no longer does, the change
caused that, even though it never touched the doc. If a requirement was already untestable before
the change, it's older, even when the change rewrote the paragraph around it.

Copy this checklist into your task list and tick off each check:

```
- [ ] Run the doc check script and decide each SIGNAL line
- [ ] Each item follows the rules for its kind of doc
- [ ] Nothing was dropped
- [ ] Nothing was added that the source didn't settle
- [ ] The rewrite stayed in scope
- [ ] No history got in
- [ ] One name for each thing
- [ ] No term states a rule
- [ ] Each citation in Terms earns its place
- [ ] One item for each fact
- [ ] Each limit guides the build
- [ ] Each requirement can be tested from its own text
- [ ] Each scenario earns its place
- [ ] Each requirement's Why passes both tests
- [ ] Each Why on an item the change touched still holds
- [ ] Every new item is in the right home
- [ ] Code comments pass their own checks
- [ ] Everything else in changing-items.md holds
```

## Run the script

From the repo root, run the doc check script, `check_docs.py` in this folder. Give it the docs
folder and the branch the change will merge into, such as
`python3 <this folder>/check_docs.py docs main`. It needs git and Python 3.10 or newer, and no
other package. It checks the specs and blueprints, and the spec IDs cited anywhere in the repo. It
leaves out every path that `[check_docs] ignore` in `software-factory.toml` at the repo root
matches, if the project sets it, such as test fixtures, whose IDs aren't the project's. The
patterns are written like a `.gitignore`. It prints one line per thing it flags. A `RULE` line is
a broken rule, so it's always a problem. A `SIGNAL` line is only something to look at. For each
`SIGNAL` line, look at the line and decide whether it's a real problem. It checks:

- **History,** as a signal: dates, issue and PR numbers, marker words (`settled`, `decided`,
  `drafted`, `assumption`, `for now`, `to come`, `in progress`), and words about the doc's past
  (`was` with `now`, `no longer`, `the new`, `used to`). Each can also be a real use, such as "no
  longer" in a requirement's While. It looks only at lines the change added, so a line kept on
  purpose isn't flagged again. It looks only at the specs, and leaves out scenarios.
- **History in code comments,** as a signal: issue and PR numbers, dates written like
  `2026-11-18` but not ones like "March 3", and the words `settled`, `decided`, `now`, `yet`,
  `so far`, `no longer`, `used to`, `previously` and `the new`. It looks at each comment line the
  change added, in each file that isn't Markdown. A comment line is one that starts with `//`,
  `#`, `*` or `/*`, after any spaces. "Checking comments" in `code-comments.md` says what to do
  with each one.
- **References:** every link in a spec or a blueprint resolves. Every section ID and item ID
  cited anywhere in the repo resolves, such as in the code, CLAUDE.md or a skill. IDs are unique
  within a doc, and each prefix is in its own doc. No ID range is cited. The functional spec has
  no links out, and neither spec links to a blueprint. As a signal only, it lists each requirement that nothing cites
  now but something cited on the base branch, since it may have lost its code or its test. A
  requirement written before the code that meets it isn't flagged. With `--uncited`, it lists
  every requirement nothing cites instead, for a look at the docs and the code as a whole. A
  citation from a Terms section doesn't count for either, since a term only explains a word. It
  doesn't look outside the repo. "A changed item keeps its ID only if its meaning stayed the same"
  in `changing-items.md` covers that. Also as a signal, when the change adds an item
  to a section or edits one in it, it lists each citation of that section written before the
  change. The citation now covers that item. Read the citing item and decide whether its wording
  should cover the item. If it shouldn't, the citing item needs a change.
- **Item shape:** each requirement follows GEARS, with one "shall", and has an ID. Each paragraph
  under a requirement starts with a label, such as `*Why:*`, or is a table the requirement's text
  points to. As a signal only, it lists each decision with no Why line right after it, since a
  decision whose reason is still unknown is written with no Why. Check that the reason really isn't
  in the source, as "Writing a decision" in `specs.md` says.
- **Blueprint status:** each blueprint opens with front matter whose `status` is `active` or
  `retired`. Its `retired` date is empty while it's active, and a date such as `2026-11-18` once
  it's retired.
- **Copies,** as a signal: runs of eight or more words that a spec or a blueprint shares with
  another one, or with any other text file, such as a prompt or a README. It flags a run only when
  one of its copies is on a line the change added, so a copy kept on purpose isn't flagged again.
  Research docs and retired blueprints are left out, and so is text from a doc template. A copy is
  a problem when it states a fact whose home is somewhere else. Cite that home's ID instead. The
  same name or phrase used for one thing in two places isn't a problem.
- **Size,** as a signal: a spec or a blueprint near the Read tool's 25,000-token limit, since past
  that an agent can't read it whole in one call.

## Then check by reading

- **Each item follows the rules for its kind of doc.** Each kind of doc has a file of its own
  rules in the standards, listed in "What to read for your task" in `SKILL.md`, such as `specs.md`.
  Read the file for each kind of doc the change touches. An item written the way that file asks
  isn't a problem, even when a rule in `project-docs.md` seems to say a part of it
  could go.
- **Nothing was dropped.** Compare each rewritten paragraph, old against new. `git diff
  --word-diff` on the doc shows them side by side. When the source is something else, such as
  another doc, an issue or notes from a conversation, go through it the same way. Every rule,
  condition and reason is still there, unless the task calls for cutting it. The task is what the
  change was made for, such as the issue it closes or the prompt that asked for it. It isn't the
  author's account of the change, such as a commit message or a PR description. A cut the task
  doesn't call for is a problem, whatever reason the author gives. If you weren't told the task,
  every cut is one. For each example, find the rule it shows, including any exception in it, such
  as "a gift card order earns no points". That rule must be in a requirement's text. The example
  itself can be cut even if the task doesn't mention it. It stays only as a scenario that earns its
  place. A fact whose home is outside the specs and blueprints isn't dropped when the change leaves
  it out of them, such as who the project is for, or how good the first version needs to be. Its
  home is somewhere else, such as a README. Decide where its home is from "Which doc a fact goes
  in" in `project-docs.md`, not from the author's account. A fact whose home is a spec or a blueprint is
  still dropped when it's left out.
- **Nothing was added that the source didn't settle.** For each rule the change adds or changes,
  find what settles it: the task, the source the change was written from, or the docs already
  there. When it came from the source, put the requirement next to the source sentence it came
  from. Each word the requirement uses in place of one of the source's, and each condition or
  number it adds, needs something that settles it. A rule, or a part of one, that none of them settles is a problem, such as a time limit the
  source never states, or a meaning for a word the source never defines. So is a Why that none of
  them gives. A decision with no Why is fine when none of them gives a reason, as "No reason in the
  source?" in `specs.md` says, as long as it's a decision at all: see the check that
  every new item is in the right home. "Not settled by the source?"
  in `project-docs.md` says why a part nobody settled goes in no doc, and that
  includes a vague word written in place of one the source never defines. List it as a problem in
  this change. Its suggested rewrite cuts the part that wasn't settled, and the problem also gives
  the question to ask, as `reports.md` says. A question alone isn't
  enough, since the guess would stay in the spec. If you weren't given the task or the source,
  skip this check, and say in your report that you skipped it and why.

  Some work's author settles each open point itself and lists each call it made, as "Not settled
  by the source?" in `project-docs.md` says. In such work, the author's list settles each call on
  it. When you check your own such work, a rule, or a part of one, that settles an open point is a
  problem only when your list doesn't hold its call. Fix it by adding the call to the list. When
  you review someone else's such work, you may not see that list, so you can't tell a listed call
  from one that isn't. Then don't list a rule, or a part of one, as a problem only because the
  source leaves the point open. Nor the Why on such a rule, since the author's own reason for its
  call is its Why. Either way, a Why for a decision the author didn't make, such as one the task
  settled, still needs something that gives it. Still list vague wording as a problem, whether the
  change carries it over from the source or writes it in place of a word the source never defines,
  since a builder can't tell what it means. In such work, its suggested rewrite replaces the vague
  word with a meaning the author chooses and lists as a call, in place of cutting it and asking. In
  any other work, the author's account of the change settles nothing, even when it lists the point
  as open.
- **The rewrite stayed in scope.** It touches only the paragraphs the task needed. A rewrite that
  spreads further belongs in a separate change.
- **No history got in.** The script catches fixed patterns. Look for what it can't, such as "the
  check now runs first". Every line describes the present, with no plans for what might change
  later.
- **One name for each thing.** For each term, and each name an item introduces, grep for it and
  for likely variants, such as "checkout step" and "checkout". Every use is the one name, with no
  variants. For each word two names share, grep for it on its own. Every use is the full name, not
  the bare word, unless the shared word is a term that lists the kinds it covers. Then a bare use
  means every kind, so check that what the sentence says is true of every kind. Every word that
  names a thing is in Terms or carries a citation. Then grep for each term's word and its other
  forms, such as "turned" and "turning" for "turn". Every use has the term's meaning, or no reader
  could take it for the term. A set phrase whose meaning has nothing to do with the term is fine,
  such as "in order to" when Order is a customer's purchase. A use a reader could take for the
  term is a problem, and needs a different word. Most often, the word stands on its own, or says
  something about the same things the term does. For example, "the player may turn a tile" when
  Turn is a player's go.
- **No term states a rule.** For each part of each definition, apply the test in "The Terms
  section" in `specs.md`: if a requirement or a decision changed, would this part have to change
  too? Ask it of each term on its own, even when the change adds many. A part that would is a
  problem, such as "the one" in a term when a requirement allows only one. A term for a single
  status is a problem, whatever its definition says, as "The Terms section" in `specs.md` says. A
  part the app must do or check that no requirement holds is a problem too. A term for a part an
  architecture decision created may name the part's main job. A part of it that copies the
  decision's details is a problem.
- **Each citation in Terms earns its place.** A term cites a requirement or a design decision only
  when its meaning depends on that item's rule. Cover each such citation and read the term. If the
  word's meaning is still clear, the citation is a problem. A requirement that creates the thing,
  or decides who fills a role, such as who a loan's borrower is, isn't a reason to cite it. A
  term cites a section only when that section holds the rules for the thing it names. Any other
  citation on a term is a problem, including one of an architecture decision or of the section
  that holds them.
- **One item for each fact.** For each pair of items that limit the same action or share a trigger,
  apply the test in "One item for each fact" in `specs.md`. A pair that's one fact is a problem.
  Apply it as well to the triggers of each requirement with more than one. Triggers that are two
  facts in one requirement are a problem. So is a list of triggers that repeats the members of a
  set another requirement defines.
- **Each limit guides the build.** For each requirement the change adds, in either spec, that says
  where the app stops or what it doesn't do, apply the three checks in "Limits" in `specs.md`. Do
  the same for each such clause the change adds to a requirement, such as one that starts with
  "not" or "even when". For check 3, ask what wouldn't get built, or would get built differently,
  if the limit or the clause were removed. The answer is nothing unless building what the other
  items ask for forces a choice, and the limit makes it. Don't keep a limit because a builder might
  add what it rules out on a whim. For a clause such as "even when" something happens, ask whether
  the specs already cover that case without it. If they do, and nothing treats the case
  differently, it fails check 3. A limit can pass check 2 and still fail check 3. Decide each
  limit and each clause: it passes, or it's a problem. A limit or a clause that fails any check is
  a problem even though nothing different would get built with it gone. Report it, since every
  reader spends time on it, and it looks like a rule someone needs. Its suggested rewrite cuts it,
  and keeps what's left as an ordinary requirement only when no other item already says it.
- **Each requirement can be tested from its own text and the Terms.** You could write a test from
  it alone.
- **Each scenario earns its place:** its result comes from several requirements together, it can
  happen under the other requirements, and it holds no rule that isn't in a requirement.
- **Each requirement's Why passes both tests** in "Lines under an item" in `specs.md`. A Why that
  fails either test is a problem.
- **Each Why on an item the change touched still holds.** Read each Why the change added or
  changed, and the Why of each item it changed, against the item as it stands. A Why that says
  something false about the item is a problem. So is one that gives the reason for only part of
  it, such as a Why about orders on a rule the change made cover refunds too. A reader who trusts
  it would change the rule as if orders were the whole reason. When the task, the source or the
  code gives the reason for the rest, the suggested rewrite adds it, and its reason says where the
  reason came from. When none of them gives it, don't write one. The suggested rewrite narrows
  the Why to the part it covers, and the problem gives the question to ask, as `reports.md` says.
- **Every new item is in the right home,** by the questions in "Which doc a fact goes in" in
  `project-docs.md`. Look twice at each decision with no Why. Ask whether anyone had another option. If the
  only reason anyone could give is that the rules or the domain work that way, it isn't a
  decision, and it's a problem in the spec. Its home is the code, or a blueprint until the code
  exists, as "Is there no other option?" in question 8 says. Don't suggest a Why for it. A
  decision that only leaves something out of another decision is a problem too. It's that
  decision's exception, as "An exception goes in the decision it's an exception to" in `specs.md`
  says.
- **Code comments pass their own checks.** When the change adds, changes or deletes code comments,
  or moves code that has them, do the checks in "Checking comments" in `code-comments.md`.
- **Everything else in `changing-items.md` holds.**
