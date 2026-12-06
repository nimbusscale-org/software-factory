---
status: active
retired:
issues: [543, 544, 545, 546, 547, 548]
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
  newest run on the machine (FR-381-1). It finds the run by its run folder. It takes `--env` and
  `--wait-for-reset`, as a run does. It refuses to be given with `--factory`, `--image`, `--review`,
  `--plan` or `--entrypoint`, and says so, since a resume uses the run's own image (TD-381-5) and
  the implementation loop's command.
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
they replace, and those citations move in the same change as the code. Each new item gets its ID
from the issue of the phase that adds it, as new items do: #545 for phase 4, #546 for phase 6, and
#547 for phase 9. So the check of new spec items' IDs (FR-468-1) passes in that issue's run. Until
then, this blueprint names each one by what it says, since an ID the specs don't hold yet fails the
doc check.

Phase 4 replaces TR-8 with the two requirements below, in T-SEC-10, and adds the second one to the
requirements TD-381-1 says it meets.

- **The removal of the copies:** "When a run opens its PR, or is refused, the workflow shall remove
  the run's copies."
- **The keeping of the copies:** "When a run ends after the admission phase without opening its PR,
  the workflow shall keep the run's copies." Its Why: a resume needs them, for the reason TR-381-5
  gives. Its accepted gap: the copies of a run that's never resumed stay on the machine until the
  owner deletes them. Some of their files belong to the roles' users (TD-32), so deleting them by
  hand can need root. This is accepted because few runs stop partway.

Each citation of TR-8 moves to the one of the two that fits it. TR-8 is cited in the code, the
tests, `docs/factory-overview.html`, and the retired blueprints `implementation-loop.md` and
`running-on-a-project.md`.

Phase 6 adds one requirement to F-SEC-11, after FR-381-14. It narrows FR-381-1, as the section's
other refusals do.

- **The refusal of a run with no job list:** "When the factory is asked to resume a run whose run
  folder holds no record of the run's jobs, the factory shall refuse the resume." It gets no Why,
  since FR-381-2 makes its reason clear: without the record, a resume can't tell which jobs
  finished.

Phase 8 adds an accepted gap to TD-12, which keeps its ID, since its decision stays the same.

- **The gap in the list of reviews:** "When a run stops during its round after one reviewer's
  review is added to the run folder's list of reviews, and before another reviewer's review ends,
  that entry keeps the IDs it got then, which can differ from the IDs the resumed run gives the
  same findings. This is accepted because the entry still holds what the reviewer handed back, and
  the list is only added to."

Phase 9 replaces TR-23, TR-51, TR-439-2 and TR-381-8 with one requirement, in T-SEC-4.

- **The environment in a role's copy:** "When the workflow starts or resumes a role whose shell
  isn't limited to set commands, the role's copy shall hold the environment the project setup
  builds." Its Why is TR-381-8's. TR-381-8 holds the part of it that resumes need until then, since
  it replaces no item and nothing cites it yet.

Each citation of the four items moves to the new requirement. TR-23, TR-51 and TR-439-2 are cited
in the code, the tests, the fact checker's and the fix validator's prompts,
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
- It records the ID in `run.json`, as `image_id`, next to the image's name it already records as
  `image`, such as `software-factory-sfe:latest`. It does so for every command the SFE runs, as it
  records the name.

### The usage limit

Phase 2 builds it, from FR-381-11.

- The Agent SDK sends a rate limit event among a session's messages. It gives the limit's type,
  such as `five_hour` or `seven_day`, its status, and when it resets. The status `rejected` says
  the limit was reached. The last rate limit event a session sends is the one that counts, since a
  later event says the limit's state changed.
- When a session the workflow runs ends with an error, other than at its turn cap, and the last
  rate limit event it sent says the limit was reached, the reason its job aborts with names the
  limit, by the type the event gives, and when it resets, as a time in UTC, such as
  `2026-12-06 23:00 UTC`. That holds for each role's session, and for each of the comment check's
  calls. An event that leaves out the type or the reset time still counts, and the reason leaves out
  what the event doesn't give.
- The record of how the run ended (FR-429-2), the run folder's `run-end.json`, also holds the
  limit's type and its reset time, as fields of their own: `usage_limit`, the type as the event
  gives it, and `usage_limit_resets_at`, the reset time as an ISO 8601 time in UTC, such as
  `2026-12-06T23:00:00Z`. Each is `null` when the run didn't end on the usage limit, or when the
  event didn't give it. `--wait-for-reset` reads them there.

### The copies folder

Phase 3 builds the folder in `tools/run-sfe.sh`. Phase 4 puts the run's copies in it.

- `tools/run-sfe.sh` makes a holder folder for each run's copies, next to the run folder
  (TD-381-1). Its name is the run folder's name with `-copies` after it, such as
  `20261127T143000Z-nimbusscale-dust-law-1-copies`. Only the owner can open it, mode 700, as for the
  run folder (FR-91). The roles' users have IDs that other people on the machine can have, so the
  holder is what keeps them out of the copies.
- The holder holds one copies folder, named `copies`, with mode 711. `tools/run-sfe.sh` mounts only
  the copies folder in the SFE, at `/home/sfe/copies`, the same for every run and every resume. In
  the SFE, each role's user can pass through it, but not list it, and reaches its own copies
  through each copy's group, as TD-32 has it in the SFE today.
- It makes a holder only for the implementation loop's command: not for the review command, the
  plan command, or another command `--entrypoint` names.
- The workflow puts each of a run's copies in the copies folder, at a path that names its job
  (TD-381-2). A copy's path is never a temporary folder's random name. Each job still gets a copy of
  its own (TD-23). The paths in the copies folder are:
  - `working-copy/<repo's name>`, the working copy. The workflow makes `working-copy`, gives it the
    implementer's group with mode 770, and the implementer's user makes the working copy in it, as
    it does in the working copy's folder today.
  - `round-<round number>/<role user's name>`, for the round's review copies and check copy, such
    as `round-1/quality-reviewer` and `round-1/fact-checker`.
  - `round-<round number>-fix-check-<check number>/fix-validator`, for the validation copy of the
    fix validator's first or second check on that round's answers (FR-440-4).

  The workflow makes each folder around a copy, such as `round-1`, with mode 711, so each role's
  user can pass through it to its own copy.
- A copy other than the working copy is still removed when its job finishes, as today. When its job
  aborts or is stopped, such as on the usage limit, or when the round's task group stops the other
  reviewer, the copy stays, since a resume carries that job on in it (TR-381-5). The two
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

- It's `jobs.jsonl` in the run folder, with one JSON object a line. The workflow adds each line as
  it happens, as it does for `agents.jsonl`. Each line's `line` field says which kind of line it
  is.
- Its first line, written before the workflow clones the project's repo, names the run branch:
  `{"line": "run_branch", "run_branch": <the run branch's name>}`. A resume that runs the admission
  phase again then uses the same name (FR-381-3), and `--resume` looks for the run's PR by it.
- It has two other kinds of line:
  - **A start**, `{"line": "start", "kind", "count", "session_id", "copy"}`. A role's job starts a
    new session: the job, the session's ID, and the path of the role's copy in the SFE, such as
    `/home/sfe/copies/round-1/quality-reviewer`. The workflow picks the session's ID itself, with
    the Agent SDK's `session_id` option, and writes the line after the job's copy is made and before
    the role starts. A role that stops before its result leaves no session ID in `agents.jsonl`
    (FR-46), so without this line a resume couldn't find its transcript. A job that resumes a
    session the run already started, such as the implementer's answer to the round (TD-3), gets no
    start, since the session's own start names it.
  - **A finish**, `{"line": "finish", "kind", "count", "handed_back"}`. A job finishes: the job,
    and what it handed back, as a JSON object.
- A line names what it's for by its kind and its count. The kind is one of `admission`,
  `factory_label`, `parent_issue_move`, `issue_move`, `acceptance_commit`, `implementer`,
  `check_step`, `comment_check`, `quality_reviewer`, `doc_reviewer`, `fact_checker` and
  `fix_validator`. The count is the job's place among the run's jobs of that kind, from 1, in the
  order the workflow's code calls them. A job's start and its finish have the same count. Jobs that
  run at the same time, such as the reviewers (TD-22), are of different kinds, so their counts don't
  depend on which one ends first.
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
  again in a resume, and can leave a second line for it in another list. A copy other than the
  working copy is removed just before its job's finish, so a stop between the two leaves a run that
  `--resume` refuses (TR-381-5). Both are accepted, since the gap is a few milliseconds long.
- The workflow checks each line against its schema when it reads the list (TR-14). A last line that
  a machine stop cut off counts as not written. Any other line that doesn't fit ends the resumed
  run, as "Carrying on from the job list" says.
- **A line a machine stop cut off.** The workflow appends to each list in the run folder, and to each
  transcript there. So as a resumed run starts, before it writes anything, the workflow cuts each
  such file back to its last line end. Otherwise the resumed run's first line would join the cut-off
  one, and a later resume would find a broken line in the middle of the file.

### `--resume` in `tools/run-sfe.sh`

Phase 6 builds it.

- **Finding the run.** It finds the issue's runs in the folder that holds the run folders (FR-39),
  by each run folder's `run.json`. A run of the issue has no entrypoint, and its arguments are the
  repo and the issue number. The newest run is the one whose `started_at` is latest. It doesn't go
  by the run folder's name, since a repo's owner or name can hold a hyphen, so two repos can give
  the same name.
- **Refusing.** It refuses with every reason that holds (FR-381-7), and changes nothing:
  - The issue has no run on the machine (FR-381-4). It then checks nothing else.
  - The run opened its PR (FR-381-13). It counts the run as having opened one when its recorded end
    says so, or when GitHub has a PR, in any state, whose head is the run branch the job list names.
    The second check covers a run that stopped after it opened its PR and before it recorded its
    end, which takes several calls to GitHub. When it can't ask GitHub, it ends with the reason, and
    changes nothing.
  - An SFE that runs it is still going (FR-381-5). `tools/run-sfe.sh` gives each SFE's container
    the label `software-factory.run-folder`, whose value is the run folder's name, for runs, the
    review command and the plan command alike. `--resume` looks for a running container with the
    run's label.
  - Its factory version ends in `-local`, so it used a checkout of the factory's repo (FR-381-6,
    TD-25).
  - A copy that a resumed agent worked in isn't in its copies folder (TR-381-5). Those are the
    working copy, when the job list has the admission phase's finish, and the copy of each start
    that has no finish. The job list gives each one's path in the SFE, and the copy is at the same
    path under the holder's copies folder.
  - The run's factory code isn't on the machine (FR-381-14): `run.json` records no image ID, or
    the image with that ID is gone.
  - The run folder has no job list, so TD-381-6 can't hold. This is the refusal phase 6 adds to
    F-SEC-11, under "Spec changes the build makes". A run started while only some of phases 1, 3
    and 5 had merged is one. So is a run that stopped before it wrote its job list, which did no
    work a new run would do again.
- **The copies folder.** When the run's holder or its copies folder isn't there, such as for a
  refused run, `--resume` makes them again, with the modes a run gets. Docker would otherwise make
  the mounted folder as root, which the SFE's user can't write in, and the holder wouldn't keep
  others out.
- **Recording the resume (FR-381-10).** It adds a line to `resumes.jsonl` in the run folder, the
  list of the run's resumes. The line holds `resumed_at`, when the run was resumed, as `run.json`
  writes `started_at`, and `previous_end`, the end the run had before it as `run-end.json` held it,
  or `null` when its machine stopped. It then removes `run-end.json`. So that file holds only the
  run's last end (FR-429-2), and holds none while a resumed run goes, as for a run that's going.
- **Starting the SFE.** It starts the SFE from the image whose ID `run.json` records (TD-381-5). The
  SFE gets what the run had: the run folder and the copies folder at the same paths, the run
  folder's name, and the factory version from the image. It runs the implementation loop's command
  with the run's repo, its issue number, and a `--resume` option. The workflow reads which run it
  carries on from the run folder, mounted where a run's always is.
- **`--wait-for-reset`.** `tools/run-sfe.sh` takes this option for a run and for a resume, and
  refuses it with `--review`, `--plan` or `--entrypoint`, since only a run records its end. When the
  run's recorded end says it ended on the 5-hour limit, `usage_limit` being `five_hour` with a reset
  time, the script waits, once the SFE has ended, until a minute after the limit resets, and then
  exits as it would have. It waits for no other limit, since another limit can reset days later.
  The run supervisor gives it, so it makes no model call before the limit resets: its own calls
  draw on the same subscription, and would fail until then.

### Resuming an agent from its transcript

Phase 7 builds it, from TD-381-3 and TR-381-4.

- The workflow puts the session's files from the run folder back where the role's Claude Code keeps
  them: in the role user's Claude Code config folder, under the project key of the copy's path. They
  are the session's transcript, its subagents' transcripts, and its tool results. The workflow
  writes them as the role's user, since only that user can open its home (TD-32). A transcript's
  last line that a machine stop cut off is gone by then, as "The job list" says. Then it resumes the
  session as it does within a run (TD-3).
- The workflow copies a session's tool results into the run folder only once the session's stream
  ends. So after a machine stop, the session that was going has none there, and none are put back.
  That's accepted, since the transcript keeps the start of each long output.
- The project key is the name of the folder that holds the session's transcript in the run folder's
  `transcripts`, since the transcript store files each session there under the key Claude Code gave
  it.
- The transcript store still gives the Agent SDK no session to load, for the reason the comment on
  its `load` gives.
- Claude Code finds the session under the same project key, since the copy is at the same path
  (TD-381-2).
- The resumed session's new lines go on in the same transcript in the run folder (FR-40).
  `agents.jsonl` gets a line for the resume, marked as resumed (FR-46).
- The workflow puts a session's files back once in each SFE, the first time it resumes the session
  there. A session the workflow started in the same SFE needs none, since its files are already
  there.
- **The message (TR-381-4).** The first message each agent gets in a resumed run's SFE starts with
  the notice TR-381-4 gives. What follows the notice depends on whether the session's transcript
  holds the job's own message, after the session's last result:
  - When it does, the job didn't finish. The notice asks the agent to carry on its task and hand
    back its result.
  - When it doesn't, the job's own message follows the notice. That's the case for an agent resumed
    later in the run, such as the implementer after the round (TD-3), and for a job whose message
    the machine stopped as the workflow sent it.

### Carrying on from the job list

Phase 8 builds it, from TD-381-6. Phase 9 adds the environment.

- A job with a finish, which TD-381-6 doesn't run again, changes nothing. It makes no commit, adds
  no line to the run folder's lists, makes no change on GitHub and starts no role.
- What a job hands back, whether from its run or from its finish, changes the run's state in the
  workflow's process the same way, such as the findings the run keeps, or the acceptance test files
  the run has put back. So the workflow applies it after the job, not inside it.
- The first job with no finish carries on, as one of these:
  - **A role's job whose session has a transcript in the run folder.** The session is the one the
    job's start names, or, for a job that resumes a session, the one that session's start names.
    The workflow resumes that session (TD-381-3), as "Resuming an agent from its transcript" says.
    The job's copy stays as the stop left it.
  - **A role's job whose new session never started,** since it has no start, or its session's
    transcript has no line. The workflow starts the role, as the run would have. A job that has a
    start keeps the session ID and the copy's path the start names, and gets no second start. When
    the job's copy isn't the working copy, the workflow first makes the copy again from its start,
    since whatever the stop left in it is half made.
  - **A job of the workflow's own code,** such as the check step or the comment check. It runs again
    from its start.
- The jobs after it run as in any run. The workflow's code counts the check step's tries (FR-163) as
  it goes, so the tries that finished jobs used still count. A resume then gives no more tries than
  the run had left.
- When the run stopped during its round, each reviewer whose review has a finish keeps it. Each
  other reviewer carries on, and they run at the same time, as in any round (TD-22). The workflow
  adds to the run folder's list of reviews (FR-63) each of the round's reviews that the list doesn't
  hold yet, with the finding IDs the whole round gives them (TD-12). The stopped run can have added
  some or all of them: all of them when it stopped after the list got them, or only the ones that
  ended when another reviewer's job aborted. In that last case, the earlier entry numbers its
  findings over the reviews that had ended, so its IDs can differ from the ones the PR gives.
  That's the gap phase 8 adds to TD-12, under "Spec changes the build makes".
- A fix validator check that stopped partway goes on in its session. That keeps TR-439-4, since the
  check started in a new session.
- **A run with no finish for its admission phase,** one refused or one whose machine stopped before
  the phase ended. The resumed run removes the working copy, if it's there, and runs the admission
  phase again from its start, in a new clone. When the job list names no run branch, since the stop
  cut off its first line, the resumed run names the run branch as a new run does, and writes the
  line.
- **A run whose admission phase had ended** counts as admitted from the resume's start, since the
  run was never refused. So an error in the resume's steps below ends it without a PR (FR-13,
  FR-14), not as refused, and keeps its copies.
- **The resume's steps.** A run whose admission phase had ended takes these steps once, just before
  the first job it carries on: the board move below, then the project setup that phase 9 adds. When
  every job has a finish, it takes them before it pushes the run branch. By then each finished job
  has been read back, so the run's state is as the stopped run left it, such as the acceptance test
  files it had put back. A replayed job changes nothing, so the steps still come before any job
  that runs. An error in them ends the run as an error in the job they come before would, so it
  puts the run branch on GitHub (FR-34) once that job is in the implementation phase, and puts back
  the acceptance test files first (FR-68).
- **A job list the workflow can't read,** with a line that doesn't fit that isn't a cut-off last
  line. A line comes after the run branch's line only once the admission phase has ended, so such a
  run counts as admitted. The workflow reads the lines before the bad one, and ends the resumed run
  with a reason that names the line, as an error in the resume's steps does: without a PR (FR-13,
  FR-14), with its copies kept, and with the run branch on GitHub (FR-34). When the bad line is the
  admission phase's finish or the run branch's line, the workflow takes what that line would have
  given from elsewhere, to end the run: the issue from GitHub, as the admission phase reads it, the
  working copy at its path in the copies folder, and the run branch's name from the branch the
  working copy is on. When the bad line is the admission phase's finish, it ends the run before any
  job, and puts back no acceptance test files, since the records of them come after that line.
- **The board.** In the resume's steps, a run whose admission phase had ended moves the issue to In
  development (FR-381-9). When the admission phase runs again, FR-11 moves it as the
  implementation phase starts, and a refusal leaves the board as it is (FR-514-1).
- **The commit a stopped run made.** A run that ends partway commits the changes no result holds,
  with a fixed message (TD-9), and pushes the run branch (FR-34). The resumed run keeps that commit,
  and its next push adds to it. So the run branch on GitHub is never rewritten. A machine stop makes
  no such commit, and its changes stay in the working copy, not committed. Either way, a job of the
  implementer counts its changes from the commit it started from, not from the working copy's last
  commit. So a result whose changes are all in that commit still changes files (TR-35), and still
  goes through the check step (FR-162). The review diff (TR-3) then holds the same changes as it
  would with no stop.
- **The PR's comment.** The starts the run's PR comment lists as past their turn budget come from
  every start of the run, so a resumed run reads the starts before it from `agents.jsonl`.
- **The environment,** which phase 9 adds (TR-381-8). In the resume's steps, a run whose admission
  phase had ended runs the project setup in the working copy, as the implementer's user (TD-33).
  The run ends when it fails (TR-381-7). Each other copy whose role is resumed gets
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

- **`tools/run-sfe.sh`.** After the block that builds the image from `origin/main` when it's stale,
  it reads `image_id` with `docker image inspect --format '{{.Id}}' "$image"`. The two reads of the
  image's labels below it, `software-factory.sfe-uid` and `software-factory.version`, and the
  `docker run`, then name `$image_id` in place of `$image`.
- The inline Python that writes `run.json` takes the ID as one more argument, and writes it as
  `image_id`, next to `image`.
- **`README.md`.** The `run.json` item in the run folder's list names the image's ID.
- Reading the ID once, after the build, is what makes the recorded image the one that runs. A second
  `docker image inspect` by name could see an image another script built in between.

### Phase 2. Say which usage limit a run hit

- Give the limit and when it resets in the reason a job aborts with, and in the record of how the
  run ended, as "The usage limit" says.

Done when a run that hits the usage limit ends with a reason that names the limit and when it
resets, and records both in its run folder.

#### Code design

The code it builds on:

- `roles/run.py`: `Streamed.read` reads a role's messages, and `ended_with_result` and
  `schema_result` raise `RoleFailedError` with the reason a role's job aborts with. The turn cap's
  reason comes from `schema_result`, for the subtype `error_max_turns`.
- `loop/comment_check.py`: `ask` reads one call's messages and raises `CommentCheckError`.
- `loop/run.py`: `run_in` calls `end_run(services, issue, reason)` with `str(error)` for each error
  in `RUN_ENDING_ERRORS`, and `end_run` calls `record_ended_without_pr`.
- `loop/run_end.py`: `RunEnd`, `record_ended_without_pr`.

The new code:

- **`roles/usage_limit.py`**, a new module.
  - `UsageLimit`, a frozen dataclass: `limit_type: str | None`, the event's `rate_limit_type`, and
    `resets_at: datetime | None`, the event's `resets_at` as a time in UTC.
  - `reached_limit(event: RateLimitEvent) -> UsageLimit | None`: the limit, when the event's
    status is `rejected`, else None.
  - `limit_sentence(limit: UsageLimit) -> str`: the sentence the reason ends with, such as "It
    reached the `five_hour` usage limit, which resets at 2026-12-06 23:00 UTC." It leaves out the
    type or the time when the limit has none.
- `RoleFailedError` and `CommentCheckError` each take a keyword `usage_limit: UsageLimit | None =
  None`, and keep it as an attribute of that name.
- `Streamed` gets `usage_limit: UsageLimit | None`, which `read` sets from each `RateLimitEvent`,
  so the last one counts.
- `RunEnd` gets `usage_limit: str | None` and `usage_limit_resets_at: datetime | None`.
  `record_ended_without_pr` takes `usage_limit: UsageLimit | None`, and writes both. The other two
  records write `None` in both.

Where it joins the existing code:

- `RoleRunner._run`: when `streamed.usage_limit` isn't None and the session ended with an error
  other than its turn cap, the `RoleFailedError` it raises has the reason with `limit_sentence`
  after it, and `usage_limit` set.
- `ask`: the same, from the `RateLimitEvent`s among the call's messages, for each
  `CommentCheckError` it raises on a call that ended with an error.
- `end_run` takes `usage_limit: UsageLimit | None`, and passes it to `record_ended_without_pr`. Each
  call in `run_in` passes the limit of the error it ends the run on, through a new
  `usage_limit_of(error: BaseException) -> UsageLimit | None`, which reads the attribute from a
  `RoleFailedError` or a `CommentCheckError`, and hands back None for any other error.

The decisions reading the code settles:

- `end_run` is called with the error's text, so the limit can't reach the record through it. It
  takes the limit as an argument of its own.
- The reviewers' task group and the comment check's task group each raise the first error of the
  group as it is, so its `usage_limit` reaches `run_in` with no change to them.
- The admission phase makes no call to Claude, so a refused run never ends on the usage limit.
  `record_refused` writes no limit.

### Phase 3. The copies folder in `tools/run-sfe.sh`

- Make the holder and its copies folder for each run, mount the copies folder, run Docker as a
  child, and remove the holder once its copies folder is empty, as "The copies folder" says.
- Add the holder to the README's account of the run folder.

Done when each run gets a copies folder at the fixed path in its SFE, and a run that leaves it
empty leaves no holder behind.

#### Code design

- **`tools/run-sfe.sh`.** Where it makes the run folder, when `$entrypoint` is empty, it makes the
  holder at `"$run_folder-copies"` with `mkdir --mode 700`, and the copies folder in it with
  `mkdir --mode 711`. It adds `--volume "$holder/copies:/home/sfe/copies"` to `docker_args`.
- The `exec docker run` becomes `docker run ... &`, with a `trap` on INT and TERM that sends the
  same signal to Docker's process, and a `wait` that it repeats until Docker's process has ended,
  since a trapped signal ends a `wait` early. It then removes the copies folder and the holder with
  `rmdir`, which leaves them when the copies folder holds anything, and exits with Docker's exit
  code. The two tokens stay out of the command line, as the comment above `docker run` says.
- **`loop/command.py`** gets `COPIES = Path("/home/sfe/copies")`, next to `RUN_FOLDER`, where
  `tools/run-sfe.sh` mounts the copies folder. Phase 4 uses it.
- **`README.md`.** The account of the run folder says each run of the implementation loop's
  command also gets a holder next to it, named `<run folder>-copies`, which holds the run's copies
  while the run can be resumed, and which `run-sfe.sh` removes when the run leaves it empty.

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

The code it builds on:

- `git/working_copy.py`: `working_copy`, a context manager that clones the working copy at a path,
  as the implementer's user, in a folder it gives the implementer's group with mode 770, and
  removes it when its block ends (TR-8). `remove_as` in `role_users.py` removes a folder that holds
  a role user's files.
- `loop/run.py`: `Services.home`, the folder that holds each run's working copy, and
  `run_from_start`, which makes the working copy's path from it and runs the run inside
  `working_copy`'s block. `WorkingCopyLeftError` says the removal failed once the run had its
  outcome.
- `git/review_copy.py`: `review_copy`, a context manager that makes a review copy in a new
  temporary folder, and removes it as the reviewer's user when its block ends.
- `loop/reviewers.py`: `ReviewContext`, and `review_in_copy`, which runs a reviewer in a review
  copy. `loop/fact_check.py`: `run_fact_checker`. `loop/fix_validation.py`: `run_fix_validator`.
  `loop/fix_checks.py`: `FixCheck` and `fix_check`, which `validate_fixes` calls once for each of
  the fix validator's checks.
- `loop/rounds.py`: `review`, which makes the round's `ReviewContext`.
- `loop/work_on_github.py`: `with_work_on_github`, whose comment says a role's changes not yet
  committed would be lost with the SFE.

The new code:

- `working_copy` becomes `make_working_copy(remote, run_branch, path, user) -> WorkingCopy`, a plain
  async function that clones as today and removes nothing.
- **`git/copies.py`**, a new module, with `remove_copies(copies: Path, users: RoleUsers) -> None`.
  It removes everything in the copies folder: each copy as the role's user whose group the copy's
  folder has (TD-32), with `remove_as`, then the folders around them as the workflow's user.
- `Services.home` becomes `Services.copies: Path`, the copies folder. `RunContext` gets `copies:
  Path` too.
- `ReviewContext` gets `copies: Path | None`: the folder each of its copies is made in, at a
  folder named for the role's user, or None to make each copy in a new temporary folder, as today.
  It defaults to None, so the review command, the plan command and the evals keep their copies in
  the SFE.
- `review_copy` takes `path: Path | None`: where to make the copy, or None for a new temporary
  folder. With a path, it makes the folders around it with mode 711, and removes the copy only when
  its block ends with no error. An error, or a cancel such as the round's task group stopping the
  other reviewer, leaves the copy where it is. With None, it removes the copy however its block
  ends, as today.
- `FixCheck` gets `check_number: int`, 1 or 2, which `validate_fixes` gives each check.

Where it joins the existing code:

- `run_from_start` makes the working copy at `services.copies / "working-copy" / repo.name` with
  `make_working_copy`. It calls `remove_copies` when the run opens its PR and when it's refused,
  and on no other end. A refusal includes the one `run` records for an error it doesn't handle
  before the admission phase ends. A failure of that removal still raises `WorkingCopyLeftError`.
- `command.main` passes `copies=COPIES` in place of `home`.
- `review` gives its `ReviewContext` `copies=context.copies / f"round-{round_number}"`, and
  `fix_check` gives its own `context.copies / f"round-{n}-fix-check-{check_number}"`.
- `review_in_copy`, `run_fact_checker` and `run_fix_validator` each pass `review_copy` the path
  `review_context.copies / user.name`, or None when `copies` is None.
- The comment in `with_work_on_github` says the commit puts the changes on GitHub with the run
  branch (FR-34), in place of saying they'd be lost with the SFE.
- Each `TR-8` in the code and the tests moves to the one of the two new requirements that fits it.

The decisions reading the code settles:

- The working copy's folder is the workflow's, with the implementer's group and mode 770, since
  only the implementer's user can make the working copy, and git refuses a repo another user owns
  (TD-33).
- Each review copy, check copy and validation copy is still the workflow's, shared through the
  role's group with `share_tree`, as today. Only its path, and its removal when its job doesn't
  finish, change.
- `review_copy` removes the copy in a `finally`, so it would remove the copy of a job that aborts,
  such as on the usage limit. A resume carries that job on in its copy, and refuses when it's gone
  (TR-381-5), so a copy at a path stays unless its job finished. `remove_copies` clears it when the
  run opens its PR or is refused.
- The fix validator's two checks in a round each need a path of their own, so a stop in the second
  check never finds the first check's copy at its path. `FixCheck` holds which check it is, since
  `fix_check` makes the check's `ReviewContext`.

### Phase 5. Record each job in the job list

- Pick each new session's ID in the workflow, and write the job list, as "The job list" says.
- Add the job list to the README's list of what the run folder holds.

Done when a run's job list names its run branch, and holds a start for each role's new session and
a finish for each job that finished, with what it handed back.

#### Code design

The code it builds on:

- `loop/run.py`: `run_from_start`, `admission` and `AdmittedRun`, then `run_in`, which adds the
  `factory` label, moves the parent issue and the issue, and commits the acceptance test files with
  `take`, before `work_and_rounds`.
- `loop/rounds.py`: `work_and_rounds`, which starts the implementer, keeps its result with
  `keep_result`, and calls `checked`, `answer_comment_check`, `review` and `validate_fixes`.
  `loop/run_context.py`: `checked`, which resumes the implementer for each try (FR-163), and
  `keep_result`, which keeps the result's declines, puts back the acceptance test files and commits.
  `loop/comment_answer.py`: `answer_comment_check`. `loop/fix_checks.py`: `validate_fixes` and
  `fix_check`.
- `loop/reviewers.py`: `run_reviewers`, `review_in_copy`, `quality_review` and `doc_review`.
  `loop/fact_check.py`: `run_fact_checker`. `loop/fix_validation.py`: `run_fix_validator`.
- `roles/run.py`: `RoleRunner.start`, and `role_options` in `roles/definition.py`, whose
  `session_id` argument is the session to resume.
- `loop/command.py`: the run folder's file names, such as `AGENT_LIST`.

The new code:

- **`loop/job_list.py`**, a new module:
  - `JobKind`, a `Literal` of the twelve kinds "The job list" names.
  - `JobId`, a frozen dataclass: `kind: JobKind` and `count: int`.
  - The lines, as Pydantic models (TD-10) that forbid extra fields: `RunBranchLine`, `StartLine` and
    `FinishLine`, with the fields "The job list" gives, and `JobListLine`, their union told apart by
    `line`.
  - `Jobs`, the run's job list. `Jobs(path: Path | None)` keeps no list when `path` is None, as
    `run_end` does.
    - `write_run_branch(name: str) -> None` writes the first line.
    - `async run[T](kind: JobKind, job: Callable[[JobId], Awaitable[T]], record: TypeAdapter[T])
      -> T` gives the job the next count of its kind, runs it, and writes its finish, with what it
      handed back dumped by `record` in JSON mode, by alias. A job that raises gets no finish. A
      finish is read back with `record.validate_json`, so the round trip goes through the same
      names. `Issue`, in the `admission` finish, is a GitHub reply whose fields have camel-case
      aliases, and a dump by field name wouldn't load back. A test checks the round trip for each
      kind's type.
    - `session(job: JobId, copy: Path) -> str` picks a new session ID, a UUID, writes the job's
      start with `copy`, and hands back the ID.
- `RoleRunner.start` takes `session_id: str | None = None`, the new session's ID, or None to let
  Claude Code pick one. `role_options` takes it as `session_id`, the Agent SDK's option of that
  name, and its argument for the session to resume is renamed `resume`.
- **What each kind hands back,** each a type Pydantic can check:
  - `admission`: `AdmittedRun`, which gets `start: CommitId` and `working_copy: Path`, the commit
    the run branch starts from and the working copy's path.
  - `factory_label`, `parent_issue_move` and `issue_move`: None.
  - `acceptance_commit`: `TakenTests`, with its `changed` empty.
  - `implementer`: `ImplementerJob`, a new frozen dataclass in `loop/run_context.py`: `result:
    ImplementerResult`, `session_id: str`, `started_from: CommitId`, the working copy's last commit
    before the role ran, `commit: CommitId | None`, the commit of its changes or None when it
    changed no file, and `put_back: list[str]`, the acceptance test files it put back (FR-68).
  - `check_step`: `list[CheckFailure]`.
  - `comment_check`: `list[FlaggedComment]`.
  - `quality_reviewer` and `doc_reviewer`: the reviewer's result, from which the workflow makes the
    `Review` again with the reviewer's findings function.
  - `fact_checker`: `FactCheckerResult`. `fix_validator`: `FixValidatorResult`.
- `implementer_job(context: RunContext, kept: Kept, role, message: str, resumes:
  RoleOutcome[ImplementerResult] | None) -> ImplementerJob`, in `loop/run_context.py`. It runs one
  `implementer` job: it takes `kept.head` as `started_from`, starts the role with a session from
  `Jobs.session`, or resumes `resumes`, then puts back the acceptance test files and commits, as
  `keep_result` does. `apply_implementer_job(context, kept, job: ImplementerJob) ->
  RoleOutcome[ImplementerResult]` then keeps the result's declines in `kept`, adds `put_back` to
  `context.taken.changed`, sets `kept.head` to the job's commit when it made one, and hands back
  the outcome the next resume needs. `keep_result` goes, since the two of them do its work.
- `Kept` gets `head: CommitId`, the working copy's last commit as the jobs' records give it.
  `work_and_rounds` makes `Kept` before the first job, with `head` the commit of the acceptance test
  files when the run made one, else the commit the run branch starts from.
- `Reviewer` gets `kind: JobKind`, the `TypeAdapter` of its result, and `findings`, its findings
  function, such as `quality_reviewer_findings`. Its `review` hands back the reviewer's result, and
  `review_in_copy` makes the `Review` from it.
- `ReviewerStart` gets `jobs: Jobs`, from `review_context.jobs`, and `job: JobId`, so
  `quality_review` and `doc_review` can call `Jobs.session`. `run_fact_checker` and
  `run_fix_validator` reach the `Jobs` through their `ReviewContext`, and each take `job:
  JobId | None = None`, the job they run as. With None, as in the review command and the evals,
  they write no start, and Claude Code picks the session's ID.
- `ReviewContext` gets `jobs: Jobs`, which defaults to a `Jobs` that keeps no list, for the review
  command, the plan command and the evals. `RunContext` gets `jobs: Jobs`.
- `Services` gets `job_list: Path | None = None`, the job list's path, or None to keep no list, as
  `run_end` is. `command.main` passes `RUN_FOLDER / JOB_LIST`, with `JOB_LIST = "jobs.jsonl"`.

Where it joins the existing code:

- `run` makes `Jobs(services.job_list)`, and `run_from_start` writes the run branch's line before
  the clone. The admission phase, from `check_issue` to the end of `admission`, runs as one
  `admission` job, with the clone in it.
- `run_in` runs each of its four steps through `jobs.run`, with its kind.
- Each start or resume of the implementer in `work_and_rounds`, `checked`, `answer_comment_check`
  and `validate_fixes` is an `implementer_job`, followed by `apply_implementer_job`. Each check
  that the result changed no file reads `job.commit is None`.
- `checked` runs each `check_step` call through `jobs.run`. `answer_comment_check` runs
  `check_comments` and `keep_flagged` as one `comment_check` job.
- `review_in_copy` runs each reviewer's review as a job of the reviewer's `kind`, through
  `review_context.jobs`, and gives the job's `JobId` to `ReviewerStart`. `check_facts` runs
  `run_fact_checker` and the `check_entry` it adds to the list of reviews as one `fact_checker`
  job. `fix_check` runs `run_fix_validator` and the `fix_check_entry` it adds as one
  `fix_validator` job. Each passes the function its job's `JobId`.
- `quality_review`, `doc_review`, `run_fact_checker` and `run_fix_validator` each call
  `Jobs.session` once the role's copy is made, when they have a job, and pass the ID to
  `RoleRunner.start`.
- Where the code reads the working copy's last commit, it reads `kept.head` in its place: the
  start of the work in `work_and_rounds`, the review diff's end, the end of the comment check's
  diff, and the answer's start and end in `validate_fixes` and `fix_check`. `fix_check` gets the
  answer's end in `FixCheck`, as a new `end: CommitId`.
- **`README.md`.** The run folder's list gets `jobs.jsonl`, with what "The job list" says its lines
  hold.

The decisions reading the code settles:

- The job is a function that `Jobs.run` calls, so each job's finish is written in one place, and
  phase 8 adds its replay there.
- The admission phase's finish needs the clone's path and its start commit, which only exist once
  the clone is made, so the clone is part of the `admission` job, and the job list's first line
  comes before it.
- The admission phase's finish holds the working copy's path and its start, not the `WorkingCopy`.
  Its `Remote` holds the GitHub token, which `Remote` keeps out of its repr, and a resumed run gets
  its remote, with its own token, from `services.remote`.
- An implementer job takes the commit it starts from from the records, not from the working copy,
  since a run that stopped in the job before can have committed changes no result holds (TD-9).
  Phase 8 counts the job's changes from that commit.
- `keep_result` both commits and changes `Kept` and `TakenTests`. The commit is part of the job,
  and the changes to the run's state are applied after it, from what the job handed back, so a job
  that phase 8 replays changes the state as a run does.
- `TakenTests.changed` is a set the run adds to as it goes, so the `acceptance_commit` finish holds
  it empty, and each `implementer` finish holds the files that job put back.
- `run_reviewers` hands the round's reviews to `keep_reviews` once every reviewer has ended, or
  once one reviewer's job aborts, since a finding's ID depends on every reviewer's findings
  (TD-12). So `keep_reviews` stays outside the reviewers' jobs. The fact checker's and the fix validator's entries go inside their jobs, since each one is
  written by the job it's about.
- The start line is written once the copy is made, so a start always names a copy that was there,
  and `--resume` can refuse when it's gone (TR-381-5).

### Phase 6. `--resume` in `tools/run-sfe.sh`

- Add `--resume`, as "`--resume` in `tools/run-sfe.sh`" says, with its refusals, its record of the
  resume, the copies folder it makes again when it's gone, and the SFE it starts.
- Give each SFE's container the label that names its run folder.
- Add `--wait-for-reset`.
- Add the refusal of a run with no job list to F-SEC-11, as "Spec changes the build makes" says.
- Say in the script's top comment and in the README how to resume a run, and add the list of
  resumes to the README's list of what the run folder holds.

Done when `--resume` refuses in each case F-SEC-11, TR-381-5 and the job list give, with every
reason that holds. Otherwise it starts the run's image with the run's folders, made again with
their modes when they're gone, and the `--resume` option. `--wait-for-reset` waits after a run that
ended on the 5-hour limit.

#### Code design

The code it builds on:

- `tools/run-sfe.sh` as phases 1 and 3 leave it: its option loop, the build from `origin/main`, the
  image's ID and labels, the run folder and the holder, `docker_args`, and Docker run as a child.
- The run folder's `run.json` (phase 1), `run-end.json` (phase 2) and `jobs.jsonl` (phase 5).

The new code:

- **`tools/find-run-to-resume.py`**, a new script, in Python with only the standard library, as
  the script's inline Python is, since it runs on the host. It takes the folder of run folders, the
  repo and the issue number. It finds the issue's newest run, and makes every check "Refusing"
  lists, with `docker` and `gh` as programs it runs. When the run can be resumed, it prints the run
  folder's path and exits with 0. Otherwise it prints each reason to stderr and exits with 1. It
  changes nothing.
- In `tools/run-sfe.sh`:
  - `--resume`, which takes the repo and the issue number. It refuses, with a message, to be given
    with `--factory`, `--image`, `--review`, `--plan` or `--entrypoint`.
  - `--wait-for-reset`, which it refuses with `--review`, `--plan` or `--entrypoint`.
  - With `--resume`, in place of the build and of making a run folder: it runs
    `find-run-to-resume.py`, and exits with its reasons when it refuses. It reads `image_id` from
    `run.json`, records the resume in `resumes.jsonl` and removes `run-end.json`, makes the holder
    and the copies folder when they're gone, and runs the image's ID with `"$@" --resume`. The
    checks of the image's user ID and the reads of its labels stay as they are.
  - `--label "software-factory.run-folder=$run_name"` in `docker_args`, for every SFE.
  - With `--wait-for-reset`, once Docker has ended and the holder is handled: when `run-end.json`
    holds `usage_limit` `five_hour` and a reset time, it sleeps until a minute after that time,
    then exits with Docker's exit code.
- The script's top comment gains the `--resume` and `--wait-for-reset` usage lines. The README's
  "Running the factory" gains how to resume a run, and the run folder's list gains `resumes.jsonl`.
- The check in `find-run-to-resume.py` that refuses a run folder with no job list cites the new
  requirement in F-SEC-11.

The decisions reading the code settles:

- The checks run in a Python script of their own, since they read JSON lines and three kinds of
  file, and call Docker and GitHub. It keeps `run-sfe.sh` to the steps that start the SFE, and can
  be tested with stand-ins for `docker` and `gh` on the PATH, as `test_run_sfe.py` tests
  `run-sfe.sh`.
- The record of the resume is written only once the checks pass, so a refused resume changes
  nothing.
- The job list's paths are paths in the SFE. The script maps a path under `/home/sfe/copies` to the
  same path under the holder's copies folder.
- `software-factory.run-folder` is one more label next to `software-factory.version`, which the
  container gets from the image, and which the run supervisor counts SFEs by.

### Phase 7. Resume an agent from its transcript in a new SFE

- Put a session's files back from the run folder, and resume the session, as "Resuming an agent
  from its transcript" says.
- Give the resumed agent the message TR-381-4 gives.

Done when an agent whose SFE was thrown away resumes its session in a new SFE, from its transcript
in the run folder and its copy at the same path.

#### Code design

The code it builds on:

- `roles/run.py`: `RoleRunner.start`, `RoleRunner.resume`, which resumes a `RoleOutcome`'s session
  as its user, and `RoleRunner._run`.
- `roles/transcripts.py`: `TranscriptStore`, whose `path_of` lays each session's files out under
  `transcripts/<project key>/`, and `claude_config_folder`, the role user's Claude Code config
  folder, with `PROJECTS`. `copy_tool_results` reads a role user's files with `run_as` and `tar`.
- `git/working_copy.py`: `bundle_from`, which shares a file with a role's user through a temporary
  folder given the role's group.

The new code:

- In `roles/transcripts.py`:
  - `session_transcript(folder: Path, session_id: str) -> Path | None`: the session's transcript
    in the run folder's `transcripts`, found by its file name under any project key, or None when
    it has none, or one with no whole line.
  - `put_back_session(folder: Path, session_id: str, user: RoleUser) -> None`: puts the session's
    transcript and its folder of subagents' transcripts and tool results back under the role user's
    `projects/<project key>`. It writes an archive of
    them in a temporary folder given the role's group, and the role's user extracts it with `tar`.
    It raises `TranscriptError` when it fails.
- In `roles/run.py`:
  - `RoleRunner` keeps the IDs of the sessions it started or put back, as the sessions whose files
    are in this SFE.
  - `has_transcript(session_id: str) -> bool`: whether the run folder holds a line of the session's
    transcript.
  - `carry_on(definition, prompt: str, cwd: Path, user: RoleUser, session_id: str) ->
    RoleOutcome`: resumes a session whose job didn't finish, with no `RoleOutcome` to resume from,
    as the role's user.
  - `RESUMED_RUN_NOTICE`, the notice TR-381-4 gives, and `CARRY_ON`, the ask to carry on the task
    and hand back the result.
- A resume of a session whose files aren't in this SFE, from `resume` or `carry_on`, puts them back
  first, and gives the message "Resuming an agent from its transcript" says. Its line in
  `agents.jsonl` is marked as resumed, as any resume's is.

The decisions reading the code settles:

- The project key comes from the run folder, not from the Agent SDK, since the transcript store
  filed the session under the key Claude Code gave it.
- The role's user writes the files, since only it can open its home. An archive in a folder shared
  through the role's group is how the workflow already gives a role's user a file, as
  `bundle_from` does for the clone, and `run_as` gives the command no input.
- The check that the transcript holds the job's message looks only after the session's last
  result, since two of a session's jobs can have the same message, such as two of the check step's
  tries with the same failures.
- `resume` puts the files back by itself, so the code that resumes the implementer for its next
  job doesn't change, and a run that's never resumed never puts anything back.

### Phase 8. Carry on a resumed run

- Take the `--resume` option in the implementation loop's command, and carry the run on from its job
  list, as "Carrying on from the job list" says (TD-381-6, FR-381-2, FR-381-3, FR-381-12).
- Move the issue to In development in the resume's steps (FR-381-9).
- Count a job of the implementer's changes from the commit it started from.
- Add the gap in the list of reviews to TD-12, as "Spec changes the build makes" says.

Done when a run that stopped at any job, on an error or with its machine, carries on from that job
when it's resumed, and a resumed run that stops again can be resumed again.

#### Code design

The code it builds on:

- `loop/command.py`: `parse_request` and `main`. `loop/run.py`: `RunRequest`, `run`,
  `run_from_start`, `run_in`, `refused` and `end_run`, as phases 4 and 5 leave them.
- `loop/job_list.py`, as phase 5 builds it. `roles/run.py`: `RoleRunner.start`, `carry_on` and
  `has_transcript`, as phases 5 and 7 build them.
- `loop/run_context.py`: `implementer_job`. `git/review_copy.py`: `review_copy`, with phase 4's
  `path`. `git/copies.py`: `remove_copies`.
- `roles/agent_list.py`: `AgentListEntry` and `add_entry`.
- `github/board.py`: `move_issue` and `Moment.RUN_STARTED`.

The new code:

- `parse_request` takes a `--resume` flag, and `RunRequest` gets `resume: bool`.
- `cut_partial_lines(run_folder: Path) -> None`, in a new module `loop/run_folder.py`: cuts each
  `.jsonl` file in the run folder, the transcripts' included, back to its last line end, as "The
  job list" says. The workflow's user owns each of them, since the workflow writes them all.
- `Jobs.read(path: Path) -> Jobs`: the job list with the lines it holds, checked against
  `JobListLine` (TR-14). It reads the lines up to the first one that doesn't fit, and keeps why
  that line doesn't fit as `Jobs.unread: str | None`, the reason that names the line.
- `Jobs` takes `before_carry_on: Callable[[], Awaitable[None]] | None`, the resume's steps, which
  it awaits once, before the first job it runs rather than replays. `Jobs.carry_on_begins() ->
  None` starts the steps once, as an `asyncio.Task` it keeps, and awaits that task. `run` calls it
  before it runs a job. Each later caller awaits the same task, so two jobs that reach it together,
  such as the round's reviewers (TD-22), share one run of the steps, and each gets its error when
  it fails. When `unread` is set, the steps raise `JobListError` with that reason.
- `Jobs.run` hands back what the job's finish holds, loaded with `record`, and doesn't call the job,
  when the list holds a finish for its kind and count.
- `Jobs.recorded_session(job: JobId) -> str | None`: the session ID of the job's start, when the
  list holds one. `Jobs.session` hands back that ID and writes no line, when there is one.
- `Jobs.run_branch -> str | None`: the name the first line gives. `Jobs.has_finish(job: JobId) ->
  bool`, and `Jobs.next_job(kind: JobKind) -> JobId`, the job the next call of `run` with that kind
  gets, so the code can look ahead at what it will replay.
- `RoleRunner.start`: when `session_id` has a transcript in the run folder, it calls `carry_on` in
  place of starting the role.
- `review_copy` takes `keep: bool`: when it's true and the copy is at `path`, it keeps the copy as
  it is. Otherwise it removes whatever is at `path` before it makes the copy.
- `read_entries(path: Path) -> list[AgentListEntry]`, in `roles/agent_list.py`, the list's lines,
  each that fits `AgentListEntry`. `RoleRunner` takes `starts: list[AgentListEntry]`, the starts it
  begins with.
- `reviewed_in_list(review_list: Path | None, round_number: int) -> set[str]`, in
  `loop/review_list.py`: the reviewers whose review of the round the list already holds, from its
  review entries. `keep_reviews` takes that set, numbers the findings over every review as today,
  and adds an entry only for each review not in the set.
- `JobListError`, in `loop/job_list.py`, added to `RUN_ENDING_ERRORS`.

Where it joins the existing code:

- `command.main`, for a resumed run, calls `cut_partial_lines(RUN_FOLDER)` before anything writes
  to the run folder, then gives the `RoleRunner` the agent list's lines with `read_entries`. It
  passes `request.resume`. `run` makes the `Jobs` with `Jobs.read(services.job_list)` for a resumed
  run.
- `run_from_start`, for a resumed run: it takes the run branch's name from `jobs.run_branch`, else
  names it as a new run does and writes the line. When the `admission` job has no finish, it calls
  `remove_copies` before the admission phase runs. When it has one, it builds the `WorkingCopy` from
  the `AdmittedRun` the job hands back, sets `progress.admitted`, and gives `Jobs` the resume's
  steps: `move_issue` with `Moment.RUN_STARTED` (FR-381-9).
- `run_from_start`, when `jobs.unread` is set and the line it names is the run branch's line or the
  admission phase's finish: it sets `progress.admitted`, and takes what the line would have given
  as "A job list the workflow can't read" says. It reads the issue with `check_issue`, and the run
  branch's name with `git branch --show-current` in the working copy, as the implementer's user
  (TD-33). When the admission phase's finish is the bad line, it ends the run at once, through
  `with_work_on_github` with no `taken`, and `end_run`.
- `run_in` calls `jobs.carry_on_begins()` before it pushes the run branch, so a run whose every job
  has a finish takes the resume's steps too. An error in the steps, or a `JobListError`, raises
  where the job it comes before would, so `run_in`'s handling of that job's errors ends the run.
  That's through `with_work_on_github`, with the `taken` the replayed jobs built, and `end_run`,
  once the job is in the implementation phase.
- `implementer_job` sets `commit` to the working copy's last commit after its own commit, when that
  commit's files differ from `started_from`'s, and None when they're the same.
- `review_in_copy`, `run_fact_checker` and `run_fix_validator` each ask `Jobs.recorded_session`
  before they make the copy, and pass `review_copy` `keep=True` when the recorded session has a
  transcript.
- `review` passes `keep_reviews` what `reviewed_in_list` gives for the round, read before the
  reviewers run.

The decisions reading the code settles:

- The choice between starting a role and carrying its session on is made in `RoleRunner.start`,
  from the session ID the job list gives, so the code that starts each role stays as it is. A new
  run's session ID never has a transcript, so a new run always starts its roles.
- A job's count comes from the order the code calls `Jobs.run`, so a resumed run, which calls the
  code again from its start, gives each job the count it had.
- The run's PR comment reads the runner's starts, which hold only the starts it made, so a resumed
  run gives the runner the earlier starts from `agents.jsonl`. A line that doesn't fit is left out,
  since a start's turns only feed that comment, and don't change the run's work, as `model_uses`
  leaves out a model use that doesn't fit.
- The resume's steps wait for the first job that runs, not the resume's start, since `taken` and
  the run's other state are only rebuilt as the finished jobs are read back. `with_work_on_github`
  needs `taken` to put back the acceptance test files (FR-68) and to name the ones the run put back
  (FR-103).
- A job list with a line that doesn't fit always ends an admitted run without a PR, keeping its
  copies, and never refuses it. A line that isn't the last has one after it, so the list holds at
  least two lines. The second is always the admission phase's finish, since the admission phase is
  the first job, has no start, and writes no finish when it refuses the run. The run branch's line
  and the admission phase's finish are the only lines the workflow needs to end a run, so only for
  those two does it take what they hold from elsewhere.
- Each file in the run folder is cut back once, as the resumed run starts, so each place that reads
  or appends to one needs no check of its own for a cut-off line.

### Phase 9. The project setup in a resumed run

- Run the project setup in the working copy in the resume's steps, and in each copy a resumed role
  works in, as "Carrying on from the job list" says.
- Replace TR-23, TR-51, TR-439-2 and TR-381-8 with the requirement on the environment in a role's
  copy, under "Spec changes the build makes", and move each of their citations.

Done when each resumed role whose shell isn't limited to set commands works in a copy that holds
the project's environment, and a setup that fails in the working copy ends the resumed run
(TR-381-7).

#### Code design

The code it builds on:

- `loop/contract.py`: `make`, which raises `ContractError` when a target fails, and
  `working_copy_folder`. `ContractError` is in `RUN_ENDING_ERRORS`.
- `run_from_start`'s resume steps, as phase 8 builds them.
- `quality_review` in `loop/reviewers.py`, `run_fact_checker` in `loop/fact_check.py` and
  `run_fix_validator` in `loop/fix_validation.py`, which each run `make setup` in the role's copy
  before the role starts.

Where it joins the existing code:

- The resume steps run `make("setup", working_copy_folder(copy))` after the board move, so a
  failure ends the run as an error in them does (TR-381-7).
- The three roles' setup needs no change. Each runs before `RoleRunner.start`, which carries the
  session on in a resumed run, so a resumed role's copy gets the setup too. The doc reviewer, whose
  shell is limited to set commands, gets none, as today.
- The comments that cite TR-23, TR-51 and TR-439-2 in those three functions cite the new
  requirement in their place, and so do the tests, the prompts and the docs "Spec changes the build
  makes" lists. `review/test_review.py` is one of the tests. The resume steps' setup cites the new
  requirement and TR-381-7.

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

The instructions it changes, in `plugins/operations/agents/run-supervisor.md`:

- **"The run has started, with fewer than 4 SFEs running".** The command gains `--wait-for-reset`,
  and a second form, `bash tools/run-sfe.sh --wait-for-reset --resume <owner/name> <issue number>`.
  "Wait for it to end" becomes the background start and the wait for Claude Code's notice. The
  count of SFEs comes before either form.
- **"You know how your issue fits the rest",** or a section after it and before the acceptance
  tests: the check for a machine stop, which reads the issue's status on the board, and the newest
  run folder's `run-end.json` and `run.json`. A running SFE shows with `docker ps --quiet --filter
  label=software-factory.run-folder=<run folder's name>`.
- **"The run's outcome is handled".** It gains a kind for the usage limit, which reads `usage_limit`
  in the run folder's `run-end.json`, and one for a refused resume. "A fluke" resumes in place of a
  rerun. The rule on reruns says which resumes count as the one rerun. The turn cap's kind says not
  to resume.

The decisions reading the code settles:

- The machine-stop check comes before the acceptance tests, since a resume needs no new ones: the
  run took its acceptance tests when it started.

## Retiring

Phase 10's issue retires the blueprint. Each fact under "How a resumed run carries on" that no spec
item holds moves to a comment on the code that carries it out, such as the copies folder's name in
`tools/run-sfe.sh`, and the job list's lines where the workflow writes them.
