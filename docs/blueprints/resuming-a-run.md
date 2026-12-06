---
status: active
retired:
issues: [522, 523, 524, 525, 526, 527]
---

# Resuming a run

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the resume of a run that stopped partway: F-SEC-11 and T-SEC-15, TD-381-1 and TD-381-2,
and the spec changes under "Spec changes the build makes". It also plans the change to the run
supervisor's instructions, so the run supervisor resumes a run when it should.

## Why

A run stops partway in two ways. It ends with an error, such as when an agent hits the usage limit
of the owner's Claude subscription. Or its machine stops, such as in a power outage. Either way, the
work the run did is lost today, and a new run does it again. A resume carries the run on from where
it stopped, as many times as it stops (FR-381-12).

## What's settled

These hold for every phase.

- **A resume carries on the same run.** It uses the stopped run's run folder, its run branch
  (FR-381-3) and its copies. It makes no new run folder and no new run branch. The run folder then
  holds the whole run's records, across each resume, such as each agent's start in `agents.jsonl`
  (FR-46).
- **The command.** `tools/run-sfe.sh --resume <owner/name> <issue number>` resumes the issue's
  newest run on the machine (FR-381-1). It finds the run by its run folder. It takes `--env`, as a
  run does. It refuses to be given with `--factory`, `--image`, `--review`, `--plan` or
  `--entrypoint`, and says so, since a resume uses the run's own image (TD-381-5) and the
  implementation loop's command.
- **Who decides to resume.** The run supervisor, or the owner, decides whether to resume a run.
  `--resume` refuses only in the cases F-SEC-11 and TR-381-5 give, and resumes any other run that
  it can. A refused run can be resumed too.
- **A run still ends on the usage limit,** as any job that aborts does (FR-80). The workflow doesn't
  wait for the limit to reset. It says which limit it hit and when it resets (FR-381-11). The run
  supervisor waits, and resumes the run, as phase 10 says.
- **Only on the machine the run ran on.** A resume needs the run folder and the copies, which are
  only on that machine.
- **Only runs are resumed.** The review command and the plan command aren't, and their copies stay
  in the SFE, as they do today.

## Spec changes the build makes

These spec items wait for the phase that builds them, since the code and the docs cite the items
they replace, and those citations move in the same change as the code.

Phase 4 replaces TR-8 with the two requirements below, in T-SEC-10, and adds the second one to the
requirements TD-381-1 says it meets. Each gets its ID from phase 4's issue, as new items do.

The first: "When a run opens its PR, or is refused, the workflow shall remove the run's copies."

The second: "When a run ends after the admission phase without opening its PR, the workflow shall
keep the run's copies." Its Why: a resume needs them, for the reason TR-381-5 gives. Its accepted
gap: the copies of a run that's never resumed stay on the machine until the owner deletes them.
Some of their files belong to the roles' users (TD-32), so deleting them by hand can need root.
This is accepted because few runs stop partway.

Each citation of TR-8 moves to the one of the two that fits it. TR-8 is cited in the code, the
tests, `docs/factory-overview.html`, and the retired blueprints `implementation-loop.md` and
`running-on-a-project.md`.

Phase 9 replaces TR-23, TR-51, TR-439-2 and TR-381-8 with one requirement, in T-SEC-4, which gets
its ID from phase 9's issue: "When the workflow starts or resumes a role whose shell isn't limited
to set commands, the role's copy shall hold the environment the project setup builds." Its Why is
TR-381-8's. TR-381-8 holds the part of it that resumes need until then, since it replaces no item
and nothing cites it yet.

Each citation of the four items moves to the new one. TR-23, TR-51 and TR-439-2 are cited in the
code, the tests, the fact checker's and the fix validator's prompts,
`plugin/skills/standards/project-contract.md`, `docs/factory-overview.html`, and the retired
blueprints `doc-reviewer.md` and `fact-checker.md`. The project contract's text about `make setup`
in the quality reviewer's copy then covers each such role, and a resumed run.

## How a resumed run carries on

What the phases build to. Each part names the phase that builds it.

### The image a run used

Phase 1 builds it, from TR-381-6.

- `tools/run-sfe.sh` reads the ID Docker gives the image once, after any build of it. It starts the
  SFE from that ID, not from the image's name, and reads the image's labels, such as its factory
  version and its user ID, from that ID too. So the image that runs is the one it records, even when
  another `tools/run-sfe.sh` builds a new image under the same name at the same time.
- It records the ID in `run.json`, next to the image's name it already records, such as
  `software-factory-sfe:latest`.

### The usage limit

Phase 2 builds it, from FR-381-11.

- The Agent SDK sends a rate limit event among a session's messages. It gives the limit's type,
  such as the 5-hour limit or a weekly limit, its status, and when it resets.
- When a session the workflow runs ends with an error after a rate limit event whose status says
  the limit was reached, the reason its job aborts with names the limit, by the type the event
  gives, and when it resets, as a time in UTC. That holds for each role's session, and for each of
  the comment check's calls.
- The record of how the run ended (FR-429-2) also holds the limit's type and its reset time, as
  fields of their own, when the run ended on the usage limit. `--wait-for-reset` reads them there.

### The copies folder

Phase 3 builds the folder in `tools/run-sfe.sh`. Phase 4 puts the run's copies in it.

- `tools/run-sfe.sh` makes a holder folder for each run's copies, next to the run folder
  (TD-381-1). Its name is the run folder's name with `-copies` after it, such as
  `20261127T143000Z-nimbusscale-dust-law-1-copies`. Only the owner can open it, as for the run
  folder (FR-91). The roles' users have IDs that other people on the machine can have, so the holder
  is what keeps them out of the copies.
- The holder holds one copies folder. `tools/run-sfe.sh` mounts only the copies folder in the SFE,
  at one fixed path, the same for every run and every resume. In the SFE, each role's user reaches
  its own copies through it, through each copy's group, as TD-32 has it in the SFE today.
- It makes no holder for the review command or the plan command.
- The workflow puts each of a run's copies in the copies folder, at a path that names its job
  (TD-381-2), such as the working copy, or the round and the reviewer a review copy is for. A copy's
  path is never a temporary folder's random name. Each job still gets a copy of its own (TD-23).
- A copy other than the working copy is still removed when its job finishes, as today. The two
  requirements under "Spec changes the build makes" are about the copies a run has when it ends.
- When the run opens its PR or is refused, the workflow empties the copies folder, each copy as its
  role's user, as it removes a copy today. The workflow can't remove the folder itself, since it's
  a mount.
- So `tools/run-sfe.sh` runs Docker as a child, in place of handing the shell over to it. It passes
  SIGINT and SIGTERM on to Docker, so stopping the script still stops the SFE. Once Docker ends, the
  script removes the holder when its copies folder is empty, whatever Docker's exit code was. It
  then exits with Docker's exit code.

### The job list

Phase 5 builds it. It holds the records TD-381-4 calls for.

- It's one file in the run folder, with one JSON object a line. The workflow adds each line as it
  happens, as it does for `agents.jsonl`.
- Its first line, written before the workflow clones the project's repo, names the run branch. A
  resume that runs the admission phase again then uses the same name (FR-381-3), and `--resume`
  looks for the run's PR by it.
- It has two other kinds of line:
  - **A start.** A role's job starts a new session: the job, the session's ID, and the path of its
    copy in the copies folder. The workflow picks the session's ID itself, with the Agent SDK's
    `session_id` option, and writes the line before the role starts. A role that stops before its
    result leaves no session ID in `agents.jsonl` (FR-46), so without this line a resume couldn't
    find its transcript. A job that resumes a session the run already started, such as the
    implementer's answer to the round (TD-3), gets no start, since the session's own start names it.
  - **A finish.** A job finishes: the job, and what it handed back.
- A line names what it's for by its kind and its count. The kind is one of those listed below, such
  as the implementer, the check step or the quality reviewer. The count is its place among the
  run's lines of that kind, in the order the workflow's code calls them. Jobs that run at the same
  time, such as the reviewers (TD-22), are of different kinds, so their counts don't depend on which
  one ends first.
- A finish holds everything the workflow's code reads from the job after it. That includes each
  commit the job made, and the commit it started from. The workflow reads no such fact from a copy
  when it runs its code again (TD-381-6), since a later job can have changed the copy, such as the
  working copy's last commit.
- These get a finish:
  - **The admission phase,** once, as a whole, when it ends without refusing the run. The finish
    holds what the phase read: the issue, the project's settings, the acceptance tests, the commit
    the run branch starts from, and the working copy's path in the copies folder.
  - **The steps that start the implementation phase:** the `factory` issue label (FR-429-1), the
    parent issue's move (FR-157), the issue's move (FR-11), and the commit of the acceptance test
    files (FR-67).
  - **Each start or resume of the implementer,** with its result and the commit of its changes
    (TD-8).
  - **Each check step,** with what failed and its output.
  - **The comment check,** with each code comment it flagged.
  - **Each reviewer's review,** **the fact checker's check** and **each fix validator check.**
- A finish is the last thing its job writes. It comes after the job's commit, and after its lines in
  the run folder's other lists (FR-46, FR-63, FR-444-7, FR-448-2). A stop between them runs the job
  again in a resume, and can leave a second line for it in another list. That's accepted, since the
  gap is a few milliseconds long.
- The workflow checks each line against its schema when it reads the list (TR-14). A last line that
  a machine stop cut off counts as not written. Any other line that doesn't fit ends the resumed
  run.

### `--resume` in `tools/run-sfe.sh`

Phase 6 builds it.

- **Finding the run.** It finds the issue's runs in the folder that holds the run folders (FR-39),
  by each run folder's `run.json`. A run of the issue has no entrypoint, and its arguments are the
  repo and the issue number. The newest run is the one that started last. It doesn't go by the run
  folder's name, since a repo's owner or name can hold a hyphen, so two repos can give the same name.
- **Refusing.** It refuses with every reason that holds (FR-381-7), and changes nothing:
  - The issue has no run on the machine (FR-381-4). It then checks nothing else.
  - The run opened its PR (FR-381-13). It counts the run as having opened one when its recorded end
    says so, or when GitHub has a PR, in any state, whose head is the run's run branch. The second
    check covers a run that stopped after it opened its PR and before it recorded its end, which
    takes several calls to GitHub. When it can't ask GitHub, it ends with the reason, and changes
    nothing.
  - An SFE that runs it is still going (FR-381-5). `tools/run-sfe.sh` gives each SFE's container a
    label that names its run folder, for runs, the review command and the plan command alike.
    `--resume` looks for a running container with the run's label.
  - Its factory version ends in `-local`, so it used a checkout of the factory's repo (FR-381-6,
    TD-25).
  - A copy that a resumed agent worked in isn't in its copies folder (TR-381-5). Those are the
    working copy, when the job list has the admission phase's finish, and the copy of each start
    that has no finish.
  - The run's factory code isn't on the machine (FR-381-14): `run.json` records no image ID, or
    the image with that ID is gone.
  - The run folder has no job list, so TD-381-6 can't hold. A run started while only some of phases
    1, 3 and 5 had merged is one, and this refusal ends with the build. So is a run that stopped
    before it wrote its job list, which did no work a new run would do again.
- **The copies folder.** When the run's holder or its copies folder isn't there, such as for a
  refused run, `--resume` makes them again, with the modes a run gets. Docker would otherwise make
  the mounted folder as root, which the SFE's user can't write in, and the holder wouldn't keep
  others out.
- **Recording the resume (FR-381-10).** It adds a line to a list of the run's resumes in the run
  folder. The line holds when the run was resumed, and the end the run had before it, or none when
  its machine stopped. It moves that end out of the file that records how the run ended. So that
  file holds only the run's last end (FR-429-2), and holds none while a resumed run goes, as for a
  run that's going.
- **Starting the SFE.** It starts the SFE from the image whose ID `run.json` records (TD-381-5). The
  SFE gets what the run had: the run folder and the copies folder at the same paths, the run
  folder's name, and the factory version from the image's label. It runs the implementation loop's
  command with the run's repo, its issue number, and a `--resume` option. The workflow reads which
  run it carries on from the run folder, mounted where a run's always is.
- **`--wait-for-reset`.** `tools/run-sfe.sh` takes this option for a run and for a resume. When the
  run's recorded end says it ended on the 5-hour limit, the script waits, once the SFE has ended,
  until a minute after the limit resets, and then exits as it would have. It waits for no other
  limit, since another limit can reset days later. The run supervisor gives it, so it makes no model
  call before the limit resets: its own calls draw on the same subscription, and would fail until
  then.

### Resuming an agent from its transcript

Phase 7 builds it, from TD-381-3 and TR-381-4.

- The workflow puts the session's files from the run folder back where the role's Claude Code keeps
  them: in the role user's Claude Code config folder, under the project key of the copy's path. They
  are the session's transcript, its subagents' transcripts, and its tool results. The workflow
  writes them as the role's user, since only that user can open its home (TD-32). It leaves out a
  last line that a machine stop cut off. Then it resumes the session as it does within a run (TD-3).
- The transcript store still gives the Agent SDK no session to load, for the reason the comment on
  its `load` gives.
- Claude Code finds the session under the same project key, since the copy is at the same path
  (TD-381-2).
- The resumed session's new lines go on in the same transcript in the run folder (FR-40).
  `agents.jsonl` gets a line for the resume, marked as resumed (FR-46).
- **The message (TR-381-4).** The first message each agent gets in a resumed run's SFE starts with
  the notice TR-381-4 gives. For an agent whose job didn't finish, the notice asks it to carry on
  its task and hand back its result. When its session's transcript doesn't hold that job's own
  message, such as when the machine stopped as the workflow sent it, the message holds it too. For
  an agent resumed later in the run, such as the implementer after the round (TD-3), the notice comes
  before that job's own message.

### Carrying on from the job list

Phase 8 builds it, from TD-381-6. Phase 9 adds the environment.

- A job with a finish, which TD-381-6 doesn't run again, changes nothing. It makes no commit, adds
  no line to the run folder's lists, makes no change on GitHub and starts no role.
- The first job with no finish carries on, as one of these:
  - **A role's job whose session has a transcript in the run folder.** The session is the one the
    job's start names, or, for a job that resumes a session, the one that session's start names.
    The workflow resumes that session (TD-381-3), as "Resuming an agent from its transcript" says.
  - **A role's job whose new session never started,** since it has no start, or its session's
    transcript has no line. The workflow starts the role, as the run would have. When the job's
    copy isn't the working copy, the workflow first makes the copy again from its start, since
    whatever the stop left in it is half made.
  - **A job of the workflow's own code,** such as the check step or the comment check. It runs again
    from its start.
- The jobs after it run as in any run. The workflow's code counts the check step's tries (FR-163) as
  it goes, so the tries that finished jobs used still count. A resume then gives no more tries than
  the run had left.
- When the run stopped during its round, each reviewer whose review has a finish keeps it. Each
  other reviewer carries on, and they run at the same time, as in any round (TD-22).
- A fix validator check that stopped partway goes on in its session. That keeps TR-439-4, since the
  check started in a new session.
- **A run with no finish for its admission phase,** one refused or one whose machine stopped before
  the phase ended. The resumed run removes the working copy, if it's there, and runs the admission
  phase again from its start, in a new clone.
- **A run whose admission phase had ended** counts as admitted from the resume's start. So an error
  before the resumed run carries on any job ends it without a PR (FR-13, FR-14), not as refused,
  since the run was never refused.
- **The board.** As the resume starts, before any job, a run whose admission phase had ended moves
  the issue to In development (FR-381-9). When the admission phase runs again, FR-11 moves it as the
  implementation phase starts, and a refusal leaves the board as it is (FR-514-1).
- **The commit a stopped run made.** A run that ends partway commits the changes no result holds,
  with a fixed message (TD-9), and pushes the run branch (FR-34). The resumed run keeps that commit,
  and its next push adds to it. So the run branch on GitHub is never rewritten. A machine stop makes
  no such commit, and its changes stay in the working copy, not committed. Either way, a job of the
  implementer counts its changes from the commit it started from, not from the working copy's last
  commit. So a result whose changes are all in that commit still changes files (TR-35), and still
  goes through the check step (FR-162). The review diff (TR-3) then holds the same changes as it
  would with no stop.
- **The environment,** which phase 9 adds (TR-381-8). As the resume starts, before any job, a run
  whose admission phase had ended runs the project setup in the working copy, as the implementer's
  user (TD-33). The run ends when it fails (TR-381-7). Each other copy whose role is resumed gets
  the project setup before the role resumes, when the role's shell isn't limited to set commands.
  TR-34, TR-52 and TR-439-3 abort the job when it fails.

## Still open

- The code design of each phase.

## Phases

Phases 1, 2, 3 and 5 can be built at the same time. Phase 4 needs phase 3. Phases 4 and 5 change
some of the same code, so the second of them to merge takes the first one's changes in. Phase 6
needs phases 1, 2, 3 and 5. Phase 7 needs phase 4. Phase 8 needs phases 5 and 7, and phase 6 for a
whole resume to try. Phase 9 needs phase 8. Phase 10 needs phases 6, 8 and 9.

### Phase 1. Record the image a run used

- Start the SFE from the image's ID, and record the ID in `run.json`, as "The image a run used"
  says.
- Add the ID to the README's list of what the run folder holds.

Done when a new run's `run.json` holds the ID of the image its SFE ran.

### Phase 2. Say which usage limit a run hit

- Give the limit and when it resets in the reason a job aborts with, and in the record of how the
  run ended, as "The usage limit" says.

Done when a run that hits the usage limit ends with a reason that names the limit and when it
resets, and records both in its run folder.

### Phase 3. The copies folder in `tools/run-sfe.sh`

- Make the holder and its copies folder for each run, mount the copies folder, run Docker as a
  child, and remove the holder once its copies folder is empty, as "The copies folder" says.
- Add the holder to the README's account of the run folder.

Done when each run gets a copies folder at the fixed path in its SFE, and a run that leaves it
empty leaves no holder behind.

### Phase 4. Keep a run's copies on the machine's disk

- Put each of a run's copies in the copies folder, at a path that names its job, as "The copies
  folder" says.
- Keep the copies when a run ends without a PR, and remove them when it opens its PR or is refused.
  Replace TR-8 with the two requirements under "Spec changes the build makes", and move each
  citation of TR-8.
- Change the code comment that says a role's changes not yet committed would be lost with the SFE,
  since the working copy now outlives it.

Done when a run that ends without a PR leaves its working copy, and the copy of each job that
didn't finish, in its copies folder.

### Phase 5. Record each job in the job list

- Pick each new session's ID in the workflow, and write the job list, as "The job list" says.
- Add the job list to the README's list of what the run folder holds.

Done when a run's job list names its run branch, and holds a start for each role's new session and
a finish for each job that finished, with what it handed back.

### Phase 6. `--resume` in `tools/run-sfe.sh`

- Add `--resume`, as "`--resume` in `tools/run-sfe.sh`" says, with its refusals, its record of the
  resume, the copies folder it makes again when it's gone, and the SFE it starts.
- Give each SFE's container the label that names its run folder.
- Add `--wait-for-reset`.
- Say in the script's top comment and in the README how to resume a run, and add the list of
  resumes to the README's list of what the run folder holds.

Done when `--resume` refuses in each case F-SEC-11, TR-381-5 and the job list give, with every
reason that holds. Otherwise it starts the run's image with the run's folders, made again with
their modes when they're gone, and the `--resume` option. `--wait-for-reset` waits after a run that
ended on the 5-hour limit.

### Phase 7. Resume an agent from its transcript in a new SFE

- Put a session's files back from the run folder, and resume the session, as "Resuming an agent
  from its transcript" says.
- Give the resumed agent the message TR-381-4 gives.

Done when an agent whose SFE was thrown away resumes its session in a new SFE, from its transcript
in the run folder and its copy at the same path.

### Phase 8. Carry on a resumed run

- Take the `--resume` option in the implementation loop's command, and carry the run on from its job
  list, as "Carrying on from the job list" says (TD-381-6, FR-381-2, FR-381-3, FR-381-12).
- Move the issue to In development as the resume starts (FR-381-9).
- Count a job of the implementer's changes from the commit it started from.

Done when a run that stopped at any job, on an error or with its machine, carries on from that job
when it's resumed, and a resumed run that stops again can be resumed again.

### Phase 9. The project setup in a resumed run

- Run the project setup in the working copy as a resume starts, and in each copy a resumed role
  works in, as "Carrying on from the job list" says.
- Replace TR-23, TR-51, TR-439-2 and TR-381-8 with the requirement phase 9 has under "Spec changes
  the build makes", and move each of their citations.

Done when each resumed role whose shell isn't limited to set commands works in a copy that holds
the project's environment, and a setup that fails in the working copy ends the resumed run
(TR-381-7).

### Phase 10. The run supervisor resumes a run

Change the run supervisor's instructions, in `plugins/operations/agents/run-supervisor.md`:

- **Starting a run or a resume:** give `--wait-for-reset` each time. Start the command in the
  background, and wait for Claude Code's notice that it ended. Don't read its output or the run
  folder while it runs, since each look is a model call, which the usage limit would refuse while
  the command waits for the reset.
- **The usage limit:** when the run ended on the 5-hour limit, the command has already waited until
  it reset, so resume the run. When it ended on any other limit, such as a weekly one, hand back
  `needs the owner`, since the reset can be days away.
- **A fluke,** such as an API error or a network drop: resume the run, in place of a new run. That
  resume counts as the one rerun.
- **A machine stop:** when the issue is in In development as the run supervisor starts, look at the
  issue's newest run folder on this machine. When it has no recorded end, and no SFE runs it, its
  machine stopped: resume it, in place of writing acceptance tests and starting a new run, since the
  run took its acceptance tests when it started. Otherwise, such as when a person works on the
  issue, or its run went on another machine, hand back `needs the owner`, and start no run.
- **A resume that's refused,** for any reason: hand back `needs the owner`, with the reasons, and
  start no new run.
- A resume after the usage limit or a machine stop doesn't count as the one rerun.
- **The turn cap:** split the issue, as the instructions say today. Don't resume it, since a
  resumed agent gets its turn cap again (FR-528-1).
- Count the SFEs before a resume, as before a run, since a resume starts an SFE too.

Done when the instructions say what to do after each of these ends.

## Retiring

Phase 10's issue retires the blueprint. Each fact under "How a resumed run carries on" that no spec
item holds moves to a comment on the code that carries it out, such as the copies folder's name in
`tools/run-sfe.sh`, and the job list's lines where the workflow writes them.
