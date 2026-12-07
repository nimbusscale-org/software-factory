"""A run's admission phase: the checks of the issue, the clone of the working copy, and
the checks of the project's repo."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from software_factory.config import Settings
from software_factory.git.command import CommitId, GitError
from software_factory.git.working_copy import working_copy
from software_factory.github.issue import Issue
from software_factory.loop.acceptance import (
    AcceptanceBranchError,
    AcceptanceTests,
    acceptance_tests,
    check_failing_before_work,
)
from software_factory.loop.check_step import check_default_branch_docs
from software_factory.loop.contract import ContractError, check_specs, check_targets
from software_factory.loop.issue_rules import CheckedIssue, check_issue
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.role_users import RoleCommandError

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from contextlib import AsyncExitStack

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.run import RunRequest, Services


class NotAdmittedError(Exception):
    """The admission phase refuses the run, with each reason (FR-428-1)."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("\n\n".join(reasons))
        self.reasons = reasons


@dataclass(frozen=True)
class AdmittedRun:
    """A run the admission phase didn't refuse, with what the admission phase read."""

    issue: Issue
    settings: Settings
    acceptance: AcceptanceTests | None
    # The commit on the project's default branch that the run branch starts from.
    start: CommitId
    working_copy: Path


ADMITTED_RUN = TypeAdapter(AdmittedRun)


async def admit(
    request: RunRequest,
    services: Services,
    branch: str,
    working_copy_removal: AsyncExitStack,
) -> AdmittedRun:
    """Runs the admission phase. Adds the removal of the working copy it clones to
    `working_copy_removal`.

    Raises NotAdmittedError when the phase refuses the run.
    """
    repo = request.repo
    checked_issue = await check_issue(services.graphql, repo, request.issue_number)
    path = Path(
        services.home,
        "working-copies",
        repo.owner,
        repo.name,
        branch.replace("/", "-"),
    )
    clone = working_copy(
        services.remote(repo), branch, path, services.role_users.implementer
    )
    try:
        copy = await working_copy_removal.enter_async_context(clone)
    except (GitError, RoleCommandError) as error:
        # Meets FR-78 for the clone, and FR-428-1 for the checks of the issue, which
        # ran before it.
        raise NotAdmittedError([*checked_issue.reasons, str(error)]) from error
    return await admission(request, services, checked_issue, copy)


async def admission(
    request: RunRequest,
    services: Services,
    checked_issue: CheckedIssue,
    copy: WorkingCopy,
) -> AdmittedRun:
    """Runs the admission phase's checks of the project's repo.

    Raises NotAdmittedError when one of them, or a check of the issue, refuses the run.
    Each check runs unless it needs one that refused the run (FR-428-1).
    """
    checks = AdmissionChecks(list(checked_issue.reasons))
    settings = await checks.check(read_settings(copy))
    acceptance = await checks.check(acceptance_tests(copy, request.issue_number))
    await checks.check(check_specs(copy))
    # Before the project's targets, which can change the working copy.
    await checks.check(check_default_branch_docs(copy, services.factory_plugin))
    targets = await checks.check(check_targets(copy))
    if isinstance(acceptance, AcceptanceTests) and targets is not Refused.REFUSED:
        await checks.check(check_failing_before_work(copy, acceptance))
    issue = checked_issue.issue
    if (
        checks.reasons
        or not isinstance(issue, Issue)
        or not isinstance(settings, Settings)
        or acceptance is Refused.REFUSED
    ):
        raise NotAdmittedError(checks.reasons)
    return AdmittedRun(issue, settings, acceptance, copy.start, copy.path)


class Refused(Enum):
    """What a check of the admission phase hands back when it refuses the run."""

    REFUSED = auto()


# The errors that a check of the admission phase refuses the run with. GitError and
# RoleCommandError are there for FR-78.
ADMISSION_ERRORS = (
    SettingsError,
    AcceptanceBranchError,
    ContractError,
    GitError,
    RoleCommandError,
)


@dataclass
class AdmissionChecks:
    # The reason from each check that refused the run.
    reasons: list[str] = field(default_factory=list)

    async def check[T](self, check: Awaitable[T]) -> T | Refused:
        """What `check` hands back, or REFUSED, with its reason kept, when it refuses
        the run."""
        try:
            return await check
        except ADMISSION_ERRORS as error:
            self.reasons.append(str(error))
            return Refused.REFUSED


async def read_settings(copy: WorkingCopy) -> Settings:
    """Raises SettingsError when a setting isn't valid (FR-26)."""
    return project_settings(await read_settings_file(copy))


async def read_settings_file(copy: WorkingCopy) -> str | None:
    """The settings file on the project's default branch, which the run starts with.

    Meets FR-99.
    """
    return await settings_file_at(copy.path, copy.start, copy.user)
