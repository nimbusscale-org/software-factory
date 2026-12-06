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
- A copy other than the working copy is still removed when its job finishes, as today. Phase 8
  makes the removal wait for the job's finish in the job list, as "Carrying on from the job list"
  says. The two requirements under "Spec changes the build makes" are about the copies a run has
  when it ends.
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
  run. Before a resumed run writes anything, it cuts each list in the run folder, and each
  transcript, back to its last whole line, so its first new line isn't joined to the cut one.
- Phase 8 adds one more kind of line: **a put-back.** When a run ends, it puts back the acceptance
  test files the implementer changed (FR-68), outside any job. The line names those files, so a
  resumed run still counts them as changed (FR-73, FR-103).

### `--resume` in `tools/run-sfe.sh`

Phase 6 builds it.

- **Finding the run.** It finds the issue's runs in the folder that holds the run folders (FR-39),
  by each run folder's `run.json`. A run of the issue has no entrypoint, and its arguments are the
  repo and the issue number. The newest run is the one that started last. It doesn't go by the run
  folder's name, since a repo's owner or name can hold a hyphen, so two repos can give the same name.
- **Refusing.** It refuses with every reason that holds (FR-381-7), and changes nothing (FR-521-1):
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
    whatever the stop left in it is half made. The new session gets a start of its own, with a new
    session ID and the job's count. The last start of a kind and count is the job's.
  - **A job of the workflow's own code,** such as the check step or the comment check. It runs again
    from its start.
- The jobs after it run as in any run. The workflow's code counts the check step's tries (FR-163) as
  it goes, so the tries that finished jobs used still count. A resume then gives no more tries than
  the run had left.
- When the run stopped during its round, each reviewer whose review has a finish keeps it. Each
  other reviewer carries on, and they run at the same time, as in any round (TD-22). A reviewer's
  finish is written only once every reviewer's review has ended, so the review list's lines for
  the round are written with the round's finding IDs (TD-12). When a reviewer's job aborts, the
  reviews that ended get their lines in the review list (FR-63), and no finish. The resume carries
  them on, and the round's lines are written again once every review is in.
- A fix validator check that stopped partway goes on in its session. That keeps TR-439-4, since the
  check started in a new session.
- **A run with no finish for its admission phase,** one refused or one whose machine stopped before
  the phase ended. The resumed run removes the working copy, if it's there, and runs the admission
  phase again from its start, in a new clone.
- **A run whose admission phase had ended** counts as admitted from the resume's start. So an error
  before the resumed run carries on any job ends it without a PR (FR-13, FR-14), not as refused,
  since the run was never refused. Such an error puts the run branch on GitHub (FR-34) only when
  the job list has the finish of the issue's move that starts the implementation phase (FR-11), as
  an error at that point of a run that isn't resumed does. Before that move, the run branch holds
  no work.
- **A line of the job list that doesn't fit** ends the resumed run as such an error does when the
  lines before it hold the admission phase's finish. Otherwise the resumed run is refused, as a run
  is when an error comes before its admission phase ends.
- **The counts.** A resumed run counts each job of a kind its code calls, whether the job runs or
  hands back its record. So each job's count is the one it had in the run before the stop.
- **The copies of finished jobs.** A copy other than the working copy is removed only once its
  job's finish is written. A reviewer's finish waits for the other reviewer, so a review copy
  removed as its reviewer ended could be gone while its job has no finish. `--resume` would then
  refuse the run (TR-381-5).
- **What a finished job leaves behind for the jobs after it.** The implementer's finish also holds
  each acceptance test file it put back (FR-68), since a replayed job puts none back, and the PR
  comment and the reason the run ends with name them (FR-73, FR-103). The job list's put-back
  lines add the files a run's end put back. A resumed run's list of starts
  for the PR comment (FR-528-3) begins with the agent list's lines from the earlier SFEs, so it
  covers the whole run.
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

#### Code design

- **The code it builds on.** In `tools/run-sfe.sh`: the step that builds the image from
  `origin/main` when neither `--factory` nor `--image` is given, the two `docker image inspect`
  calls that read the labels `software-factory.sfe-uid` and `software-factory.version` by the
  image's name, `$image`, the inline Python program that writes `run.json` (FR-44), and the
  `docker run` call at the end, which names `$image`. `src/software_factory/test_run_sfe.py` runs
  the script with a fake `docker` on the PATH.
- **The new code.** A variable `image_id`, which the script sets once, after the build step, from
  `docker image inspect --format '{{.Id}}' "$image"`. It's the ID Docker gives, such as
  `sha256:3f1c…`. `run.json` gets a field `image_id`, after `image`.
- **Where it joins.** The two label reads and `docker run` take `$image_id` in place of `$image`.
  `run.json`'s `image` field keeps the name as it was given, such as `software-factory-sfe:latest`.
  The README's line on `run.json` names the image ID.
- **Decisions.**
  - Every `run.json` gets `image_id`, a review's and a plan's too, since one program writes
    `run.json` for each. Only `--resume` reads it.
  - When `docker image inspect` can't read the ID, the script ends with Docker's error, as it does
    today when a label read fails.

### Phase 2. Say which usage limit a run hit

- Give the limit and when it resets in the reason a job aborts with, and in the record of how the
  run ended, as "The usage limit" says.

Done when a run that hits the usage limit ends with a reason that names the limit and when it
resets, and records both in its run folder.

#### Code design

- **The code it builds on.**
  - `roles/run.py`: `Streamed.read`, which reads each message of a role's session, and
    `RoleRunner._run`, which raises `RoleFailedError` with the reason the role's job aborts with,
    from `raise_tool_failure`, `ended_with_result` and `read_result`.
  - `loop/comment_check.py`: `ask`, which raises `CommentCheckError` for each way a call fails.
  - `loop/run_end.py`: `RunEnd`, the record of how the run ended, and `record_ended_without_pr`.
  - `loop/run.py`: `run_in`, which gives `end_run` only the error's text, and `end_run`, which
    calls `record_ended_without_pr`.
  - The Agent SDK's `RateLimitEvent`. Its `rate_limit_info` is a `RateLimitInfo`, with `status`
    (`allowed`, `allowed_warning` or `rejected`), `rate_limit_type` (such as `five_hour` or
    `seven_day`), `resets_at` (a Unix time) and `overage_status`. Each field but `status` can be
    None.
- **The new code.**
  - `roles/usage_limit.py`, with `UsageLimit`, the limit a session reached: its type, as the event
    gives it, and its reset time, each None when the event leaves it out. It gives the sentence a
    reason gets, such as "… reached the usage limit `five_hour`, which resets at 2026-12-06 23:00
    UTC." It also has `UsageLimitWatch`, whose `see` takes each message of a session, and whose
    `reached` holds the `UsageLimit` the session reached, or None.
  - `RunEnd.usage_limit`, the limit's type, and `RunEnd.usage_limit_resets_at`, the reset time
    written as `2026-12-06T23:00:00Z`. Each is None when the run didn't end on the usage limit, or
    when the event left that part out.
- **Where it joins.**
  - `Streamed.read` gives each message to a `UsageLimitWatch`. When the session ends with an error,
    `RoleRunner._run` adds the limit's sentence to the reason of the `RoleFailedError` it raises.
    `ask` does the same for each `CommentCheckError`.
  - `RoleFailedError` and `CommentCheckError` carry the `UsageLimit` as a field. `run_in` hands it
    from the error to `end_run`, and `end_run` to `record_ended_without_pr`.
- **Decisions.**
  - The session's last rate limit event decides. It counts as reaching the limit when its `status`
    is `rejected` and its `overage_status` is neither `allowed` nor `allowed_warning`, since Claude
    Code sends `rejected` while extra usage still serves the calls.
  - A session ends with an error when it sends no result, when its result is an error or isn't
    `success`, or when the Agent SDK raises.
  - The error carries the `UsageLimit`, since `end_run` gets only the error's text, which can't hand
    on the limit's fields to the record.

### Phase 3. The copies folder in `tools/run-sfe.sh`

- Make the holder and its copies folder for each run, mount the copies folder, run Docker as a
  child, and remove the holder once its copies folder is empty, as "The copies folder" says.
- Add the holder to the README's account of the run folder.

Done when each run gets a copies folder at the fixed path in its SFE, and a run that leaves it
empty leaves no holder behind.

#### Code design

- **The code it builds on.** In `tools/run-sfe.sh`: `run_name` and `run_folder`, which the script
  makes with mode 700 (FR-91), `docker_args`, and `entrypoint` and `command_flag`, which are set
  for `--entrypoint`, `--review` and `--plan`. The script ends with `exec docker run`. The
  `Dockerfile` makes `/home/sfe` mode 0711, so the roles' users can go through it.
- **The new code.**
  - A shell function, `make_copies_folder`, which takes the run folder's path. It makes the holder,
    `<run folder>-copies`, with mode 700, and the copies folder in it, `copies`, with mode 711. It
    leaves either one as it is when it's there. Phase 6 calls it too.
  - The copies folder's fixed path in the SFE: `/home/sfe/copies`.
- **Where it joins.**
  - After the run folder is made, when neither `entrypoint` nor `command_flag` is set, the script
    calls `make_copies_folder` and adds `--volume "<copies folder>:/home/sfe/copies"` to
    `docker_args`.
  - `exec docker run` becomes `docker run` in the background. A trap on SIGTERM sends the signal on
    to Docker's process. A trap on SIGINT does nothing, so the script goes on waiting, and the
    script waits for Docker's process. Once it ends, the
    script runs `rmdir` on the copies folder, then on the holder, each of which fails, and is let
    fail, when the folder isn't empty. It then exits with Docker's exit code.
  - The README's account of the run folder gets a paragraph on the holder next to it, and on why
    deleting it by hand can need root, as the accepted gap of the second requirement under "Spec
    changes the build makes" says.
- **Decisions.**
  - The copies folder has mode 711, so each role's user goes through it to its own copy and can't
    list the others, as with `/home/sfe`. The holder's mode 700 is what keeps other people on the
    machine out.
  - Only a run gets a holder, not `--entrypoint`, since no other command keeps copies.
  - The script waits for Docker's process again after each trapped signal, since `wait` returns as
    soon as a trapped signal comes.
  - SIGINT isn't sent on, since Ctrl-C in a terminal sends it to the whole process group, Docker's
    process too, which takes it even though the shell starts a background command with SIGINT
    ignored. Sent on as well, Docker would pass a second SIGINT to the SFE, which can cut short the
    workflow's own steps after the first, such as its record of how the run ended. Phase 3's test
    checks that a SIGINT to the process group, and a SIGTERM to the script, each stop the SFE once.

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

#### Code design

- **The code it builds on.**
  - `loop/run.py`: `Services.home`, the folder that holds each run's working copy, and
    `run_from_start`, which makes the working copy at
    `home/working-copies/<owner>/<name>/<run branch>` with the `working_copy` context manager. A
    `GitError` or `RoleCommandError` from that block refuses the run before the clone is made, and
    raises `WorkingCopyLeftError` after. `run` records an error the workflow doesn't handle before
    the admission phase ends as a refusal. `refused` makes the error that refuses the run. `run_in`
    ends with the run's PR, or raises `OpenedPullRequestError` when the run opened its PR and then
    failed.
  - `git/working_copy.py`: `working_copy`, which makes the copy's parent folder, gives it the
    implementer's group with mode 770, has the implementer's user make the copy's folder and clone
    into it, and removes the copy in its `finally` ("Meets TR-8").
  - `git/review_copy.py`: `review_copy`, which makes a review copy in a new temporary folder, gives
    it the reviewer's group with `share_tree`, and removes it as the reviewer's user at the end.
  - `loop/reviewers.py`: `ReviewContext` and `review_in_copy`. `loop/fact_check.py`:
    `run_fact_checker`. `loop/fix_validation.py`: `run_fix_validator`. Each makes its copy with
    `review_copy`. `loop/rounds.py`: `review`, which makes the round's `ReviewContext`.
    `loop/fix_checks.py`: `fix_check` and `FixCheck`, which `validate_fixes` makes twice, once for
    each check of the fix validator.
  - `role_users.py`: `remove_as` and `share_folder`. `loop/command.py`: `main`, which builds
    `Services` with `home=factory_home()`.
  - `evals/repo.py`: `implementer_working_copy`, which counts on `working_copy` to remove the copy.
    `review/review.py`: `review_clone`, the review command's `ReviewContext`.
  - `loop/work_on_github.py`: the comment above the commit of changes no result holds.
- **The new code.**
  - `git/working_copy.py`: `make_working_copy(remote, run_branch, path, user) -> WorkingCopy`, the
    part of `working_copy` that makes and clones the copy, removing nothing. `working_copy` calls
    it, and still removes the copy at the end, for the evals.
  - `loop/run_copies.py`, a new module:
    - `working_copy_path(copies, repo) -> Path`, which is `<copies>/working-copy/<repo's name>`.
    - `RunCopies`, a frozen dataclass of `folder`, the copies folder, and `job`, such as `round-1`.
      Its `path(user)` hands back `<folder>/<job>-<user's name>`, such as
      `round-1-quality-reviewer`.
    - `remove_copies(copies, role_users)`, which removes each folder in the copies folder, as the
      role user whose group the folder has, or as the workflow's user when it has none of their
      groups. It leaves the copies folder itself.
  - `Services.copies`, the copies folder, in place of `Services.home`. `loop/command.py` gets
    `COPIES_FOLDER = Path("/home/sfe/copies")`, next to `RUN_FOLDER`, and passes it.
  - `RunContext.copies`, the copies folder.
  - `ReviewContext.run_copies: RunCopies | None = None`. None means each copy goes in a temporary
    folder, as for the review command and the evals.
  - `review_copy` gets `path: Path | None = None`. With a path, it makes the copy there, first
    removing any folder already there as the role's user. It removes the copy at the end only when
    the block ends with no error. Without a path, it works as it does today.
  - `FixCheck.number`, 1 or 2, the check's place in the round.
- **Where it joins.**
  - `run_from_start` makes the working copy with `make_working_copy`, at `working_copy_path`. It
    calls `remove_copies` when the run is refused, including `run`'s refusal for an error the
    workflow doesn't handle, and when the run opens its PR, including with
    `OpenedPullRequestError`. When `remove_copies` fails, it raises `WorkingCopyLeftError`, as it
    does when the removal fails today.
  - `review` gives its `ReviewContext` `RunCopies(context.copies, f"round-{round_number}")`, and
    `fix_check` gives its own `RunCopies(context.copies, f"round-{n}-check-{k}")`.
  - `review_in_copy`, `run_fact_checker` and `run_fix_validator` pass `review_copy` the path
    `run_copies.path(user)`, or None when `run_copies` is None.
  - The first of the two requirements under "Spec changes the build makes" replaces TR-8's
    citation in the code and the tests that check the removal. The second goes on the code and the
    tests that check a run that ends without a PR keeps its copies.
  - The comment in `with_work_on_github` gives FR-34 as the reason for the commit, since the
    working copy outlives the SFE.
- **Decisions.**
  - The working copy is in a folder of its own, `working-copy`, since the implementer's user makes
    the copy and needs a folder of its group to make it in. The copies folder is shared by every
    role's user, so it can't have one role's group.
  - A copy's folder is named for its round and its role's user, such as `round-1-fact-checker` or
    `round-1-check-2-fix-validator`, not for its job's count in the job list. So this phase doesn't
    need phase 5.
  - `review_copy` keeps a run's copy when its block ends with an error, so the copy of a job that
    aborted or was stopped is there for a resume, as the second requirement under "Spec changes
    the build makes" asks.
  - `remove_copies` finds each copy's role user by the group of the copy's folder, since the
    workflow gives each copy's folder its role's group. The roles' users own files in the copies,
    so the workflow's user can't remove them on its own.
  - `working_copy` stays for the evals, since an eval's copy is removed when the eval case ends,
    whatever its outcome.

### Phase 5. Record each job in the job list

- Pick each new session's ID in the workflow, and write the job list, as "The job list" says.
- Add the job list to the README's list of what the run folder holds.

Done when a run's job list names its run branch, and holds a start for each role's new session and
a finish for each job that finished, with what it handed back.

#### Code design

- **The code it builds on.**
  - `loop/run.py`: `run_from_start`, which names the run branch with `run_branch_name` and clones
    the working copy, `admission`, which hands back `AdmittedRun`, and `run_in`, which adds the
    `factory` label, moves the parent issue and the issue, and commits the acceptance tests with
    `take`. `Services`, whose optional paths, such as `run_end`, are None to keep no file.
  - `loop/rounds.py`: `work_and_rounds` and `review`. `loop/run_context.py`: `checked`, which runs
    the check step and gives the implementer its tries, and `keep_result`, which commits each of
    the implementer's results. `loop/comment_answer.py`: `answer_comment_check`.
    `loop/fix_checks.py`: `validate_fixes` and `fix_check`. `loop/reviewers.py`: `Reviewer`,
    `ReviewContext` and `run_reviewers`, which hands each review that ended to `keep`, also when
    another reviewer's job aborts. `loop/fact_check.py`: `run_fact_checker`.
    `loop/fix_validation.py`: `run_fix_validator`.
  - `roles/run.py`: `RoleRunner.start`, which leaves the session's ID to Claude Code, and
    `RoleRunner.resume`. `roles/definition.py`: `role_options`, whose `session_id` is the session to
    resume.
  - `loop/command.py`: `main`, which builds `Services` with the run folder's files.
  - `review/review.py`: `review_clone`, the review command's `ReviewContext`.
- **The new code.**
  - `loop/job_list.py`, a new module, with `JobKind`, the kinds of line: `admission`,
    `factory_label`, `parent_issue_move`, `issue_move`, `acceptance_commit`, `implementer`,
    `check_step`, `comment_check`, `quality_reviewer`, `doc_reviewer`, `fact_checker` and
    `fix_validator`. It also has `JobList`, which writes the job list, one JSON object a line, or
    keeps no file when its path is None. Each line's `line` field says its kind of line:
    - `{"line": "run_branch", "run_branch": ...}`, the first line.
    - `{"line": "start", "kind": ..., "count": ..., "session_id": ..., "copy": ...}`. `JobList`
      picks the session's ID, a UUID, and writes the line before the role starts. `copy` is the
      path of the folder the role runs in.
    - `{"line": "finish", "kind": ..., "count": ..., "handed_back": {...}}`.
  - `Services.job_list: Path | None = None`. `loop/command.py` passes the run folder's
    `jobs.jsonl`.
  - `RoleRunner.start_session`, which takes a `NewSession`: the folder, the role's user, and the
    session's ID, or None to leave it to Claude Code. It starts the role with the Agent SDK's
    `session_id` option. `RoleRunner.start` keeps its signature for the plan command and the evals.
  - `Reviewer.kind`, the reviewer's `JobKind`. `ReviewContext` gets the job list. The review
    command's job list keeps no file.
  - Each finish's `handed_back`:
    - the admission phase: `issue`, `settings`, `acceptance`, `start`, the commit the run branch
      starts from, and `working_copy`, the working copy's path;
    - the implementer: `result`, `session_id`, `start`, the working copy's last commit before the
      job, and `commit`, the commit of its changes, or None;
    - the check step: `failures`; the comment check: `flagged`;
    - each reviewer, the fact checker and the fix validator: `result`;
    - the acceptance commit: `first_commit`;
    - the `factory` label and the two moves on the board: `{}`, since the workflow reads nothing
      from them.
- **Where it joins.** `run_from_start` writes the first line before the clone. Each start of a
  role's new session in a run goes through `start_session`, with the ID `JobList` picked. Each job
  writes its finish where it hands back what it did, after its commit and its lines in the run
  folder's other lists. The README's list of what the run folder holds gets `jobs.jsonl`.
- **Decisions.**
  - A line's count: a finish takes the count of its kind's last start when that start has no finish
    yet. Otherwise it's a new job of that kind, with the next count. So the implementer's first job
    has a start and a finish with count 1, and each later job of the implementer, which resumes the
    session, has only a finish, with count 2, 3 and so on.
  - Each reviewer's finish is written right after the round's lines in the review list, since the
    review list numbers the findings of both reviews together (TD-12). Phase 8 leaves out the
    finishes when another reviewer's job aborts. A reviewer's start is written
    once its review copy is ready, before the quality reviewer's project setup.
  - The parent issue's move gets a finish even when the issue has no parent issue, since the step
    still ran.
  - Each value in a finish is written with Pydantic's serializer, with the field aliases, so the
    issue keeps the names of GitHub's reply. The finishes are plain mappings. Phase 8 checks them
    against models of its own when it reads them.
  - The review command's reviewers and fact checker also start with a session ID the workflow
    picks, since `ReviewContext` gets a job list that keeps no file. The plan command's starts are
    as they are.

### Phase 6. `--resume` in `tools/run-sfe.sh`

- Add `--resume`, as "`--resume` in `tools/run-sfe.sh`" says, with its refusals, its record of the
  resume, the copies folder it makes again when it's gone, and the SFE it starts.
- Give each SFE's container the label that names its run folder.
- Add `--wait-for-reset`.
- Say in the script's top comment and in the README how to resume a run, and add the list of
  resumes to the README's list of what the run folder holds.

Done when `--resume` refuses in each case F-SEC-11, TR-381-5 and the job list give, with every
reason that holds, and changes nothing when it refuses. Otherwise it starts the run's image with the run's folders, made again with
their modes when they're gone, and the `--resume` option. `--wait-for-reset` waits after a run that
ended on the 5-hour limit.

#### Code design

- **The code it builds on.**
  - `tools/run-sfe.sh`: its option loop, the check that refuses `--review` or `--plan` with
    `--entrypoint`, the reads of `.env` for the Claude Code token and `FACTORY_RUNS_FOLDER`, the
    image's build step, the user ID check, the git identity, the tokens, and the `docker run` call.
    Phase 1's `image_id` and its `image_id` field in `run.json`. Phase 3's `make_copies_folder`,
    and the `docker run` the script waits for.
  - What the workflow writes in the run folder: `run.json`, whose `entrypoint` is null for a run
    and whose `arguments` are the repo and the issue number. `run-end.json`, whose `outcome` is
    `refused`, `ended_without_pr` or `opened_pr`, with phase 2's `usage_limit` and
    `usage_limit_resets_at`. Phase 5's `jobs.jsonl`.
  - `src/software_factory/test_run_sfe.py`, which copies the scripts it runs into a clone of its
    own.
- **The new code.**
  - `tools/resume-run.py`, a script of the Python standard library, with two commands:
    - `check <runs folder> <owner/name> <issue number>` finds the issue's newest run and checks it.
      It prints the run folder's path, then the run's image ID, one a line, and changes nothing.
      When it refuses, it prints every reason, a paragraph each, to stderr, and exits with 1. It
      runs `gh pr list --repo <owner/name> --head <run branch> --state all` for the PR check,
      `docker ps --quiet --filter label=software-factory.run-folder=<name>` for a running SFE, and
      `docker image inspect <image ID>` for the image.
    - `record <run folder>` adds a line to the run folder's `resumes.jsonl`, with `resumed_at`, a
      UTC time such as `2026-12-06T23:01:00Z`, and `previous_end`, what `run-end.json` held, or
      null when there's none. Then it deletes `run-end.json`.
  - `--resume` in `tools/run-sfe.sh`, followed by the repo and the issue number. `--wait-for-reset`,
    which a run and a resume take.
  - The label `software-factory.run-folder=<run folder name>` on each SFE's container.
- **Where it joins.**
  - The option loop takes `--resume` and `--wait-for-reset`. The script refuses `--resume` with
    `--factory`, `--image`, `--review`, `--plan` or `--entrypoint`, and `--wait-for-reset` with
    `--review`, `--plan` or `--entrypoint`, as it refuses `--review` with `--entrypoint`.
  - With `--resume`, the script skips the image's build and the making of a run folder. It runs
    `resume-run.py check`, does the user ID check on the image's ID, calls `make_copies_folder`,
    runs `resume-run.py record`, and starts the SFE from the image's ID. The SFE gets the run folder
    and the copies folder at the same paths as a run's, `FACTORY_RUN_FOLDER` with the run folder's
    name, and the arguments `<owner/name> <issue number> --resume`. It gets no `FACTORY_VERSION`,
    so the SFE takes the image's own, which the `Dockerfile` sets from the same build argument as
    the image's label, as for a run without `--factory`.
  - Every `docker run` the script makes gets `--label software-factory.run-folder=<run folder
    name>`, a run's, a resume's, a review's and a plan's.
  - With `--wait-for-reset`, once Docker's process ends, the script reads `run-end.json`. When its
    `outcome` is `ended_without_pr`, its `usage_limit` is `five_hour` and its
    `usage_limit_resets_at` isn't null, the script sleeps until a minute after that time. Then it
    exits with Docker's exit code.
  - The script's top comment and the README say how to resume a run and what `--wait-for-reset`
    does. The README's list of what the run folder holds gets `resumes.jsonl`.
- **Decisions.**
  - The checks are in a Python script, since they read JSON from `run.json`, `run-end.json` and
    the job list, which the shell can't parse. A script of its own keeps them out of an inline
    program, which is how the script writes `run.json`.
  - `check` changes nothing, and `record` runs only after the checks pass and the copies folder is
    made, so a refused resume changes nothing (FR-521-1).
  - The paths in the job list are paths in the SFE. `check` finds each copy under the run's copies
    folder by its path from `/home/sfe/copies`.
  - `check` leaves out a last line of the job list that isn't whole, as a resumed run does. A job
    list with no whole first line counts as no job list, and the run is refused, since a run did
    no work before it wrote that line. `check` passes over a kind of line it doesn't look at, such
    as phase 8's `put_back` line.
  - A start whose kind and count has a finish counts as finished, even when the job list holds an
    earlier start of the same kind and count, as phase 8 can leave.
  - `--wait-for-reset` is refused with the review command, the plan command and `--entrypoint`,
    since only a run records the end it reads.
  - The newest run is the one whose `run.json` has the latest `started_at`.

### Phase 7. Resume an agent from its transcript in a new SFE

- Put a session's files back from the run folder, and resume the session, as "Resuming an agent
  from its transcript" says.
- Give the resumed agent the message TR-381-4 gives.

Done when an agent whose SFE was thrown away resumes its session in a new SFE, from its transcript
in the run folder and its copy at the same path.

#### Code design

- **The code it builds on.**
  - `roles/run.py`: `RoleRunner`, whose `resume` takes the `RoleOutcome` of the session's last
    result for its session's ID and user, and whose `_run` streams the session and writes its line
    in the agent list, marked `resumed` for a resume. `RoleOutcome.session_id`, which `_run` takes
    from the session's result message.
  - `roles/transcripts.py`: `TRANSCRIPTS`, the run folder's `transcripts` folder.
    `TranscriptStore` lays out each session there as Claude Code does in its own folder:
    `<project key>/<session ID>.jsonl`, and the session's subagents and tool results under
    `<project key>/<session ID>/`. Its `load` hands back None. `claude_config_folder` and
    `PROJECTS` give where the role's Claude Code keeps its sessions. `copy_tool_results` and
    `extract` copy the other way, with `tar` run as the role's user. `TranscriptError`, which ends
    the run (`RUN_ENDING_ERRORS`).
  - `role_users.py`: `run_as`, which gives the command no stdin, and `share_folder`.
    `git/working_copy.py`: `bundle_from`, which shares a file in a temporary folder with a role's
    group so that role's user can read it.
- **The new code.**
  - In `roles/transcripts.py`:
    - `put_back_session(transcripts, session_id, user)`. It finds the session's transcript in the
      run folder by its ID, as `<project key>/<session ID>.jsonl`. It writes a `tar` archive of
      the transcript, without a last line a machine stop cut off, and of the
      `<project key>/<session ID>/` folder, into a temporary folder shared with the role's group.
      The role's user extracts it into its `projects` folder. It raises `TranscriptError` when the
      session has no transcript, or the files can't be put back.
    - `has_transcript(transcripts, session_id) -> bool`: whether the session's transcript in the
      run folder has a whole line. Phase 8 uses it.
    - `last_prompt(transcripts, session_id) -> str | None`: the text of the last message the
      workflow sent the session, from its transcript, or None when there's none.
  - In `roles/run.py`:
    - `RoleRunner` takes `resumed_run: bool = False`, and keeps the ID of each session whose files
      are in this SFE: each one whose result message `_run` read, and each one it put back.
    - `RoleRunner.carry_on(definition, session_id, user, prompt, cwd) -> RoleOutcome`, which
      resumes a session that has no result to hand over, such as a reviewer's that stopped. `prompt`
      is the message of the job the session carries on.
    - The notice TR-381-4 gives, and the ask to carry on the task and hand back the result, as text
      of the module's own.
- **Where it joins.** `resume` and `carry_on` go through one path. When `resumed_run` is set and
  the session's files aren't in this SFE, the runner puts them back with `put_back_session`. The
  message then starts with the notice. When the job's message counts as sent, the ask to carry on
  follows the notice. Otherwise the job's message does. The job's message counts as sent when
  `last_prompt` is the job's message, the notice followed by the job's message, or the notice
  followed by the ask. Phase 8 sets `resumed_run` in `loop/command.py`.
- **Decisions.**
  - The runner finds the session's files by its ID, and puts them back under the same project key,
    since Claude Code made the key from the copy's path, which a resumed run keeps (TD-381-2).
  - The role's user extracts an archive the workflow wrote, since only that user can write in its
    home (TD-32), and `run_as` gives the command no stdin.
  - A session's files are put back only in a resumed run, so a runner that isn't resuming a run
    never reads the run folder's transcripts back.
  - The job's message is in the transcript when it's the last message the workflow sent the
    session, since each message the workflow sends follows the one before it. A job of the
    implementer that follows a finished one then gets the notice before its own message. A job
    that stopped after its message reached the session gets the notice and the ask to carry on.
  - The notice and the ask count as the job's message too, since a job that a resumed run sent
    them for and that stopped again is the same job, which has no finish. So a run that stops a
    second time during that job carries it on, and doesn't give it its message again (FR-381-12).
  - When two jobs of a session in a row have the same message, such as two check step retries
    with the same failures, the second one's message counts as sent even when it wasn't. That's
    accepted, since the session then reads its own last message, which asks for the same work.
  - The runner takes each session's ID from its result message, not from phase 5's start, so this
    phase doesn't need phase 5. Only a session that handed back a result can be resumed in the SFE
    it started in, since a job with no result ends the run.

### Phase 8. Carry on a resumed run

- Take the `--resume` option in the implementation loop's command, and carry the run on from its job
  list, as "Carrying on from the job list" says (TD-381-6, FR-381-2, FR-381-3, FR-381-12).
- Move the issue to In development as the resume starts (FR-381-9).
- Count a job of the implementer's changes from the commit it started from.

Done when a run that stopped at any job, on an error or with its machine, carries on from that job
when it's resumed, and a resumed run that stops again can be resumed again.

#### Code design

- **The code it builds on.**
  - `loop/command.py`: `parse_request` and `main`. `loop/run.py`: `RunRequest`, `run`, with
    `RunProgress.admitted`, `run_from_start`, `admission`, `run_in`, `end_run` and
    `RUN_ENDING_ERRORS`. In `run_in`, an error before the issue's move (FR-11) ends the run without
    putting the run branch on GitHub, and an error after it goes through `with_work_on_github`.
  - Phase 5's `JobList`, `JobKind`, the finishes' fields, and each place that writes a finish.
    Phase 7's `RoleRunner.carry_on`, `resumed_run` and `has_transcript`. Phase 4's
    `make_working_copy`, `remove_copies`, `RunCopies` and `review_copy`'s `path`.
  - `loop/run_context.py`: `RunContext`, `Kept`, `checked`, and `keep_result`, which puts back the
    acceptance test files, keeps the result's declines in `Kept`, and hands back the commit of the
    result's changes, or None when there's none (TR-35). `loop/acceptance.py`: `TakenTests`, whose
    `changed` holds each acceptance test file the run put back (FR-73, FR-103).
  - The places that read the working copy's last commit with `head`: `work_start` in
    `work_and_rounds`, `work_end` in `answer_comment_check`, `answer_start` in `validate_fixes`,
    and `review_diff` in `git/review_copy.py`, which `review` and `fix_check` call.
  - `loop/reviewers.py`: `run_reviewers`, `review_in_copy`, `ReviewerStart`, `quality_review` and
    `doc_review`. `loop/rounds.py`: `check_facts`, which writes the fact checker's line in the
    review list after its copy is removed. `loop/fix_checks.py`: `fix_check`, which does the same
    for the fix validator.
  - `github/board.py`: `Moment` and the status each moment moves the issue to.
  - `roles/agent_list.py`: `AgentListEntry`. `RoleRunner.starts`, which the PR comment's list of
    starts past their turn budget reads (FR-528-3).
- **The new code.**
  - `RunRequest.resumed`, from a `--resume` option that `parse_request` takes.
  - `loop/resume.py`, a new module, so `loop/run.py` stays within its size limit (CS-2):
    - `trim_run_folder(run_folder)`, which cuts each `.jsonl` file in the run folder, and each one
      under its `transcripts` folder, a subagent's too, back to its last whole line.
    - `read_job_list(path) -> RecordedJobs`, which reads the job list the earlier SFEs wrote, and
      checks each line against a Pydantic model for its kind of line, and for its kind of finish
      (TR-14). It raises `JobListError` for a line that doesn't fit, with the lines read before
      it. The model of the implementer's finish gives `put_back` an empty list when the line has
      none.
    - `RecordedJobs`: the run branch, the admission phase's finish or None, and the other lines.
    - `start_resumed(...)`, the steps a resumed run takes before any job when its admission phase
      had ended: it moves the issue at `Moment.RUN_RESUMED`. Phase 9 adds the project setup.
  - `JobList` gets the `RecordedJobs`, and counts each job of a kind the code calls, whether it
    runs or hands back its record. It gets:
    - `recorded(kind)`: the `handed_back` of the next job of `kind`, when the recorded lines hold
      its finish, else None.
    - `unfinished_start(kind)`: the session ID and the copy of the next job's start, when the
      recorded lines hold a start for it and no finish.
    - A resumed run's `JobList` writes no first line.
  - `Moment.RUN_RESUMED`, which moves the issue to In development (FR-381-9).
  - `RunCommits`, in `loop/run_context.py`: the last commit the run's jobs made in the working
    copy, which `RunContext.commits` holds. It starts at the working copy's `start`, the commit the
    run branch starts from, which the admission phase's finish holds in a resumed run. `take`,
    `keep_result` and each replayed finish that holds a commit set it.
  - `keep_result` takes `start`, the commit the job started from.
  - `implementer_job(context, role, message, kept, outcome)`, in `loop/run_context.py`, one job of
    the implementer. `outcome` is the `RoleOutcome` of the implementer's last result, or None for
    its first job. It takes `start` from `RunCommits`, and asks `JobList.recorded`. With a record,
    it hands back what the record holds, as the replay below says. Without one, it starts the role
    (`outcome` None), carries the session on (`JobList.unfinished_start`), or resumes it. It then
    calls `keep_result` with `start`, and writes the finish. It hands back the `RoleOutcome` and
    the commit of the job's changes, or None. The five places that call the runner and then
    `keep_result` today call it in their place: `work_and_rounds`, twice, `checked`,
    `answer_comment_check` and `validate_fixes`. It takes the place of however phase 5 wrote the
    implementer's finish in those places.
  - The implementer's finish gets `put_back`, each acceptance test file `keep_result` put back.
  - A kind of line of its own, `{"line": "put_back", "files": [...]}`, which `with_work_on_github`
    writes to the job list when it puts back acceptance test files as the run ends (FR-68).
    `with_work_on_github` gets the job list for it.
  - `RoleRunner` takes `earlier_starts`, the agent list's lines from the earlier SFEs, which
    `starts` begins with.
  - `review_copy` gets `carried_on: bool = False`. When it's set, the block uses the copy at `path`
    as it is.
  - `ReviewerStart.session_id`, the session a reviewer carries on, or None for a new session.
- **Where it joins.**
  - `main`, for a resumed run, first calls `trim_run_folder`, before it reads or writes anything in
    the run folder. It then reads the agent list for `earlier_starts`, and builds the `RoleRunner`
    with `resumed_run` set.
  - `run`, for a resumed run, reads the job list first. The run branch is the one its first line
    names. When the admission phase's finish is there, `run` sets `RunProgress.admitted`, skips
    `check_issue` and the clone, and builds the `WorkingCopy` and the `AdmittedRun` from the
    finish. It then calls `run_in`, whose first step is `start_resumed`. An error in
    `start_resumed` goes through `with_work_on_github` only when the recorded lines hold the issue
    move's finish. A `JobListError` ends the run through `end_run`, with the issue from the
    admission phase's finish, when the lines read before it hold that finish, and refuses the run
    otherwise. When the finish isn't there, `run` calls `remove_copies`, then runs the admission
    phase as a new run does, with the recorded run branch.
  - Each place phase 5 writes a finish first asks `JobList.recorded`. A job with a record hands
    back what the record holds, and runs nothing, writes nothing and starts no role.
  - A role's job with no record asks `JobList.unfinished_start`. When that names a session with a
    transcript (`has_transcript`), the job carries it on with `RoleRunner.carry_on`, in its copy as
    it is (`carried_on`). Otherwise it starts the role as a new run does, with a new start line, in
    a copy made again from its start. A job of the implementer with no record resumes the session
    as a new run does, and phase 7's runner puts the session back when it's from an earlier SFE.
  - A replayed job of the implementer keeps its result's declines in `Kept`, adds its `put_back`
    files to `TakenTests.changed`, and sets `RunCommits` to its commit, as `keep_result` would.
  - When the replayed acceptance commit makes `TakenTests`, the files of each `put_back` line in
    the recorded lines go in its `changed`.
  - In a run's round, `keep` writes the reviewers' finishes only when every reviewer's review
    ended. When a reviewer's job aborts, `keep` writes the lines of the reviews that ended in the
    review list (FR-63), and no finish. In a resumed round, `keep_reviews` numbers every review of
    the round, and writes a line only for each review that wasn't replayed.
  - `work_and_rounds`, `answer_comment_check`, `validate_fixes` and `review_diff` read
    `RunCommits` in place of `head`.
  - `keep_result`: when `commit` finds nothing to commit, and the working copy's last commit holds
    files that differ from `start`, it hands back that commit.
  - `run_reviewers` makes each reviewer's review copy before its task group starts, and removes
    them after `keep`. `check_facts` and `fix_check` write the check's line in the review list, and
    its finish, before its copy is removed.
- **Decisions.**
  - The run keeps its last commit itself, in `RunCommits`, since a replayed job can't read it from
    the working copy, where later jobs have changed it (TD-381-6).
  - A job of the implementer counts its changes from the commit it started from, so changes that a
    run's end committed with the fixed message (TD-9) still count as the job's (TR-35).
  - Each copy other than the working copy is removed only once its job's finish is written. A
    reviewer's finish waits for the other reviewer, so a copy removed as its reviewer ended could
    be gone while its job has no finish, and `--resume` would refuse the run (TR-381-5).
  - The implementer's finish holds the files it put back, since a replayed job puts none back, and
    the PR comment and the reason a run ends with name them (FR-73, FR-103).
  - A resumed run's `RoleRunner` starts with the agent list's earlier lines, so the PR comment lists
    each start past its budget in the whole run (FR-528-3).
  - FR-381-9's move has a `Moment` of its own, so the code that maps it to In development cites
    FR-381-9.
  - The resumed run cuts each list and transcript back to its last whole line before it writes,
    since each new line is added at the end of the file. Joined to a line a machine stop cut off,
    the first new line would be lost in a broken line in the middle of the file. The job list
    would then fail its check in the next resume, which FR-381-12 needs to work, and the
    transcript would lose a step (FR-40).
  - One function holds a job of the implementer, so the start, the carry-on, the resume, the
    replay, the commit and the finish are in one place, not in each of the five callers.
  - A reviewer's finish waits until every reviewer's review ended. A reviewer whose review ended
    in a round that another reviewer's job ended is then carried on in the resume, and only hands
    back its result again. Its line in the review list was numbered as though its review were the
    only one, so the round's lines are written again once every review is in, with the round's
    finding IDs (TD-12). The review list then holds two lines for that reviewer, and the later one
    has the IDs the run's findings have. That's accepted, since it's one extra line, and the
    replayed reviews' lines aren't written again.
  - The files a run's end puts back get a line of their own, since that put-back isn't a job of
    the implementer. Without it, the resumed run's PR comment wouldn't name them (FR-73).
  - `put_back` defaults to an empty list, so a run whose implementer finishes phase 5 wrote can
    still be resumed.

### Phase 9. The project setup in a resumed run

- Run the project setup in the working copy as a resume starts, and in each copy a resumed role
  works in, as "Carrying on from the job list" says.
- Replace TR-23, TR-51, TR-439-2 and TR-381-8 with the requirement phase 9 has under "Spec changes
  the build makes", and move each of their citations.

Done when each resumed role whose shell isn't limited to set commands works in a copy that holds
the project's environment, and a setup that fails in the working copy ends the resumed run
(TR-381-7).

#### Code design

- **The code it builds on.**
  - Phase 8's `start_resumed`, in `loop/resume.py`, and how `run_in` ends the run on an error in
    it.
  - `loop/contract.py`: `make`, which raises `ContractError` when a target fails, and
    `working_copy_folder`, which runs a target in the working copy as the implementer's user
    (TD-33). `ContractError` is one of `RUN_ENDING_ERRORS`.
  - `quality_review` in `loop/reviewers.py`, `run_fact_checker` in `loop/fact_check.py` and
    `run_fix_validator` in `loop/fix_validation.py`. Each runs `make setup` in its copy before its
    role starts, and phase 8's carry-on goes through the same code. `doc_review` runs no setup,
    since the doc reviewer's shell is limited to set commands.
  - The citations of TR-23, TR-51, TR-439-2 and TR-381-8: the comments in `quality_review`,
    `run_fact_checker` and `run_fix_validator`, and the tests `loop/test_contract.py`,
    `loop/test_run_as_role_users.py`, `loop/test_run_fact_checker.py`,
    `loop/test_run_fix_validator.py` and `review/test_review.py`. The top comments of
    `prompts/fact-checker.md`, `prompts/fix-validator.md` and
    `plugin/skills/standards/project-contract.md`, which restate the items.
- **The new code.** In `start_resumed`, `make("setup", working_copy_folder(copy))`, after the move
  on the board.
- **Where it joins.**
  - The requirement under "Spec changes the build makes" goes in T-SEC-4. It replaces TR-23, TR-51
    and TR-439-2 there, and TR-381-8 in T-SEC-15, and takes TR-381-8's Why. Each of their citations
    moves to it. TR-34, TR-52 and TR-439-3 stay as they are.
  - In `project-contract.md`, the sentence on `make setup` in the quality reviewer's copy covers
    each copy whose role runs the project's code, and a resumed run's working copy. The top
    comments of the three files name the new requirement in place of the items they restated.
- **Decisions.**
  - The setup in the copies other than the working copy needs no new code, since phase 8 carries
    each role on through the function that runs the setup before it. This phase checks that each
    such carry-on runs it.
  - The setup in the working copy runs once, as the resume starts, since the implementer's later
    jobs work in the same copy in the same SFE.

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

#### Code design

- **The code it builds on.** `plugins/operations/agents/run-supervisor.md`:
  - its checklist;
  - "The acceptance tests are on the issue's acceptance branch", which comes before the run starts;
  - "The run has started, with fewer than 4 SFEs running", with the command that counts the SFEs
    and the command that starts the run;
  - "The run's outcome is handled", with its kinds of outcome, and its rule of one rerun in all;
  - "The issue orchestrator has your summary", whose outcomes are `merged`, `split` and `needs the
    owner`.

  Its tools are Bash, Read, Write, Edit, Monitor, TaskStop and Agent. Bash runs a command in the
  background, and Claude Code tells the agent when it ends. Phase 6's `--resume`,
  `--wait-for-reset` and container label. Phase 2's `usage_limit` in `run-end.json`.
- **The new code.**
  - A section, before the acceptance tests' section, for a run its machine stopped. It says how to
    see the issue's status on the board: `gh issue view <number> --repo <owner/name> --json
    projectItems`. It says how to find the issue's newest run folder: in the folder
    `FACTORY_RUNS_FOLDER` names in the `.env` file the run supervisor uses, else in
    `~/.local/share/software-factory/runs`, the folder whose `run.json` has no `entrypoint`, the
    repo and the issue number as its `arguments`, and the latest `started_at`. It says how to see
    that no SFE runs it: `docker ps --quiet --filter label=software-factory.run-folder=<name>`.
  - The command that resumes a run: `bash tools/run-sfe.sh --wait-for-reset --resume <owner/name>
    <issue number>`.
- **Where it joins.**
  - The checklist gets the machine stop's check before the acceptance tests.
  - The start section gives `--wait-for-reset` in the start command, says to start the command in
    the background, wait for Claude Code's notice that it ended, and read nothing while it runs. It
    counts the SFEs before a resume, as before a run.
  - The outcome section gets the usage limit, the resume after a fluke in place of a rerun, a
    refused resume, and the turn cap, as phase 10's list says. Its rule of one rerun counts a
    resume after a fluke, and no resume after the usage limit or a machine stop.
- **Decisions.**
  - The run supervisor reads the usage limit's type from `run-end.json`'s `usage_limit`, not from
    the reason's text, since the field holds the limit's type alone, as the rate limit event gives
    it.
  - It finds the newest run by `run.json`, as `--resume` does, not by the run folder's name, since
    two repos can give the same name.

## Retiring

Phase 10's issue retires the blueprint. Each fact under "How a resumed run carries on" that no spec
item holds moves to a comment on the code that carries it out, such as the copies folder's name in
`tools/run-sfe.sh`, and the job list's lines where the workflow writes them.
