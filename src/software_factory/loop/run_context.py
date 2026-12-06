"""What a run's implementation phase works with, and how it keeps and checks each of
the implementer's results."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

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

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.command import CommitId
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.job_list import JobList
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.implementer import DeclinedFinding, ImplementerResult
    from software_factory.roles.run import Query, RoleOutcome, RoleRunner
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
    job_list: JobList


def task_issue(context: RunContext) -> TaskIssue:
    """The number and body of the run's issue, which TR-21, TR-22, TR-50 and
    TR-439-1 give the roles."""
    return TaskIssue(context.issue.body, context.issue.number)


@dataclass
class Kept:
    """What a run keeps from its round and the implementer's answers to it."""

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
    copy = context.working_copy

    async def check() -> list[CheckFailure]:
        failures = await check_step(
            copy, context.taken, context.factory_plugin, context.issue.number
        )
        context.job_list.finish("check_step", {"failures": failures})
        return failures

    failures = await check()
    for _ in range(CHECK_STEP_TRIES):
        if not failures:
            return outcome
        session = ImplementerSession(implementer_role, outcome)
        outcome, changed = await resume_implementer(
            context, session, retry_message(failures), kept
        )
        # A try that changes no file leaves the work the check step failed on.
        if changed is not None:
            failures = await check()
    if failures:
        raise CheckStepError(ending_reason(failures, CHECK_STEP_TRIES))
    return outcome


async def resume_implementer(
    context: RunContext, session: ImplementerSession, message: str, kept: Kept
) -> tuple[RoleOutcome[ImplementerResult], CommitId | None]:
    """Resumes the implementer's session with `message` (TD-3), and keeps its result.

    Hands back its outcome, and the commit of its changes, or None when it changed no
    file.
    """
    copy = context.working_copy
    start = await head(copy)
    outcome = await context.runner.resume(
        session.outcome, session.role, message, copy.path
    )
    return outcome, await keep_implementer_job(context, outcome, kept, start)


async def keep_implementer_job(
    context: RunContext,
    outcome: RoleOutcome[ImplementerResult],
    kept: Kept,
    start: CommitId,
) -> CommitId | None:
    """Keeps the result of one of the implementer's jobs, which started from the commit
    `start`, and records the job's finish in the job list (TD-381-4).

    Hands back the commit of its changes, or None when it changed no file.
    """
    changed = await keep_result(
        context.working_copy, context.taken, outcome.result, kept
    )
    context.job_list.finish(
        "implementer",
        {
            "result": outcome.result,
            "session_id": outcome.session_id,
            "start": start,
            "commit": changed,
        },
    )
    return changed


async def keep_result(
    copy: WorkingCopy,
    taken: TakenTests | None,
    result: ImplementerResult,
    kept: Kept,
) -> CommitId | None:
    """Keeps what the run needs from one of the implementer's results, and commits
    its changes. Hands back the commit, or None when it changed no file.

    Puts back any change to the acceptance test files first, so the commit leaves
    them as the run's first commit has them.
    """
    for declined in result.declined:
        kept.declined[declined.finding_id] = declined
    if taken is not None:
        await put_back(copy, taken)
    return await commit(copy, result.commit_message)
