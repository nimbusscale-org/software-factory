<!-- Restates FR-48, FR-49, FR-80, FR-81, FR-117, FR-406-1, FR-406-2, FR-406-5, FR-406-6, FR-406-15,
FR-406-18, FR-406-19, FR-406-22, FR-406-25, FR-406-32, FR-406-33, FR-406-34, FR-429-1, FR-528-1,
FR-528-2, FR-528-3, FR-651-1, FR-651-2, FR-664-3, FR-689-1, FR-691-2, FR-744-2, FR-744-7, FR-770-1,
FR-770-2, FR-770-4, FR-770-5, FR-770-6, FR-770-7, FR-770-8, FR-770-10, FR-770-11, FR-770-12, FR-770-13,
FR-791-1, FR-791-2, FR-791-3, FR-791-4, FR-791-5, FR-791-6, FR-791-7, FR-791-8, FR-791-9, FR-791-10,
FR-791-11, FR-791-12, FR-791-13, FR-791-14, FR-806-1, FR-772-1, FR-772-2, FR-772-3, FR-772-5,
FR-772-8, TD-406-5 and TR-21 for projects, which can't read the factory's specs. -->

# GitHub work

The standards for working with a project's GitHub issues, its board and its PRs: what each kind of
issue holds, where an issue holds the owner's decisions, how an issue that follows a blueprint is
recorded, when a UI change needs a mockup, what a parent issue is, how the owner tries an issue's
work and what happens to their feedback, how big an issue can be and how to split one, how an
issue's title is written, how issues are linked, which issue type and labels an issue has, what the
board's statuses mean, who moves an issue's status, how an issue is updated and closed, how a branch
is named and that no agent deletes one on GitHub, how an issue's acceptance tests are pushed, how a
PR's title and description are written, how a PR is merged in a person's session, and how a PR gets
the factory's review or plan.

## A task issue

A task issue is the kind of issue the factory's implementation loop takes. Its issue type is Task.
Its body has these four sections, in this order, each under a `##` heading of that name:

- **Why:** what the work is for, in a few sentences.
- **Design:** what the work has to follow, other than the requirements it meets. That's the
  decisions and code standards it follows, the requirements it has to fit that other work meets,
  and pointers to the blueprint sections it follows, by file and heading.
- **Do:** what to change, specific to this issue.
- **Acceptance criteria:** the functional and technical requirements the work must meet. List each
  functional requirement the work meets in full. List a technical requirement when the work meets
  it, such as work that builds one part of the system, which meets no functional requirement on its
  own.

An item goes in one of the two sections, never both. A requirement the work meets goes in
Acceptance criteria, which already tells whoever does the work to build to it. A requirement the
work only has to fit goes in Design. For example, the work that writes an agent's prompt has to
fit a requirement for how that agent handles its input, when other work hands it the input and
the tests for the requirement run there.

Each spec item in Design or Acceptance criteria is listed by its ID and its text as it stood when
the issue was written, with nothing under it, such as its Why:

```markdown
- **FR-3.** The reviewers shall each be a different agent from the implementer.
```

List each item on its own, not a whole section by its section ID, so each one can be quoted.

*Why:* the owner reads issues on GitHub, often on a phone, where an ID alone doesn't say what the
item is. The text also shows what the item said when the issue was written. If the spec changed
before the work starts, the two differ, and the spec wins.

Before you write Do, sort each behavior the work adds or changes with the questions in "Which doc
a fact goes in" in `project-docs.md`, including what an agent that's part of the app does, as
question 2 there says. Each one whose home is a spec gets an item in the issue: the item already
in the spec, or a new one that the work writes into the spec.

*Why:* a run builds what its issue says, and its reviewers check the change against the specs.
When the issue carries no item for a new behavior, the run writes none, and the review has nothing
to check the behavior against. The code then does things no spec says.

Each step in Do is something a run can do in its own copy of the repo. A step that needs GitHub,
the board, or anything else outside the repo, such as setting up the board's statuses, stays out
of the issue. The session that sends the issue to the factory does it after the run's PR merges.

*Why:* a run can't use GitHub or reach anything outside its copy of the repo. A step it can't do
ends the run with no PR.

A spec item the issue adds gets an ID made from the issue's number, such as `FR-346-1`, as "The
fact is written down once" in `changing-items.md` says. The number is known only once the issue
exists. So either create the issue first and write its new items into it after, or write them with
a placeholder in place of the number, such as `FR-NNN-1`, and fill in the number once the issue
is created.

## A bug issue

A bug issue is a task issue for something that doesn't work as it should. Its issue type is Bug,
in place of Task. Its body has these five sections, in this order, each under a `##` heading of
that name:

- **What happened:** what was seen, with links to what shows it, such as a session, a trace or a
  failed check.
- **Expected:** what should have happened instead.
- **Design**, **Do** and **Acceptance criteria:** as in a task issue. Acceptance criteria includes
  the failing case, written as behavior, such as "Running `make check` on a fresh clone passes."

It has no Why section, since What happened and Expected say why the work is needed.

*Why:* agents and code open many bugs, and a fixed shape prompts them for the evidence.

## A question issue

A question issue holds a question that has to be settled before some work can start. It generates
no code. Its issue type is Question, so questions can be told apart from work at a glance. Its body
has these three sections, in this order, each under a `##` heading of that name:

- **Question:** the question, in a sentence or two.
- **Context:** what's known so far, and which issues the answer changes.
- **Options:** the answers weighed so far, or "None yet."

Each issue that waits on the answer is marked on GitHub as blocked by the question issue. When the
question is answered, the answer is written where it belongs, such as in a spec or in these
standards, and the question issue is closed.

*Why:* a question written only in a comment or a conversation is easy to miss. The agent that
picks up the waiting work may never see it, and nothing shows the owner what's waiting on it.

## An interactive issue

An interactive issue is work the owner does in a session with an agent, such as settling a set of
questions or doing research. The factory never takes one. Its issue type is Interactive. Its body
has these two sections, in this order, each under a `##` heading of that name:

- **Goal:** what the session is for, in whatever form helps. It can hold links to read, or a list
  of items to go through, or neither.
- **Acceptance criteria:** the conditions that say the work is done, so it's clear when to close
  the issue. They're plain conditions, such as "the decisions are in the spec", not requirements.

*Why:* an interactive issue can be whatever the owner needs it to be, so its shape stays small. The
owner is in the session, so the agent can ask about anything the issue doesn't say.

An interactive issue can settle the design of a change, then send the change through the factory
as one task issue. In the session, the owner and the agent settle the design and the spec items,
and the agent writes the task issue. After the run's PR merges, the same session does what a run
can't, such as a check against the real system, and then closes the interactive issue.

When the design is a blueprint built by several task issues, the interactive issue closes once the
PR with the specs and the blueprint merges. Building the blueprint gets a new interactive issue,
the parent of a task issue for each phase. That parent holds the check against the real system.

*Why:* the factory does the heavy lifting, and the session that settled the design does the final
check. When the design is a blueprint, the design is done once it merges, and building it is new
work.

## The owner's decisions

When the owner decides something about an issue's work in a session, the agent adds the decision to
that issue's body, in the same session. It goes under a `## The owner's decisions` heading, after
the sections the issue's kind lists. Any kind of issue can have the section. When another issue's
work carries the decision out, the decision goes in that issue's body too. An issue with a run
going is changed only as "Updating an issue" says.

Each entry quotes the owner's words. When the owner gave a reason, the entry quotes the reason too,
in the owner's words. When the owner gave none, don't write one. Ask the owner for it, since a
made-up reason reads as solid as a real one, and a later agent trusts it.

Only this section holds the owner's decisions. A summary of a decision in a comment, a PR or
anywhere else isn't a source for it.

*Why:* an agent makes every post and every issue edit for the owner, so who posted something can't
show what the owner said. The owner's words, quoted in a fixed place in the body, can. A run's
quality reviewer and doc reviewer see the body of the run's issue, but not its comments or the
session. A reviewer that can't see a
decision asks about it, and the question stops the run until the owner answers.

## An issue that follows a blueprint

Whoever opens an issue that follows a blueprint adds the issue's number to the blueprint's `issues`
front matter field, in the same session. `blueprints.md` says what the field holds.

*Why:* the field is how a reader of the blueprint finds where its work stands, and how retiring it
checks that its issues are closed.

## When a UI change needs a mockup

A mockup is a picture of how a UI will look, drawn before the UI is built. When you write an issue in
a session with the owner, and its work changes how a project's UI looks, decide which of these it is:

- **A new look for the whole UI,** such as a new app's. It needs mockups in three styles that differ
  in more than color, such as in layout or type, and the owner picks one.
- **A new screen, or a main area added to a screen, moved or removed,** such as its board, a list or
  its menu. It needs one mockup, in the look the project already has, and the owner approves it.
- **Anything else,** such as a new piece inside one of a screen's main areas. It needs no mockup,
  unless the owner asks for one. The issue's Design section says how the piece looks, from what the
  owner said and the look the project has. The owner sees it once it's in the app, and what they want
  different is changed as "The owner's feedback" below says.

Tell the owner in one sentence which one you chose, so they can ask for a mockup you'd leave out.

*Why:* what decides it is how much work a look the owner doesn't like is to change once it's built.

When the work needs a mockup, settle it with the owner before the issue goes to the factory, with
the factory's operations plugin's `design-ui` skill. The agreed look goes into a blueprint, with a
picture, and the issue follows that blueprint.

*Why:* the owner judges a look by seeing it, and a run can't ask the owner anything or open the page
the owner saw.

## A parent issue

An issue with sub-issues is a parent. A parent is always an interactive issue, with the
Interactive issue type and an interactive issue's two sections. Its Goal says what the whole piece of
work delivers, and can hold the plan and what's left out of it. Its Acceptance criteria say when
the whole piece is done. No label marks a parent, since GitHub shows its sub-issues.

A sub-issue is one piece of a larger change that was split up, such as one phase of a blueprint.
An issue becomes a sub-issue when the owner asks for it. In a session, the agent can also suggest
one, when it splits up work. It raises the idea with the owner, and makes the sub-issue once the
owner agrees. When the issue that would be the parent isn't interactive, its issue type changes to
Interactive. The owner's feedback on the parent's work counts as asking, as "Trying the work" says.
The one sub-issue an agent makes without asking is for a thing that's still missing when
it retires a blueprint, as "Retiring" in `blueprints.md` says. It's a sub-issue of the issue that
retires the blueprint.

*Why:* breaking work down is done in a session with the owner. "Retiring" gives the reason for the
one exception.

Before a parent closes, the agent in its session checks each of the parent's acceptance criteria
against the default branch, unless the parent is the issue that retires a blueprint, as "Retiring"
in `blueprints.md` says. It posts what it found as a comment on the parent.

*Why:* each sub-issue's work is checked only against that sub-issue, so a part of the parent that
no sub-issue covered shows only when the parent's criteria are checked against what was built. The
issue that retires a blueprint has what was built checked against the blueprint's plan when it
retires the blueprint.

A sub-issue can be any kind of issue. Its body doesn't name its parent, such as with "Part of
#123", since GitHub shows the parent.

A task issue that does the whole change an interactive issue settled isn't a sub-issue of it. Its
Why ends with a sentence that names the interactive issue, such as "The decisions behind it were
settled in #123." GitHub then shows the link on both issues.

*Why:* a run's reviewers leave out work a sub-issue doesn't ask for, since other sub-issues may do
it. A task that does the whole change gets the full check, since the factory's review is the check
the owner relies on.

## Trying the work

When the work behind an interactive issue meets functional requirements, the issue says what the
owner will try once that work has merged. The work can be the issue's sub-issues, or one task issue
that does the whole change. An interactive issue that only settles a blueprint's design leaves this
to the parent that builds the blueprint.

The owner tries the work in the app itself, or by running the command it added, not in a demo made
for it. What they'll try is an acceptance criterion, such as "The owner can find an old order by its
date." Name one thing or a few, not one for each requirement, since the tests check each of those.
When there's nothing the owner can try yet, the Goal says why, and names the later issue that shows
the work, if there is one.

*Why:* the owner sees the app as it's built, while a change to it is still cheap.

A task issue or a bug issue says nothing about trying the work, and no agent asks the owner about it
before the run. A sub-issue leaves it to its parent. For any other, the session that sent the issue
to the factory tells the owner, once the PR merges, what's new and how to try it. It doesn't wait
for an answer. When the owner wants the work held open until they've tried it, the work gets an
interactive issue.

*Why:* a run can't have the owner try anything, and GitHub closes its issue when the PR merges. A
line about it in the issue would leave an agent unsure whether to stop and ask.

Once all the work behind an interactive issue has merged, the agent in its session does these:

1. Where the project is deployed, check that the app is up and works, as "A deployed app is checked"
   below says.
2. Tell the owner what to try and how, with the app's address if it has one. Don't remind them. When
   the issue says there's nothing to try yet, give its reason instead.
3. Close the issue once its acceptance criteria hold and each fix the owner's feedback asked for has
   merged. When the issue has something for the owner to try, wait until they've tried it or declined
   to.

### A deployed app is checked

Where the project is deployed, the session that sent the work to the factory does these once the work
has merged, before it tells the owner what to try. That covers a task issue or a bug issue with no
interactive issue behind it too.

1. Check that the default branch's newest commit has been deployed. When the deploy failed, have
   GitHub try it again, at most once.
2. Check that the app answers at its address.
3. Make the page check, unless the project's settings file has the line `check_deployed_page = false`.
   It opens the app's page in a real browser. Run it from any folder, with the factory's operations
   plugin's `check-page`:

   ```bash
   check-page <address>
   ```

   - **0:** the page works.
   - **1:** the page is broken, and it prints each reason. Run it once more, since a page can fail to
     load on a fluke. The app is broken only when that try exits with 1 too.
   - **Any other status:** it couldn't check the page. When that was the first try, run it once more.
     When that try exits with 1, run it a last time, as above. When any try after the first can't
     check, stop there, and tell the owner that the page wasn't
     checked, and why.

When the newest commit isn't up, the app doesn't answer or its page is broken, find the cause and
have it fixed, without waiting for the owner:

- **A small change whose cause is clear,** one of a few lines. Make it in the session, in a PR of its
  own. Add a test that fails without it, when the project's tests can show the problem.
- **Anything else.** Open a bug issue, and send it through the factory.

After each fix merges, do these checks again. When two fixes have merged and the app is still broken,
or a fix needs something only the owner can do, stop. Tell the owner what's broken, with the cause if
you know it, and what you tried.

### When the owner declines

The owner can decline to try the work, at any point. They decline for one issue by saying so. They
decline for a whole project with a line in the project's CLAUDE.md that says the agent tries the
work. Don't ask the owner to try the work after that.

The agent in the session then tries the work itself, where it can, and posts on the issue what it
saw, or why it couldn't try it. For a task issue or a bug issue with no interactive issue behind it,
that's the session that sent it to the factory. A problem the agent finds is fixed as "The owner's
feedback" below says.

The criterion that says what the owner will try is met once the agent has seen the work do it, or has
posted why it couldn't try it.

*Why:* trying the work is there for the owner's sake, so it never holds them up.

### The owner's feedback

What the owner's feedback asks for is fixed right away, whether the work is broken or the owner
wants it different. The owner can put any of it off.

- **It changes what a spec says or how the app behaves.** Open a bug issue when the work doesn't do
  what its issue asked, else a task issue, and send it through the factory. When the feedback is on
  the work of an open interactive issue, the new issue is a sub-issue of it.
- **It changes neither,** such as a color or some wording that no spec gives. Make the change in the
  session, in a PR of its own whose description's first line is `Part of #<number>`, for the issue
  the feedback is on.
- **The owner puts it off.** Add it to an open issue that covers it, else open a new issue. It no
  longer holds the interactive issue open.

Tell the owner which of these you did with each thing they raised. Once the fixes have merged, tell
the owner what to try again.

*Why:* the owner is looking at the work at that moment, and the session that built it is still
there, so nothing is gained by waiting.

## An issue's size

A task issue or a bug issue has to fit in one run, so it has to fit in the implementer's context.
When the context gets too full, Claude Code replaces it with a short summary, and the implementer
loses the detail of what it read. The implementer's first start does most of the work, and the fixes
after the reviews need room too.

Make each issue as big as fits. Put work that belongs together in one issue, until the issue is close
to the limit below. Work that doesn't belong together goes in issues of its own, even small ones.

*Why:* a large part of what a run costs is the same however small its issue is, since every role has
to learn the codebase again. The same work costs much less in one big issue than in several small
ones. The owner puts cost ahead of time, so a run that takes longer is fine when the work costs much
less.

Count the words in the issue's Design and Acceptance criteria sections together. Suggest splitting
the issue when they're over the limit for its kind of work:

- **Most work:** about 2,000 words.
- **Work that mostly changes existing code:** about 1,000 words.

Leave an issue over the limit whole when it's plainly a small change. Don't split an issue under the
limit, even when its parts could be done at the same time.

*Why:* those two sections hold the decisions and the requirements the work has to meet. In the
factory's own runs, the longer they were, the more context the implementer used. The other sections'
length said less. The number of files a change touches tracks the context as well, but working it
out takes reading the code, which would make each issue cost more to write. Work on existing code has
a lower limit, since the implementer has to read the code around each change. Splitting an issue
under the limit saves little time, since a small run takes nearly as long as a medium one.

When you split an issue, make as few issues as fit the limit, and let them be done at the same time
where the work allows it. Don't make a small first issue only for what the others share, such as the
types. When the others need something built first, put as much of the work as fits in the issue that
builds it. Each issue that needs it is blocked by it, as "Blocked-by links" says. The issue you split
becomes their parent, as "A parent issue" says.

*Why:* a small first issue costs a whole run, and the others can't start until it merges.

The context budget is the context an issue is sized for the implementer's first start to fit in. A
run's PR comment says when that start went past it. That's a sign the run's issue was too big, and
the fix is to make issues smaller, not to raise the budget.

The implementer also has a turn budget: a project's own, else the factory's default. Its turn cap is
150% of its turn budget, rounded down, each time the factory starts or resumes it, and a start that
reaches the cap ends the run partway, with no PR. They're there for an agent that has gone off
course, so don't size an issue by them. A run's PR comment also lists each start that went past its
turn budget.

## An issue's title

An issue's title is a plain sentence that says what the work changes, such as "Keep each run's
transcripts in a run folder". A question issue's title is the question, ending in "?", such as
"Can a task issue's acceptance criteria list technical requirements?" The title doesn't name the
issue's kind, such as with "Question:", since its issue type does.

## Where an issue or a comment came from

An issue or a comment doesn't open with a line saying where it came from, such as "From an
interactive session on <date>".

*Why:* an issue an agent opened on its own judgment has the `agent-created` label. Every other
issue came from a person's session.

## Blocked-by links

Mark an issue on GitHub as blocked by another, of any kind, only when the other has to be done
before this one can start. An order that's only preferred isn't a block. A comment can say why an
issue waits, but the link has to be there too.

*Why:* a wait written only in a comment doesn't show on the issue's page or on the board.

## Issue types and labels

Every issue has exactly one issue type: Task, Bug, Question or Interactive. An agent sets it when
it opens the issue, such as with `gh issue create --type Task`. An issue an agent opens on its own
judgment also has the `agent-created` label.

A bug issue an agent opens from an item a run left on its PR also has one label that says which
kind of item the bug came from:

- `from-nit`: a finding marked a nit.
- `from-pre-existing`: a pre-existing finding, on a problem that was there before the run's work.
- `from-finding-to-check`: a finding to check.

A bug keeps the first of these labels it gets. No agent changes it, such as when the same bug is
seen again from another kind of item.

*Why:* the label says where the bug came from, which the owner uses to tune the factory's roles.

The factory adds the `factory` label to an issue when a run on the issue gets past its start
checks. The label marks the issues that have gone through the factory. No agent or person adds it
or removes it.

*Why:* the owner sees at a glance which issues have gone through the factory and which haven't. A
label an agent or a person added or removed would no longer show that.

## The board's statuses

The statuses the factory uses are on the board, and each status's description says what
it means. Read them there, and don't list them anywhere else.

## Moving an issue's status in a person's session

In a person's session, the agent moves the issue it works on to In development when it starts work
on it, and to In review when it opens the issue's PR. It does this without being asked. When the PR
merges and closes the issue, the board moves it to Done on its own.

When it moves an issue to In development, it also moves the issue's parent to In development, if
the parent is in Backlog or Ready. After that, only the owner moves the parent.

*Why:* the board is where the owner sees what's being worked on. Nothing else moves the issue to In
review when its PR opens, or its parent to In development. A parent left in Backlog gets lost there.
It moves only from Backlog or Ready, so it never overrides a status the owner set.

## Updating an issue

While a run on an issue is going, change the issue only by moving its status on the board and by
posting comments. Don't edit its title or body. Anything that comes up while the run goes, such as
why it stopped, goes in a comment. If the issue has to change, stop the run, edit the issue, and
start a new run.

*Why:* a run reads the issue when it starts, and nothing can tell it about a change after that.

The issue's run supervisor may edit the issue while its run goes. A run supervisor is the agent
that starts one issue's run and sees it through to merge. The issue orchestrator, a session the
owner gives a list of issues, starts one for each issue on the list.

*Why:* the run supervisor watches the run as it goes, as a person in a session would, so whether an
edit is worth making is its call.

An issue with no run going can be edited at any time. In a person's session, the agent edits it
when the owner asks, and adds the owner's decisions to it as "The owner's decisions" says.

## Closing an issue without a PR

Most issues close when a PR with `Closes` for them merges. When an issue is closed any other way,
pick the close reason that fits, and post one comment that says why:

- **Completed:** the work got done without a PR that closes the issue, such as in a PR that does
  only part of it. The comment links what did the work, such as "Done in #123."
- **Not planned:** the issue won't be done as written. It was replaced, folded into another issue
  or dropped, or it repeats another issue. The comment says why in one sentence, and links the
  issue that holds the work now, if there is one, such as "Replaced by #123, which checks the
  prompt against real bugs instead." When a bug issue is closed as not planned because the bug
  won't be fixed, the comment says why the bug's impact is acceptable.

Don't use GitHub's "duplicate" reason, since `gh issue close` can't set it.

*Why:* without the comment, nothing says where the work went. When an agent sees a bug again that
was closed as not planned, it reads the comment to tell whether the bug now matters in a way the
comment doesn't cover.

## A branch's name

In a person's session, the branch for an issue's work is named `issue-<number>-<slug>`, such as
`issue-123-run-transcripts`. A branch for work with no issue is named with the slug alone. A run
names its own branches.

*Why:* the name shows which issue a branch or a worktree is for, in a list of them.

## Deleting a branch on GitHub

An agent never deletes a branch on GitHub, such as a run branch or an acceptance branch, even one
that's no longer needed.

*Why:* GitHub holds the only copy of work that isn't merged yet. Everyone makes mistakes, agents
included, and a branch deleted there by mistake can't be got back.

## An issue's acceptance tests

An issue's acceptance tests, when it has any, are on a branch named `acceptance/issue-<number>`,
such as `acceptance/issue-123`. A run on the issue finds them there. `tests.md` says how they're
written.

The issue's run supervisor has the acceptance test writer, an agent it starts, write them just
before it starts the issue's run, and doesn't wait for the owner to agree on them. The owner sees
them in the run's PR, since the run copies them in. When the branch already has tests, such as ones
written in a session with the owner, the acceptance test writer keeps each one as it is, and adds
tests only for what they don't cover.

*Why:* tests written just before the run leave room to change the issues during the build, such as
splitting one into smaller issues. Waiting for the owner to agree on them would hold up every run.

To write them:

1. Start the branch from the latest default branch, or add to the branch if it's there.
2. Add the test files, and see each one fail, as `tests.md` says.
3. Commit them, and push the branch. Don't open a PR for it.

To fix a test before a run starts, push another commit to the branch. A run that has already taken
the tests sees the fix only in a continuation, a resume of the run that changes the work on its PR.
The continuation takes in each test file that the branch has added, changed or deleted since. A run
with no open PR can't be continued, so it needs a new run.

*Why:* a run copies in each file the branch adds, and nothing else, so the branch holds only the
tests.
The name is like a run branch's, such as `factory/issue-123-20261129-140000`: what the branch is
for, then the issue. It has no time, since an issue has one acceptance branch.

## A PR's title and description

These rules are for a PR an agent writes in a person's session. A PR the factory's code opens,
such as a run's PR, follows the requirements for it.

A PR's title is its issue's title. When the PR does only part of the issue, its title says what
the PR does.

The description's first line is `Closes #<number>`, on its own, with one such line for each issue
the PR closes. When the PR merges, GitHub closes each of those issues, and the board moves them to
Done. A PR that does only part of an issue puts `Part of #<number>` there instead, which closes
nothing. A PR with no issue has no such line. A PR can close a question issue, when the PR writes
the question's answer down.

After that line comes the summary. It says, in a few plain sentences, what the change does. Write
it for someone skimming the project's PRs, or reading a summary of the work that was merged. Don't
copy the issue's Do or its acceptance criteria into the description. The PR links to its issue, and
a copy drifts from it.

After the summary, the description has these two sections, in this order, each under a `##`
heading of that name. Each one is there only when it has something in it:

- **Decisions on open points:** each call the work made that the issue left open. A disagreement
  between a doc and the code that the owner chose to leave in place is one of them.
- **Different from the issue:** each place the work departs from the issue, including each change
  the issue didn't ask for.

Nothing else goes in the description, such as what the tests cover or which spec items changed,
since the diff shows those. Declined review findings go in a comment, as "A factory review of a PR
made outside a run" says.

*Why:* the owner remembers the session a PR came from. An agent that later has to work out what
happened and why has only the PR, and these two sections hold what the diff can't show.

## Merging a PR in a person's session

A project's default branch may require GitHub's merge queue. There, `gh pr merge` only adds the PR
to the merge queue, and GitHub merges it once the merge queue's own checks pass. So after
`gh pr merge`, wait until the PR's state is `MERGED` before doing anything that depends on it, such
as closing an issue. If the PR leaves the merge queue without merging, find out why, and tell the
owner.

*Why:* a PR in the merge queue can still fail a check and never merge. An issue closed before then
shows as done when its work isn't on the default branch.

Write the PR's number and the repo out in the command, such as
`gh pr merge 123 --repo owner/name`, never as shell variables.

*Why:* the factory's operations plugin reads the command before the shell fills in a variable. When
it can't tell which PR the command merges, it asks the owner, which holds up the work while the
owner is away.

## A factory review of a PR made outside a run

A PR made outside a run, such as in a person's session, can get the factory's review from the
review command. The agent that made the PR starts it, from any folder, with the factory's operations
plugin's `run-sfe`:

```bash
run-sfe --review <owner/name> <PR number>
```

It takes several minutes, so run it in the background. When it ends, it prints the findings for
the PR's author to answer, and posts the rest of the review as a comment on the PR.

Fix each finding it prints, or decline it with a reason, as the factory's implementer does. Push
the fixes to the PR's branch. Then post one comment on the PR that lists each finding you
declined, by its ID, such as `R1-2`, with the reason. Don't put the declined findings in the PR's
description.

*Why:* the comment sits right after the review it answers, so the owner reads each review and its
answer in order. The PR's description stays as its author wrote it.

It also prints each finding to check that the factory's fact checker couldn't settle, with what to
check. Try to settle each one with something you run or read, never with an argument alone, such
as by asking the owner, or with a call to Claude the owner approves. Once it's settled, fix it or
decline it as you do a printed finding. The reason you decline one with gives what you ran or
read, and what that showed. When you can't settle one, leave it for the owner, and list it in the
same comment, by its ID, with what you tried.

*Why:* the owner can make or approve what the fact checker can't, such as a call to Claude.

## The factory's plan of a draft blueprint's PR

A PR that changes one draft blueprint, and no other blueprint, can have the factory's planner
finish the blueprint, with the plan command. The PR's description names its issue on its first
line, as "A PR's title and description" says, since that's the issue whose body the planner gets.
The agent that made the PR starts the plan command, from any folder, with the factory's operations
plugin's `run-sfe`:

```bash
run-sfe --plan <owner/name> <PR number>
```

It takes several minutes, so run it in the background. When it ends, it prints whether the
blueprint is ready, and why not when it isn't. Once the planner has handed back a result, the
command pushes the planner's changes to the PR's branch, so pull them before you change the PR
again. It also posts a comment on the PR that says whether the blueprint is ready, and lists the
planner's decisions on the blueprint's open points, and the findings the planner declined or
didn't get.

When the blueprint isn't ready because the planner has questions for the owner, or the plan
reviewer didn't pass the PR's changes, take each question or reason to the owner. Add each answer
to the body of the PR's issue, as "The owner's decisions" says. Then run the plan command again.
When it aborted, or ended without planning, take its reason to the owner, and run it again once
the cause is fixed.

*Why:* the planner counts a choice as settled only where the docs, the factory's standards or the
owner's decisions in an issue settle it. An answer in a comment on the PR, or only in the session,
isn't one of them, so the next plan would ask again.
