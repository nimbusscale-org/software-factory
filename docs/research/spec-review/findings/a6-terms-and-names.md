# a6-terms-and-names: findings

Scope: F-SEC-1 and T-SEC-1, and every use of each term and named thing across both specs.

## Findings

### 1. "Doc standards" is used in TR-21 and TR-22 for the whole set of standards

- **Where:** T-SEC-1 "Doc standards" (technical-spec.md:12), TR-21 (technical-spec.md:206-208),
  TR-22 (technical-spec.md:283-285). Related: F-SEC-1 "Factory plugin" (functional-spec.md:19),
  AD-12 (technical-spec.md:86), AD-13 (technical-spec.md:93), AD-14 (technical-spec.md:97-102),
  FR-55 (functional-spec.md:355).
- **Label:** F7
- **Check:** One name for each thing: every use of a term's word has the term's meaning, and every
  word that names a thing is in Terms or carries a citation ("Names" in project-docs.md).
- **What's wrong:** The term says "Doc standards. The rules a project's docs are written and
  checked by." TR-21 limits each reviewer to "the factory's doc standards", and TR-22 does the same
  for the implementer. But the reviewers need the review rubric (AD-11, AD-15), and the implementer
  and quality reviewer need the test standards. Neither is a rule for docs. The code gives every
  role the whole standards skill (`Skill(software-factory:standards)` in
  `src/software_factory/roles/quality-reviewer.view.md:16`). So a builder going by the term would
  withhold the rubric from the reviewers. Around it, the same thing has three more names, none of
  them a term: "the factory's standards" (Factory plugin, AD-14), "the standards" alone (AD-12,
  AD-13, AD-14's Why), and "the GitHub standards" (FR-55's Why).
- **Suggested rewrite:** Add to F-SEC-1: "**Factory standards.** The factory's rules for a
  project's docs, code comments, tests, GitHub issues and PRs, and the rubric that reviewers label
  findings with." Then:
  - Factory plugin: "The Claude Code plugin that holds the factory standards."
  - TR-21 and TR-22: "the factory standards" in place of "the factory's doc standards".
  - AD-12, AD-13, AD-14: "the factory standards" in place of "the standards" and "the factory's
    standards".
  - FR-55's Why: "rewritten in the shapes the factory standards give for issues".
  - Keep "Doc standards" for TR-13, TD-9 and the Doc check script, which do mean the doc rules.
- **Why the rewrite fixes it:** TR-21 and TR-22 then give the roles what the code gives them and
  what AD-11 needs. One thing has one name, and the narrower term keeps its narrow meaning.

### 2. The four mark terms leave a gap, and two of them don't match the rubric

- **Where:** F-SEC-1 "Important finding", "Nit", "Pre-existing finding" (functional-spec.md:28-29,
  32-33, 36-37). Used by FR-23, FR-25, FR-27.
- **Label:** F7
- **Check:** One name for each thing (each use has the term's meaning), and No term states a rule:
  the definition has to say what the thing is, and nothing else holds which mark a finding gets.
- **What's wrong:** No requirement says which mark a finding gets. FR-27 only lists the marks, and
  the rubric's "From a label to a mark" points back to FR-27. So the terms are where the mark
  is defined. They don't fit together:
  - "Nit. A finding about a minor problem that the reviewed work adds". It leaves out "makes worse
    or exposes again", which "Important finding" has. A minor problem the work makes worse fits no
    mark: not a nit (the work didn't add it), not important (it's minor), not pre-existing (the work
    made it worse).
  - "Pre-existing finding. A finding about a problem that was there before the reviewed work"
    doesn't say "not a minor one". By the term, a minor older problem is a pre-existing finding, and
    FR-25 lists it on the PR. The rubric drops it instead ("a note about an older problem").
- **Suggested rewrite:**
  - "**Nit.** A finding about a minor problem that the reviewed work adds, makes worse or exposes
    again, such as code that could be cleaner, or a crash that only an unlikely input causes."
  - "**Pre-existing finding.** A finding about a problem, not a minor one, that was there before the
    reviewed work, and that the work doesn't make worse or expose again."
- **Why the rewrite fixes it:** Every finding then fits exactly one mark. The terms say the same
  thing as the rubric, so a reviewer built from the spec marks findings the way the rubric does.

### 3. "Owner" is used for the organization that owns the board

- **Where:** TD-14 (technical-spec.md:367), TD-20 (technical-spec.md:411-412). Less sure: AD-4's Why
  (technical-spec.md:49-50).
- **Label:** F7
- **Check:** One name for each thing: each use of a term's word has the term's meaning ("One meaning
  for each term" in project-docs.md).
- **What's wrong:** F-SEC-1 defines "Owner. The person the factory does a project's work for." TD-14
  says "the issue types of the board's owner", and TD-20 says "its owner's issue types". There,
  "owner" means the GitHub organization that owns the board, as TD-20's own Why says. A reader of
  TD-14 alone could take it for the person. In AD-4's Why, "shows the owner how such a workflow
  looks" and "drew the owner to TypeScript" are about the person who builds the factory. That isn't
  quite the term's meaning either, though today it's the same person. I'm less sure that one
  matters.
- **Suggested rewrite:** TD-14: "and the issue types of the organization that owns the board".
  TD-20: "leaves the board's own settings, and the issue types of the organization that owns the
  board, to the code TD-14 names". AD-4: raise with Joe whether "the owner" there means the owner
  in the term's sense.
- **Why the rewrite fixes it:** "Owner" then means only the person, everywhere.

### 4. "Factory version" holds a rule that no requirement holds

- **Where:** F-SEC-1 "Factory version" (functional-spec.md:20-21). Depends on it: FR-45's Why
  (functional-spec.md:290).
- **Label:** F8
- **Check:** No term states a rule. If a part of a definition is something the app must do, and no
  requirement holds it, it's a missing requirement ("The Terms section" in specs.md).
- **What's wrong:** The term says the version is "named for the commit of the factory's repo it's
  built from". That's a choice the implementation loop has to carry out: it has to find the commit
  and record it. The factory could name versions by a release tag instead. No requirement holds the
  choice. FR-45's Why ("the factory version names only the checkout's commit") leans on it.
- **Suggested rewrite:** "**Factory version.** The version of the factory that a run uses." Add a
  requirement to F-SEC-6, such as: "**FR-77.** The implementation loop shall name a factory version
  by the commit of the factory's repo that the factory is built from." FR-45's Why can then cite
  FR-77.
- **Why the rewrite fixes it:** The naming rule gets an ID that a test can name. The term no longer
  has to change if the rule changes.

### 5. "Role" copies AD-3's rule

- **Where:** T-SEC-1 "Role" (technical-spec.md:17).
- **Label:** F8
- **Check:** No term states a rule. A term for a part an architecture decision created names its
  main job, and a part that copies the decision's details is a problem ("The Terms section" in
  specs.md).
- **What's wrong:** "Role. An agent that the workflow starts to do one task in a run". "That the
  workflow starts" is AD-3's rule ("The workflow starts every role"). If AD-3 let the implementer
  start its own quality reviewer, the quality reviewer would still be a role, and the term would be
  wrong. The main job comes from AD-2: a role is a step of a run done by an agent.
- **Suggested rewrite:** "**Role.** An agent that does one step of a run, or of the review command."
- **Why the rewrite fixes it:** It names only what a role is. Who starts it stays in AD-3.

### 6. "SFE" says more than its main job (unsure)

- **Where:** T-SEC-1 "SFE" (technical-spec.md:20-21).
- **Label:** F8
- **Check:** No term states a rule, the same rule as finding 5.
- **What's wrong:** I'm not sure this one is a problem. The first sentence, "The container a run, or
  a use of the review command, happens in", is the main job. The second, "It holds the factory, and
  the copies of the project's repo", says what goes where. AD-12's Why assumes the factory is in the
  SFE, so this sentence would change if that design changed. It also uses "copies" alone, which
  stands for both the working copy and the review copies (see finding 8).
- **Suggested rewrite:** "**SFE.** The container a run, or a use of the review command, happens in."
- **Why the rewrite fixes it:** The term keeps only the main job.

### 7. "Session" is a technical term, but the functional spec uses it

- **Where:** T-SEC-1 "Session" (technical-spec.md:19). Used in FR-46 (functional-spec.md:275), FR-47's
  Why (:310), FR-50's Why (:332) and FR-55's Why (:356).
- **Label:** N6
- **Check:** Each term is in the right spec's Terms section. The functional spec "also holds the
  terms a user would recognize" ("Functional spec" in specs.md).
- **What's wrong:** FR-46 asks for "the tokens its session had used". So the word is part of a
  requirement the owner sees. Its definition lives only in the technical spec, which a reader of
  the functional spec has no reason to open.
- **Suggested rewrite:** Move "Session" from T-SEC-1 to F-SEC-1, with the same wording.
- **Why the rewrite fixes it:** A reader of FR-46 finds the word in the functional spec's own Terms.

### 8. The functional spec names the run branch and the working copy in other words

- **Where:** FR-34 (functional-spec.md:191-192), FR-38's Why (functional-spec.md:78). Terms: "Run
  branch" (technical-spec.md:18), "Working copy" (technical-spec.md:23).
- **Label:** N6
- **Check:** One name for each thing. Never use a shared word alone. Each term is in the right
  spec's Terms section.
- **What's wrong:** FR-34 says "put the run's work on a branch on GitHub". That branch is the run
  branch ("The git branch that holds a run's work"), and TR-19 deletes it "both on GitHub and on
  the machine". FR-38's Why says "a run commits every change in its copy of the repo". That's the
  working copy. "Copy" alone is a word two names share (review copy, working copy), and "branch"
  alone is shared by acceptance branch and run branch. Both things show up in what the owner sees,
  so their terms belong in the functional spec.
- **Suggested rewrite:** Move "Run branch" and "Working copy" to F-SEC-1. FR-34: "...the
  implementation loop shall put the run's run branch on GitHub." FR-38's Why: "a run commits every
  change in its working copy, so such a file would be committed with the run's work."
- **Why the rewrite fixes it:** Each thing has one name in both specs, and the shared words aren't
  used alone.

### 9. "Run", "Project", "Workflow" and "Reviewer" are used with other meanings

- **Where:** CS-4's Why (technical-spec.md:134), TD-16 (technical-spec.md:387), TD-17
  (technical-spec.md:394), FR-51's Accepted gap (functional-spec.md:338), CS-6's Why
  (technical-spec.md:145).
- **Label:** N6
- **Check:** One name for each thing: every use of a term's word has the term's meaning, or no
  reader could take it for the term.
- **What's wrong:**
  - CS-4: "its result can change from one run to the next" means one time a test runs, not a Run.
  - TD-16: the GitHub Actions workflow makes its token "on each run". A reader could take that for
    each factory run.
  - TD-17: "Its only permissions are the organization's projects, read and write". That's GitHub's
    Projects permission (the boards), not the factory's projects (software with its own repo).
  - FR-51: "a private repo's workflows can't read the organization's secrets". "Workflow" is a term
    for the factory's own code. FR-60 gets it right with "GitHub Actions workflows".
  - CS-6: "shows in the PR's diff as text a reviewer can read". "Reviewer" is the quality reviewer
    or the doc reviewer. The PR's diff is read by whoever reviews the PR, often the owner. Which one
    is meant isn't clear.
- **Suggested rewrite:** CS-4: "its result can change from one time to the next". TD-16: "which it
  makes each time it runs". TD-17: "Its only permissions are the organization's project boards,
  read and write, and issues, read." FR-51: "a private repo's GitHub Actions workflows". CS-6: "as
  text that whoever reviews the PR can read" (or "the owner", if that's what's meant).
- **Why the rewrite fixes it:** Each term's word keeps the one meaning its term gives it.

### 10. "Command" names the run's command with no term, and also means a shell command

- **Where:** FR-1 (functional-spec.md:58), FR-32 (:100), FR-5 (:106), FR-44 (:282). Shell command
  uses: FR-39's Accepted gap (:264), TR-18, TR-28, TR-29, TD-23.
- **Label:** N6
- **Check:** Every word that names a thing is in Terms or carries a citation. Never use a shared
  word alone.
- **What's wrong:** "Review command" is a term, but the command that starts a run isn't. FR-1 calls
  it "the implementation loop's command". FR-5 and FR-44 call it "the command" alone, though two
  commands have names. And "command" also means a shell command an agent runs.
- **Suggested rewrite:** Add to F-SEC-1: "**Run command.** The factory's command that starts a run
  on an issue." (or whatever name the code uses). FR-1: "When the run command is called with...".
  FR-5: "When the run command or the project sets fewer than 1 round". FR-32: "the number of rounds
  the run command sets". FR-44: "what the run command was called with".
- **Why the rewrite fixes it:** The command gets one name, and the bare word is left for shell
  commands.

### 11. "Label" means two things, and neither is a term

- **Where:** FR-52 (functional-spec.md:343), TD-14 (technical-spec.md:368) for GitHub's issue
  labels. AD-11 (technical-spec.md:54-58), AD-15 (:105-111), TD-12's Why (:281) for finding labels.
- **Label:** N6
- **Check:** One name for each thing. Every word that names a thing is in Terms or carries a
  citation.
- **What's wrong:** FR-52's "the factory's labels" and TD-14's "labels in the factory's config" are
  GitHub issue labels. AD-15's "one set of labels" and TD-12's "can't be taken for a label" are the
  rubric's labels for findings. Both are named things, and both are written as the bare word.
- **Suggested rewrite:** Add to T-SEC-1: "**Finding label.** A name for a kind of problem, which a
  reviewer gives each finding." Use "finding label" in AD-11, AD-15 and TD-12. Write "issue labels"
  in FR-52 and TD-14.
- **Why the rewrite fixes it:** Each kind of label has its own name.

### 12. TR-10 and TR-20 use "mark" for something other than FR-27's marks

- **Where:** TR-10 (technical-spec.md:262), TR-20 (:267-268). FR-27 (functional-spec.md:126) sets
  the marks; AD-11's Why (technical-spec.md:56-57) calls them "the marks".
- **Label:** N6
- **Check:** One name for each thing: a word that names a set means only that.
- **What's wrong:** FR-27 gives each finding one of four marks. TR-10 says "mark each declined
  finding as declined", and TR-20 says "mark each finding ... as not given to the implementer". A
  reader can take "declined" for a fifth mark, put in place of the finding's real one.
- **Suggested rewrite:** TR-10: "The findings from earlier rounds that a reviewer gets shall say of
  each declined finding that it was declined, with no reason." TR-20: "...shall say of each finding
  the implementer didn't get that it wasn't given to the implementer."
- **Why the rewrite fixes it:** "Mark" keeps the one meaning FR-27 gives it.

### 13. "Round" says one review, while each reviewer has a review of its own

- **Where:** F-SEC-1 "Round" (functional-spec.md:47). Uses of "review" for one reviewer's part:
  TR-23 (technical-spec.md:216), FR-63 (functional-spec.md:293-298).
- **Label:** N6
- **Check:** One name for each thing: each use of a word in a term has one meaning.
- **What's wrong:** "Round. One review of a run's work". FR-61 has every reviewer review in every
  round, and FR-24 talks of "a round's review", so "review" there means all the reviewers together.
  But TR-23 says "When the quality reviewer's review starts", and FR-63 keeps what "each reviewer
  handed back from each review". There, a review is one reviewer's. Read with that meaning, the
  Round term says a round has only one reviewer.
- **Suggested rewrite:** "**Round.** One review of a run's work by the reviewers, and any answer the
  implementer gives to the review's findings."
- **Why the rewrite fixes it:** The term no longer reads as one reviewer per round, whichever sense
  of "review" the reader brings.

### 14. A run's PR has a second name, and one of its comments has none

- **Where:** FR-28 (functional-spec.md:170), FR-76 (:177). TR-20's Why (technical-spec.md:272).
- **Label:** N6
- **Check:** One name for each thing.
- **What's wrong:** Most items say "a run's PR" or "its PR". FR-28 and FR-76 say "the issue's PR"
  for the same PR. An issue can have several runs (TR-19), so "the issue's PR" doesn't say which
  one. TR-20's Why says "the PR's comment", but FR-25, FR-30, FR-72, FR-73 and FR-75 each post a
  comment on the PR.
- **Suggested rewrite:** FR-28: "...show on the board that the run's PR is ready for the owner."
  FR-76: "...says the run's PR waits on the owner...". TR-20's Why: "so the comment FR-25 calls for
  lists the same problem twice."
- **Why the rewrite fixes it:** One PR, one name, and the comment is named by the item that makes
  it.

### 15. Spec, blueprint and docs name things but have no term

- **Where:** F-SEC-1 "Factory" (functional-spec.md:18), "Doc reviewer" (:14). FR-19 (:215-216),
  FR-20 (:219), FR-21 (:227), FR-35 (:63), FR-61's Why (:123), TR-21 (technical-spec.md:206).
- **Label:** N6
- **Check:** Every word that names a thing is in Terms or carries a citation.
- **What's wrong:** The specs use "functional spec", "technical spec", "spec", "blueprints", "doc
  item" and "the docs" as names of things in a project's repo. None is in Terms, and the functional
  spec can't link to the doc standards. It's also unclear whether "the docs" includes code comments.
  The review rubric says code comments are part of the docs, but FR-20 ("a point the issue and the
  docs left open") doesn't say.
- **Suggested rewrite:** Add to F-SEC-1: "**Spec.** A project's functional spec or technical spec."
  "**Blueprint.** A doc in a project's repo that plans how to build part of it." "**Docs.** A
  project's specs and blueprints." Whether docs include code comments is a question for Joe. Don't
  add it until he says.
- **Why the rewrite fixes it:** Each of these words gets one home a reader can find.

### 16. "Dropped candidate" is used by no spec item, while "candidate" alone has no term

- **Where:** F-SEC-1 "Dropped candidate" (functional-spec.md:16). AD-11's Why (technical-spec.md:57),
  TR-23's Why (:219).
- **Label:** N6
- **Check:** One name for each thing: every word that names a thing is in Terms. Would a
  first-time reader do anything differently if it were gone?
- **What's wrong:** No item in either spec uses "dropped candidate". The code uses it
  (`DroppedCandidate` in the quality reviewer's result schema), so CS-5 needs it to stay. But AD-11
  and TR-23 use "candidate" alone, for a possible problem a reviewer checks, and that word has no
  term.
- **Suggested rewrite:** Add "**Candidate.** A possible problem that a reviewer looks into before
  it decides whether to report it as a finding." Change "Dropped candidate" to "A candidate that the
  reviewer didn't report as a finding, such as one whose claim turned out to be false."
- **Why the rewrite fixes it:** The word AD-11 and TR-23 use gets a home, and the two terms share it
  the way the standards ask.

### 17. Dust Law and road-trip-agent are named with no term

- **Where:** AD-11 (technical-spec.md:53, :57), TD-13 (:358-360).
- **Label:** N6
- **Check:** Every word that names a thing is in Terms or carries a citation.
- **What's wrong:** AD-11 says the quality reviewer was "started from road-trip-agent's reviewer".
  TD-13 meets FR-1 "for Dust Law". A first-time reader can't tell what either one is.
- **Suggested rewrite:** Add to T-SEC-1: "**Dust Law.** A project the factory runs on." In AD-11,
  write "started from the reviewer of road-trip-agent, an earlier project" (or add a term).
- **Why the rewrite fixes it:** Each item can be read alone.

## Notes for the curator design

- Checking "one name for each thing" over a whole doc meant grepping for every word, not just the
  terms a change touched. A curator needs a list of the words to grep, since most problems here
  were words that aren't terms at all ("command", "label", "mark", "candidate").
- The standards say how to handle two names that share a word. They don't say what to do when one
  plain word, such as "command" or "label", means two things and neither meaning is a term.
- It's unclear whether a term that only the code and the standards use, like "Project contract" or
  "Dropped candidate", belongs in Terms. CS-5 implies yes, but "would a reader do anything
  differently if it were gone?" implies no.
- The mark terms (finding 2) could only be checked against the review rubric, which sits outside
  the specs. A curator needs to read the standards files whose rules the specs depend on, not just
  the specs.
- "Each term is in the right spec" depends on what the owner would recognize. The owner is a
  developer, so almost any term could pass. The standards give no test for it.
