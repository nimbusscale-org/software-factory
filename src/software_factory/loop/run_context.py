"""What a run's implementation phase works with, and how it keeps and checks each of
the implementer's results."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from software_factory.git.command import CommitId
from software_factory.git.working_copy import commit, head
from software_factory.loop.acceptance import put_back
from software_factory.loop.check_step import (
    CheckFailure,
    CheckStepError,
    check_step,
    ending_reason,
    retry_message,
)
from software_factory.loop.messages import TaskIssue
from software_factory.roles.implementer import ImplementerResult
from software_factory.roles.run import NewSession, RoleOutcome

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.job_list import JobId, Jobs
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
    # The folder of the factory plugin, which holds the doc check script.
    factory_plugin: Path
    comment_check_query: Query
    # The run folder's list of the comments the comment check flagged (FR-444-7).
    flagged_comments: Path | None
    jobs: Jobs


def task_issue(context: RunContext) -> TaskIssue:
    """The number and body of the run's issue, which TR-21, TR-22, TR-50 and
    TR-439-1 give the roles."""
    return TaskIssue(context.issue.body, context.issue.number)


@dataclass
class Kept:
    """What a run keeps from its jobs, its round and the implementer's answers to it."""

    # The working copy's last commit, as the jobs' records give it. The run reads it
    # here, not from the working copy, since a resumed run runs its code again from the
    # records (TD-381-6), and by then the working copy can hold later commits.
    head: CommitId
    # As `FactChecked.findings` holds them, with the fix validator's last verdict on
    # each one it checked, and the mark FR-440-6 gives.
    findings: list[NumberedFinding] = field(default_factory=list)
    # Each finding whose last answer from the implementer is a decline, by its ID
    # (TD-5).
    declined: dict[str, DeclinedFinding] = field(default_factory=dict)
    # The IDs of the findings the workflow gave the implementer.
    given: set[str] = field(default_factory=set)
    # The IDs of the findings the fact checker made dropped candidates.
    dropped: set[str] = field(default_factory=set)

    def counted(self) -> list[NumberedFinding]:
        """The findings, with each dropped one left out (FR-113)."""
        return [n for n in self.findings if n.finding_id not in self.dropped]

    def give(self, findings: Sequence[NumberedFinding]) -> None:
        """Keeps that the implementer gets `findings`. Its answer to each one counts as
        a fix until one of its results declines it."""
        for numbered in findings:
            self.given.add(numbered.finding_id)
            self.declined.pop(numbered.finding_id, None)

    def decline_reasons(self, findings: Sequence[NumberedFinding]) -> dict[str, str]:
        """The reason for each of `findings` whose last answer is a decline."""
        return {
            n.finding_id: self.declined[n.finding_id].reason
            for n in findings
            if n.finding_id in self.declined
        }

    def update(self, findings: Sequence[NumberedFinding]) -> None:
        """Puts each of `findings` in place of the kept finding with its ID."""
        changed = {n.finding_id: n for n in findings}
        self.findings = [changed.get(n.finding_id, n) for n in self.findings]


@dataclass(frozen=True)
class ImplementerSession:
    role: RoleDefinition[ImplementerResult]
    # The outcome of its last result.
    outcome: RoleOutcome[ImplementerResult]


@dataclass(frozen=True)
class ImplementerCall:
    """One start or resume of the implementer."""

    role: RoleDefinition[ImplementerResult]
    message: str
    # The outcome whose session it resumes, or None to start a new session.
    resumes: RoleOutcome[ImplementerResult] | None


@dataclass(frozen=True)
class ImplementerJob:
    """What one start or resume of the implementer hands back (TD-381-4)."""

    result: ImplementerResult
    session_id: str
    # The working copy's last commit before the implementer ran.
    started_from: str
    # The working copy's last commit once the job committed its changes (TD-8), or None
    # when it's still `started_from`.
    commit: str | None
    # Each acceptance test file it changed, which the job put back (FR-68).
    put_back: list[str]


IMPLEMENTER_JOB = TypeAdapter(ImplementerJob)


async def implementer_job(
    context: RunContext, kept: Kept, call: ImplementerCall
) -> ImplementerJob:
    """Runs one `implementer` job: starts or resumes the implementer, puts back the
    acceptance test files it changed, and commits its changes."""

    async def job(job_id: JobId) -> ImplementerJob:
        copy = context.working_copy
        if call.resumes is None:
            session_id = context.jobs.session(job_id, copy.path)
            outcome = await context.runner.start_session(
                call.role, call.message, NewSession(copy.path, copy.user, session_id)
            )
        else:
            outcome = await context.runner.resume(
                call.resumes, call.role, call.message, copy.path
            )
        # First, so the commit leaves the acceptance test files as the run's first
        # commit has them.
        put = [] if context.taken is None else await put_back(copy, context.taken)
        await commit(copy, outcome.result.commit_message)
        # The working copy's last commit, not only the one made here, so a commit the
        # implementer made itself counts too.
        last = await head(copy)
        return ImplementerJob(
            result=outcome.result,
            session_id=outcome.session_id,
            started_from=kept.head,
            commit=None if last == kept.head else last,
            put_back=put,
        )

    return await context.jobs.run("implementer", job, IMPLEMENTER_JOB)


def apply_implementer_job(
    context: RunContext, kept: Kept, job: ImplementerJob
) -> RoleOutcome[ImplementerResult]:
    """Keeps what the run needs from the job, and hands back the outcome of the
    implementer's session."""
    for declined in job.result.declined:
        kept.declined[declined.finding_id] = declined
    if context.taken is not None:
        context.taken.changed.update(job.put_back)
    if job.commit is not None:
        kept.head = CommitId(job.commit)
    copy = context.working_copy
    return RoleOutcome[ImplementerResult](
        result=job.result, session_id=job.session_id, user=copy.user
    )


@dataclass(frozen=True)
class CheckStepJob:
    """What one run of the check step hands back (TD-381-4)."""

    # Empty when the check step passed.
    failures: list[CheckFailure]


CHECK_STEP_JOB = TypeAdapter(CheckStepJob)


async def checked(
    context: RunContext,
    implementer_role: RoleDefinition[ImplementerResult],
    outcome: RoleOutcome[ImplementerResult],
    kept: Kept,
) -> RoleOutcome[ImplementerResult]:
    """Runs the check step on the implementer's committed result, and hands back the
    outcome whose result passes it. Meets FR-163 and FR-164.

    Raises CheckStepError when the result still fails after the last try.
    """

    async def check_job(_: JobId) -> CheckStepJob:
        return CheckStepJob(
            await check_step(
                context.working_copy,
                context.taken,
                context.factory_plugin,
                context.issue.number,
            )
        )

    async def check() -> list[CheckFailure]:
        job = await context.jobs.run("check_step", check_job, CHECK_STEP_JOB)
        return job.failures

    failures = await check()
    for _ in range(CHECK_STEP_TRIES):
        if not failures:
            return outcome
        call = ImplementerCall(implementer_role, retry_message(failures), outcome)
        job = await implementer_job(context, kept, call)
        outcome = apply_implementer_job(context, kept, job)
        # A try that changes no file leaves the work the check step failed on.
        if job.commit is not None:
            failures = await check()
    if failures:
        raise CheckStepError(ending_reason(failures, CHECK_STEP_TRIES))
    return outcome
