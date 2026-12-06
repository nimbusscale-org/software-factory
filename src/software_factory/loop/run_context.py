"""What a run's implementation phase works with, and how it keeps and checks each of
the implementer's results."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, GitError
from software_factory.git.working_copy import commit
from software_factory.loop.acceptance import put_back
from software_factory.loop.check_step import (
    CHECK_STEP_JOB,
    CheckStepError,
    CheckStepJob,
    check_step,
    ending_reason,
    retry_message,
)
from software_factory.loop.job_list import job_record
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
    from software_factory.loop.check_step import CheckFailure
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
    """What a run keeps from its round and the implementer's answers to it."""

    # The working copy's last commit, as the implementer's jobs hand it back, not as
    # the working copy holds it.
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
class ImplementerAsk:
    """One time the workflow starts or resumes the implementer."""

    role: RoleDefinition[ImplementerResult]
    message: str
    # The outcome whose session it resumes, or None to start a new session.
    resumes: RoleOutcome[ImplementerResult] | None


@dataclass(frozen=True)
class ImplementerJob:
    """What one start or resume of the implementer hands back, as a job of the run."""

    result: ImplementerResult
    session_id: str
    # The working copy's last commit before the implementer ran.
    started_from: CommitId
    # The commit of its changes (TD-8), or None when it changed no file.
    commit: CommitId | None
    # The acceptance test files the job put back (FR-68).
    put_back: list[str]


IMPLEMENTER_JOB = job_record(ImplementerJob, ImplementerResult, CommitId)


async def implementer_job(
    context: RunContext, kept: Kept, ask: ImplementerAsk
) -> ImplementerJob:
    """Runs the implementer as a job of the run, then puts back the acceptance test
    files and commits its changes."""
    copy = context.working_copy

    async def job(job_id: JobId) -> ImplementerJob:
        if ask.resumes is None:
            session = NewSession(
                copy.path, copy.user, context.jobs.session(job_id, copy.path)
            )
            outcome = await context.runner.start_session(ask.role, ask.message, session)
        else:
            outcome = await context.runner.resume(
                ask.resumes, ask.role, ask.message, copy.path
            )
        # Put back first, so the commit leaves them as the run's first commit has them.
        put_back_files = (
            [] if context.taken is None else await put_back(copy, context.taken)
        )
        try:
            made = await commit(copy, outcome.result.commit_message)
        except GitError:
            # The job ends with no finish, so the run's ending reason names the files
            # only when they're kept here (FR-103).
            if context.taken is not None:
                context.taken.changed.update(put_back_files)
            raise
        return ImplementerJob(
            result=outcome.result,
            session_id=outcome.session_id,
            started_from=kept.head,
            commit=made,
            put_back=put_back_files,
        )

    return await context.jobs.run("implementer", job, IMPLEMENTER_JOB)


def apply_implementer_job(
    context: RunContext, kept: Kept, job: ImplementerJob
) -> RoleOutcome[ImplementerResult]:
    """Keeps what the run needs from the job, and hands back the implementer's
    outcome."""
    for declined in job.result.declined:
        kept.declined[declined.finding_id] = declined
    if context.taken is not None:
        context.taken.changed.update(job.put_back)
    if job.commit is not None:
        kept.head = job.commit
    return RoleOutcome(
        result=job.result,
        session_id=job.session_id,
        user=context.working_copy.user,
    )


async def run_implementer(
    context: RunContext, kept: Kept, ask: ImplementerAsk
) -> tuple[RoleOutcome[ImplementerResult], bool]:
    """Runs the implementer's job and keeps what it hands back. Hands back the
    implementer's outcome, and whether its result changed any file."""
    job = await implementer_job(context, kept, ask)
    return apply_implementer_job(context, kept, job), job.commit is not None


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

    async def check(_: JobId) -> CheckStepJob:
        failures = await check_step(
            context.working_copy,
            context.taken,
            context.factory_plugin,
            context.issue.number,
        )
        return CheckStepJob(failures)

    async def check_job() -> list[CheckFailure]:
        return (await context.jobs.run("check_step", check, CHECK_STEP_JOB)).failures

    failures = await check_job()
    for _ in range(CHECK_STEP_TRIES):
        if not failures:
            return outcome
        ask = ImplementerAsk(implementer_role, retry_message(failures), outcome)
        outcome, changed = await run_implementer(context, kept, ask)
        # A try that changes no file leaves the work the check step failed on.
        if changed:
            failures = await check_job()
    if failures:
        raise CheckStepError(ending_reason(failures, CHECK_STEP_TRIES))
    return outcome
