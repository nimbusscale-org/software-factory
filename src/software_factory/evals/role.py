"""Running the role on an eval case once, as a run runs it (TR-38)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.loop.contract import ContractError
from software_factory.loop.fact_check import run_fact_checker
from software_factory.loop.messages import (
    EarlierOutcomes,
    ReviewedWork,
    reviewer_message,
)
from software_factory.loop.reviewers import review_in_copy
from software_factory.role_users import RoleCommandError
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.run import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import RoleRuns
    from software_factory.loop.reviewers import Review, ReviewContext
    from software_factory.roles.definition import ResultModel

# The errors that abort the role's job. The eval records each one and goes on to the
# next time the role runs.
ROLE_JOB_ERRORS = (
    RoleFailedError,
    ContractError,
    RoleCommandError,
    TranscriptError,
    GitError,
)


@dataclass(frozen=True)
class RoleRun:
    """One time the role ran on an eval case."""

    # The role's result, or None when it handed back none.
    result: JsonValue
    # Why the role's job aborted, or None when it didn't.
    error: str | None
    # Each of these three is None when the role's session sent no result message.
    cost_usd: float | None
    turns: int | None
    duration_ms: int | None


async def run_role(
    role: RoleRuns, review_context: ReviewContext, agent_list: Path
) -> RoleRun:
    """Runs the eval case's role, a reviewer or the fact checker, on the review diff,
    in a copy of its own, as a run runs it.

    `agent_list` is the list of roles the review context's runner keeps.
    """
    # The eval case's prompt.md isn't part of a role run's input (TR-38).
    work = ReviewedWork(role.issue_body, role.acceptance_test_files)
    ended: dict[str, Review] = {}
    handed_back: ResultModel | None = None
    error = None
    try:
        if role.reviewer is None:
            handed_back = await run_fact_checker(
                review_context,
                work,
                role.findings_to_check,
                # Meets TD-61.
                fake_issue_tool(role.issues),
            )
        else:
            message = reviewer_message_for(role, work)
            await review_in_copy(
                review_context, role.reviewer, lambda _: message, ended
            )
    except ROLE_JOB_ERRORS as role_error:
        error = str(role_error)
    if role.reviewer is not None and (review := ended.get(role.reviewer.name)):
        handed_back = review.result
    result = None if handed_back is None else handed_back.model_dump(mode="json")
    return ended_run(result, error, agent_list)


def ended_run(result: JsonValue, error: str | None, agent_list: Path) -> RoleRun:
    """The role run, from the result the workflow got from the role, or None when it
    got none, and why the role's job aborted, or None when it didn't."""
    entry = last_entry(agent_list)
    if result is None and entry is not None:
        # The result of a role whose result aborts its job, such as one that stopped.
        result = entry.result
    return RoleRun(
        result=result,
        error=error,
        cost_usd=None if entry is None else entry.cost_usd,
        turns=None if entry is None else entry.turns,
        duration_ms=None if entry is None else entry.duration_ms,
    )


def reviewer_message_for(role: RoleRuns, work: ReviewedWork) -> str:
    earlier = role.earlier_findings
    outcomes = EarlierOutcomes(
        given_ids={e.numbered.finding_id for e in earlier if e.status == "given"},
        declined_ids={e.numbered.finding_id for e in earlier if e.status == "declined"},
        dropped_ids=(),
    )
    # An eval runs no check step on its case's repo.
    return reviewer_message(
        work, [e.numbered for e in earlier], outcomes, checks_passed=False
    )


def last_entry(agent_list: Path) -> AgentListEntry | None:
    """The list's last entry, or None when the role never started."""
    if not agent_list.is_file():
        return None
    lines = agent_list.read_text(encoding="utf-8").splitlines()
    if not lines:
        return None
    return AgentListEntry.model_validate_json(lines[-1])
