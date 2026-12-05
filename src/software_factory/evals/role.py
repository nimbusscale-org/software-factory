"""Running the role on an eval case once, as a run runs it (TR-38)."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.evals.case import FIX_VALIDATOR_NAME
from software_factory.git.command import GitError
from software_factory.git.working_copy import changed_files, in_copy
from software_factory.loop.contract import (
    ContractError,
    listed,
    make,
    working_copy_folder,
)
from software_factory.loop.fact_check import run_fact_checker
from software_factory.loop.fix_validation import run_fix_validator
from software_factory.loop.messages import (
    EarlierOutcomes,
    ReviewedWork,
    reviewer_message,
)
from software_factory.loop.reviewers import review_in_copy
from software_factory.role_users import RoleCommandError
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.implementer import implementer
from software_factory.roles.run import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.case import RoleRuns
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.reviewers import Review, ReviewContext
    from software_factory.roles.definition import ResultModel
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleRunner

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
    # The implementer's diff that its judges see (TD-42). None for another role, when
    # the implementer never started, and when the diff couldn't be read.
    diff: str | None = None


async def run_implementer(
    role: RoleRuns, runner: RoleRunner, copy: WorkingCopy, agent_list: Path
) -> RoleRun:
    """Starts the implementer on the eval case's issue in the working copy `copy`, as
    a run starts it (TR-38, TR-47), and reads the diff of what it changed.

    `agent_list` is the list of roles `runner` keeps.
    """
    issue_body = issue_body_of(role)
    definition = replace(
        implementer(role.acceptance_test_files),
        turn_cap=factory_config().settings.turn_caps.implementer,
    )
    handed_back: ImplementerResult | None = None
    error = None
    started = False
    try:
        # Meets TR-38.
        await make("setup", working_copy_folder(copy))
        # Meets TR-38, and otherwise the diff would show what setup left as the
        # implementer's work.
        await refuse_files_setup_left(copy)
        started = True
        outcome = await runner.start(definition, issue_body, copy.path, copy.user)
        handed_back = outcome.result
    except ROLE_JOB_ERRORS as role_error:
        error = str(role_error)
    diff = None
    # Only once the implementer started, so the diff holds nothing but its work.
    if started:
        try:
            diff = await changes(copy)
        except GitError as git_error:
            error = error or str(git_error)
    return role_run(handed_back, error, agent_list, diff)


def issue_body_of(role: RoleRuns) -> str:
    """The body of the eval case's issue, which the role run needs."""
    if role.issue_body is None:
        message = f"A role run of the {role.name} needs the eval case's issue."
        raise ValueError(message)
    return role.issue_body


async def refuse_files_setup_left(copy: WorkingCopy) -> None:
    """Raises ContractError when `make setup` added or changed a file git doesn't
    ignore."""
    files = await changed_files(copy)
    if files:
        message = (
            f"`make setup` added or changed files that git doesn't ignore:"
            f" {listed(files)}. So the eval case's repo doesn't meet the project"
            " contract, and the implementer's diff would show them as its work."
        )
        raise ContractError(message)


async def changes(copy: WorkingCopy) -> str:
    """The diff from the commit the working copy started from to the files in it,
    each file git doesn't ignore included, whether the implementer committed it or
    not."""
    await in_copy(copy, "add", "--all")
    return await in_copy(
        copy,
        *("diff", "--cached", "--no-color", "--no-ext-diff", "--no-textconv"),
        copy.start,
    )


async def run_role(
    role: RoleRuns, review_context: ReviewContext, agent_list: Path
) -> RoleRun:
    """Runs the eval case's role on the review diff, in a copy of its own, as a run
    runs it.

    `agent_list` is the list of roles the review context's runner keeps.
    """
    # The eval case's prompt.md isn't part of a role run's input (TR-38).
    work = ReviewedWork(role.issue_body, role.acceptance_test_files)
    ended: dict[str, Review] = {}
    handed_back: ResultModel | None = None
    error = None
    try:
        if role.role_name == FIX_VALIDATOR_NAME:
            handed_back = await run_fix_validator(
                review_context,
                issue_body_of(role),
                role.findings_to_validate,
                role.answers,
            )
        elif role.reviewer is None:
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
    return role_run(handed_back, error, agent_list)


def role_run(
    handed_back: ResultModel | None,
    error: str | None,
    agent_list: Path,
    diff: str | None = None,
) -> RoleRun:
    """The role run of a role that handed back `handed_back`. `handed_back` is None
    when the role's job aborted or it handed back no result."""
    entry = last_entry(agent_list)
    result: JsonValue = None
    if handed_back is not None:
        result = handed_back.model_dump(mode="json")
    elif entry is not None:
        # The result of a role whose result aborts its job, such as one that stopped.
        result = entry.result
    return RoleRun(
        result=result,
        error=error,
        cost_usd=None if entry is None else entry.cost_usd,
        turns=None if entry is None else entry.turns,
        duration_ms=None if entry is None else entry.duration_ms,
        diff=diff,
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
