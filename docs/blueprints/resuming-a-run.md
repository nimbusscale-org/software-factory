---
status: active
retired:
issues: []
---

# Resuming a run

A blueprint, written to build from before the code exists. Once the code is built, it's retired,
and the status above says so.

It plans the resume of a run that stopped partway: F-SEC-11 and T-SEC-15, TD-381-1 and TD-381-2,
and the change that keeps a stopped run's copies, under "Spec changes the build makes". It also
plans the change to the run supervisor's instructions, so the run supervisor resumes a run when it should.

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
  newest run on the machine (FR-381-1). It finds the run by its run folder.
- **Who decides to resume.** The run supervisor, or the owner, decides whether to resume a run.
  `--resume` refuses only in the cases F-SEC-11 and TR-381-5 give, and resumes any other run.
- **A run still ends on the usage limit,** as any job that aborts does (FR-80). It doesn't wait for
  the limit to reset. It says which limit it hit and when it resets (FR-381-11), and the run
  supervisor waits and resumes it.
- **Only on the machine the run ran on.** A resume needs the run folder and the copies, which are
  only on that machine.

## Spec changes the build makes

Phase 1 replaces TR-8 with the two requirements below, in T-SEC-10, and adds the second one to the
requirements TD-381-1 says it meets. They aren't in the spec before phase 1, since TR-8 holds until
the code keeps the copies. Each gets its ID from phase 1's issue, as new items do.

The first: "When a run opens its PR, or is refused, the workflow shall remove the run's copies."

The second: "When a run ends after the admission phase without opening its PR, the workflow shall
keep the run's copies." Its Why: a resume needs them, for the reason TR-381-5 gives. Its accepted
gap: the copies of a run that's never resumed stay on the machine until the owner deletes them.
Some of their files belong to the roles' users (TD-32), so deleting them by hand can need root.
This is accepted because few runs stop partway.

*Accepted gap:* the copies of a run that's never resumed stay on the machine until the owner
deletes them. Some of their files belong to the roles' users (TD-32), so deleting them by hand can
need root. This is accepted because few runs stop partway.

Phase 4 also replaces TR-23, TR-51 and TR-439-2 with one requirement, in T-SEC-4, which gets its
ID from phase 4's issue: "When the workflow starts or resumes a role whose shell isn't limited to
set commands, the role's copy of the project's repo shall hold the environment the project setup
builds." Its Why: such a role runs the project's code, such as its tests, and the code fails
without its environment. The role would then spend turns chasing failures the work didn't cause. A
resumed run's SFE is new, so the environment built before the stop is gone. Each citation of the
three items moves to the new one, in the code, the tests, the fact checker's and the fix
validator's prompts, `plugin/skills/standards/project-contract.md`, and the retired blueprints
`doc-reviewer.md` and `fact-checker.md`. The project contract's text about `make setup` in the
quality reviewer's copy then covers each such role, and a resumed run.

## Phases

Phases 1 and 2 can be built at the same time. Phases 3 and 4 need both, and can be built at the
same time as each other once the interface between them is settled here. Phase 5 needs phases 3
and 4.

### Phase 1. Keep a run's copies on the machine's disk

- Keep each copy in a folder next to the run folder, which `tools/run-sfe.sh` mounts into the SFE
  (TD-381-1).
- Give each copy a path set by its run and its job (TD-381-2). Each job still gets a copy of its own
  (TD-23).
- Keep the copies when a run ends without a PR, and remove them when it opens its PR or is refused,
  as the two requirements under "Spec changes the build makes" say. Replace TR-8 with them.
- Record the SFE's image ID in `run.json` (TR-381-6).
- When an agent hits the usage limit, give which limit it was and when it resets in the reason the
  run ends with (FR-381-11).

### Phase 2. Record what each job hands back

- Record in the run folder what each job hands back, when it finishes (TD-381-4). Some of it is
  there today, such as each review in `reviews.jsonl` (FR-63) and each fix validator check
  (FR-448-2). Others, such as each of the implementer's results and each check step, aren't.

### Phase 3. `--resume` in `tools/run-sfe.sh`

- Find the issue's newest run folder on the machine (FR-381-1).
- Refuse, with every reason at once (FR-381-7), in each case FR-381-4, FR-381-5, FR-381-6 and
  TR-381-5 give.
- Start the SFE from the image whose ID `run.json` records (TD-381-5), with the run folder and the
  copies mounted as they were, and tell the workflow to resume.

### Phase 4. Carry on a resumed run's jobs

- Read back what each finished job handed back (TD-381-4), and keep it (FR-381-2).
- Make each copy an agent that's carried on works in hold the project's environment again, and
  replace TR-23, TR-51 and TR-439-2 with the one requirement under "Spec changes the build makes".
- Resume each agent that stopped from its transcript (TD-381-3), with the message TR-381-4 gives.
- Run again each job of the workflow's own code that didn't finish, such as the check step.
- Move the issue to In development (FR-381-9), and record when the run was resumed (FR-381-10).
- A resumed run that stops again can be resumed again (FR-381-12).

### Phase 5. The run supervisor resumes a run

Change the run supervisor's instructions, in `plugins/operations/agents/run-supervisor.md`:

- **The usage limit:** when the run ended on the 5-hour limit, wait until it resets, then resume
  the run. When it ended on a weekly limit, hand back `needs the owner`, since the reset can be
  days away.
- **A fluke,** such as an API error or a network drop: resume the run, in place of a new run. That
  resume counts as the one rerun. A resume after the usage limit doesn't count.
- **The turn cap:** split the issue, as the instructions say today. Don't resume it, since a
  resumed agent gets its turn cap again (FR-6).

## Open points for the planner

- **The shape of each job's record** (TD-381-4), and how a resumed run tells which jobs finished.
  It has to cover each try the check step gives the implementer (FR-163), so a resume gives no
  more tries than the run had left.
- **How `tools/run-sfe.sh` tells the workflow to resume,** such as an argument to the SFE's
  command, and what the workflow reads to know which run it carries on.
- **The folder the copies go in,** its name next to the run folder, and each copy's path in it.
- **How `--resume` tells that a run is still going** (FR-381-5), such as a label on each SFE's
  container that names its run folder.
- **How a run's end is recorded when a run is resumed and ends again,** next to the end the run
  folder already records (FR-429-2).
- **How the workflow resumes an agent from its transcript.** The workflow writes each transcript
  through the Agent SDK's session store (`src/software_factory/roles/transcripts.py`), which can
  also load a session.
- **How the workflow learns which usage limit an agent hit and when it resets.** The Agent SDK
  sends a rate limit event that gives the limit's type and its reset time.
- **The commit a stopped run made.** A run that ends partway commits the changes no result holds,
  with a fixed message (TD-9), and pushes the run branch (FR-34). A run whose machine stopped made
  no such commit. A resumed run carries on from either, and the review diff (TR-3) has to come out
  the same as it would have with no stop.
