"""What a run's implementation phase works with, and how it keeps and checks each of
the implementer's results."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from software_factory.git.command import CommitId
from software_factory.git.working_copy import commit, head, in_copy
from software_factory.github.review_findings import FixRequestFinding, NumberedFinding
from software_factory.loop.acceptance import put_back
from software_factory.loop.check_step import (
    CheckedResult,
    CheckFailure,
    CheckStepError,
    check_step,
    ending_reason,
    retry_message,
    with_protected_files_checked_again,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import TaskIssue
from software_factory.loop.progress import CHECK_STEP, counted
from software_factory.roles.implementer import ImplementerResult
from software_factory.roles.run import RoleOutcome

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.config import Settings
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.github.review_findings import AnsweredFinding
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.job_list import JobList, NextJob
    from software_factory.loop.progress import EndJob, Progress
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.implementer import DeclinedFinding
    from software_factory.roles.run import Query, RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool

# How many times a result that fails the check step goes back to the implementer
# (FR-163).
CHECK_STEP_TRIES = 2


@dataclass(frozen=True)
class RunContext:
    issue: Issue
    working_copy: WorkingCopy
    settings: Settings
    runner: RoleRunner
    role_users: RoleUsers
    run_folder_name: str
    # The run folder's list of reviews (FR-63).
    review_list: Path | None
    # The acceptance test files, once the run has committed them, or None when the
    # issue has none.
    taken: TakenTests | None
    # Given to the fact checker.
    issue_tool: WorkflowTool
    # The folder of the standards plugin, which holds the doc check script.
    standards_plugin: Path
    comment_check_query: Query
    # The run folder's list of the comments the comment check flagged (FR-444-7).
    flagged_comments: Path | None
    # The run folder's list of what the model calls of each job done by code used and
    # cost (FR-591-1).
    model_call_list: Path | None
    jobs: JobList
    # The run's copies folder (TD-381-1).
    copies: Path
    progress: Progress


def implementer_work_start(context: RunContext) -> CommitId:
    """The commit the implementer's work starts from. It comes after the acceptance
    test files, since they aren't the implementer's work."""
    taken = context.taken
    return context.working_copy.start if taken is None else taken.first_commit


def task_issue(context: RunContext) -> TaskIssue:
    """The number and body of the run's issue, which TR-21, TR-22, TR-601-1 and
    TR-439-1 give the roles."""
    return TaskIssue(context.issue.body, context.issue.number)


@dataclass
class Kept:
    """What a run keeps from the implementer's results, its round and the
    implementer's answers to it."""

    # The commit the implementer's next job starts from: the one its last job's changes
    # end at, the one its first job starts from, or the one that a working copy made
    # again starts from (TD-744-2), which can be a commit the run didn't make.
    work_end: CommitId
    # As `FactChecked.findings` holds them, with the fix validator's last verdict on
    # each one it checked, and the mark FR-440-6 or FR-590-12 gives.
    findings: list[NumberedFinding] = field(default_factory=list)
    # Each fix request whose answer the fix validator checked, with its last verdict, by
    # ID.
    fix_requests: dict[str, FixRequestFinding] = field(default_factory=dict)
    # Each finding whose last answer from the implementer is a decline, by its ID
    # (TD-5), and each fix request it declined a problem of, by the fix request's ID.
    declined: dict[str, DeclinedFinding] = field(default_factory=dict)
    # The IDs of the findings and the fix requests the workflow gave the implementer.
    given: set[str] = field(default_factory=set)
    # The IDs of the findings the fact checker made dropped candidates.
    dropped: set[str] = field(default_factory=set)

    def counted(self) -> list[NumberedFinding]:
        """The findings, with each dropped one left out (FR-113)."""
        return [n for n in self.findings if n.finding_id not in self.dropped]

    def give(self, findings: Sequence[AnsweredFinding]) -> None:
        """Keeps that the implementer gets `findings`. Its answer to each one counts as
        a fix until one of its results declines it."""
        for answered in findings:
            self.given.add(answered.finding_id)
            self.declined.pop(answered.finding_id, None)

    def decline_reasons(self, findings: Sequence[AnsweredFinding]) -> dict[str, str]:
        """The reason for each of `findings` whose last answer is a decline."""
        return {
            n.finding_id: self.declined[n.finding_id].reason
            for n in findings
            if n.finding_id in self.declined
        }

    def update(self, findings: Sequence[AnsweredFinding]) -> None:
        """Puts each of `findings` in place of the kept finding with its ID, and keeps
        each fix request among them."""
        changed: dict[str, NumberedFinding] = {}
        for answered in findings:
            if isinstance(answered, FixRequestFinding):
                self.fix_requests[answered.finding_id] = answered
            else:
                changed[answered.finding_id] = answered
        self.findings = [changed.get(n.finding_id, n) for n in self.findings]


@dataclass(frozen=True)
class ImplementerSession:
    role: RoleDefinition[ImplementerResult]
    # The outcome of its last result.
    outcome: RoleOutcome[ImplementerResult]


# What a job of the implementer answers, as the progress comment names it (FR-745-9).
type JobAnswers = Literal[
    "the issue's work",
    "a failed check step",
    "the comment check",
    "the round's findings",
    "the fix validator's and decision reviewer's findings",
    "a fix request",
]


@dataclass(frozen=True)
class ImplementerPrompt:
    text: str
    answers: JobAnswers
    # Whether the check step runs in full on the answer even when it changed no file.
    check_in_full: bool = False


def session_to_carry_on(runner: RoleRunner, job: NextJob) -> str | None:
    """The session that a role's job of a resumed run carries on (TD-381-3): the one
    its start names, when the run folder holds a transcript of it. None when the job
    starts a new session."""
    if job.start is None or job.start.session_id is None:
        return None
    session_id = job.start.session_id
    return session_id if runner.has_transcript(session_id) else None


async def implementer_job(
    context: RunContext,
    kept: Kept,
    session: ImplementerSession | RoleDefinition[ImplementerResult],
    prompt: ImplementerPrompt,
) -> tuple[RoleOutcome[ImplementerResult], CommitId | None]:
    """One job of the implementer, with `prompt`: it resumes the session, or starts the
    role in a new one. Keeps the job's result (`keep_result`), and hands back its
    outcome and the commit its changes end at, or None when it changed no file.

    A job whose finish a resumed run's job list holds hands back its record in place
    of running (TD-381-6).
    """
    job = context.jobs.next_job("implementer")
    if job.handed_back is not None:
        return replayed_implementer_job(context, kept, job.handed_back)
    with context.progress.job(f"Implementer, {prompt.answers}") as end:
        outcome = await run_implementer(context, session, prompt.text, job)
        return outcome, await keep_result(context, outcome, kept, end)


async def run_implementer(
    context: RunContext,
    session: ImplementerSession | RoleDefinition[ImplementerResult],
    prompt: str,
    job: NextJob,
) -> RoleOutcome[ImplementerResult]:
    copy = context.working_copy
    runner = context.runner
    if isinstance(session, ImplementerSession):
        role, last = session.role, session.outcome
        if session_to_carry_on(runner, job) is not None:
            context.jobs.carried_on("implementer")
            return await runner.carry_on(
                role, prompt, copy.path, last.user, last.session_id
            )
        # Meets TD-3.
        return await runner.resume(last, role, prompt, copy.path)
    if (carried := session_to_carry_on(runner, job)) is not None:
        context.jobs.carried_on("implementer")
        return await runner.carry_on(session, prompt, copy.path, copy.user, carried)
    return await runner.start(session, prompt, copy.path, copy.user)


def replayed_implementer_job(
    context: RunContext, kept: Kept, handed_back: dict[str, JsonValue]
) -> tuple[RoleOutcome[ImplementerResult], CommitId | None]:
    """What a job of the implementer whose finish the job list holds hands back, kept
    as `keep_result` keeps it."""
    result = from_json(ImplementerResult, handed_back.get("result"))
    for declined in result.declined:
        kept.declined[declined.finding_id] = declined
    if context.taken is not None:
        context.taken.changed.update(from_json(list[str], handed_back.get("put_back")))
    commit_value = handed_back.get("commit")
    made = None if commit_value is None else from_json(CommitId, commit_value)
    kept.work_end = made or from_json(CommitId, handed_back.get("started_from"))
    outcome = RoleOutcome(
        result=result,
        session_id=from_json(str, handed_back.get("session_id")),
        user=context.working_copy.user,
    )
    return outcome, made


async def checked(
    context: RunContext,
    session: ImplementerSession,
    kept: Kept,
    *,
    in_full: bool = True,
) -> RoleOutcome[ImplementerResult]:
    """Runs the check step on the implementer's committed result, the last one of
    `session`, and hands back the outcome whose result passes it. Meets FR-163 and
    FR-164.

    `in_full` is False for a result whose work already passed the check step, since its
    job changed no file. Only the parts that read the result then run on it.

    Raises CheckStepError when the result still fails after the last try.
    """
    copy = context.working_copy
    implementer_role, outcome = session.role, session.outcome

    def checked_result(
        outcome: RoleOutcome[ImplementerResult],
    ) -> CheckedResult:
        return CheckedResult(
            outcome.result,
            context.issue.number,
            implementer_work_start(context),
            context.settings.protected_files.paths,
        )

    async def check(*, in_full: bool) -> list[CheckFailure]:
        job = context.jobs.next_job("check_step")
        if job.handed_back is not None:
            return from_json(list[CheckFailure], job.handed_back.get("failures"))
        with context.progress.job(CHECK_STEP) as end:
            result = checked_result(outcome)
            failures = (
                await check_step(copy, context.taken, context.standards_plugin, result)
                if in_full
                else await with_protected_files_checked_again(copy, [], result)
            )
            end(check_step_end(failures))
        context.jobs.finished(
            "check_step", {"failures": [as_json(failure) for failure in failures]}
        )
        return failures

    failures = await check(in_full=in_full)
    for _ in range(CHECK_STEP_TRIES):
        if not failures:
            return outcome
        outcome, _ = await implementer_job(
            context,
            kept,
            ImplementerSession(implementer_role, outcome),
            ImplementerPrompt(retry_message(failures), "a failed check step"),
        )
        # A try that changes no file is checked again too (FR-162), since a check can
        # fail by chance, such as a flaky test.
        failures = await check(in_full=True)
    if failures:
        raise CheckStepError(ending_reason(failures, CHECK_STEP_TRIES))
    return outcome


async def checked_answer(
    context: RunContext,
    session: ImplementerSession,
    kept: Kept,
    prompt: ImplementerPrompt,
) -> RoleOutcome[ImplementerResult]:
    """Resumes the implementer with `prompt`, which gives it something to answer, and
    hands back its outcome once the answer passes the check step."""
    outcome, made = await implementer_job(context, kept, session, prompt)
    return await checked(
        context,
        ImplementerSession(session.role, outcome),
        kept,
        in_full=made is not None or prompt.check_in_full,
    )


def check_step_end(failures: Sequence[CheckFailure]) -> str:
    """How a check step with `failures` ended, for the progress comment (FR-745-2)."""
    return f"{counted(len(failures), 'check')} failed." if failures else "Passed."


async def keep_result(
    context: RunContext,
    outcome: RoleOutcome[ImplementerResult],
    kept: Kept,
    end_job: EndJob,
) -> CommitId | None:
    """Keeps what the run needs from one of the implementer's results, commits its
    changes, ends the implementer's job with `end_job`, and adds the job's finish to the
    job list. Hands back the commit the job's changes end at, or None when it changed no
    file.

    Puts back the acceptance test files that FR-597-1 puts back first, so the commit
    leaves them as the run's first commit has them.
    """
    copy, taken, result = context.working_copy, context.taken, outcome.result
    for declined in result.declined:
        kept.declined[declined.finding_id] = declined
    # Not the working copy's last commit, which can be the commit of this job's changes
    # that TD-9 gives a run that stopped during the job.
    started_from = kept.work_end
    put_back_files = [] if taken is None else await put_back(copy, taken)
    await commit(copy, result.commit_message)
    end = await head(copy)
    made = None if await same_files(copy, started_from, end) else end
    kept.work_end = made or started_from
    end_job("Done.")
    context.jobs.finished(
        "implementer",
        {
            "result": as_json(result),
            "session_id": outcome.session_id,
            "started_from": started_from,
            # None when the job changed no file.
            "commit": made,
            # Each acceptance test file the run put back after the job (FR-597-1).
            "put_back": list(put_back_files),
        },
    )
    return made


async def same_files(copy: WorkingCopy, first: CommitId, second: CommitId) -> bool:
    """Whether the two commits in the working copy hold the same files."""
    if first == second:
        return True
    trees = await in_copy(copy, "rev-parse", f"{first}^{{tree}}", f"{second}^{{tree}}")
    first_tree, second_tree = trees.split()
    return first_tree == second_tree
