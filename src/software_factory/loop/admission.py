"""The admission phase's checks of the project's repo, and what the phase reads."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import Settings
from software_factory.git.command import CommitId, GitError
from software_factory.github.issue import Issue
from software_factory.loop.acceptance import (
    AcceptanceBranchError,
    AcceptanceTests,
    acceptance_tests,
    check_failing_before_work,
)
from software_factory.loop.check_step import check_default_branch_docs
from software_factory.loop.contract import ContractError, check_specs, check_targets
from software_factory.loop.job_list import job_record
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.role_users import RoleCommandError

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.issue_rules import CheckedIssue
    from software_factory.loop.run import RunRequest, Services


@dataclass(frozen=True)
class AdmittedRun:
    """A run the admission phase didn't refuse, with what the admission phase read."""

    issue: Issue
    settings: Settings
    acceptance: AcceptanceTests | None
    # The commit on the project's default branch that the run branch starts from.
    start: CommitId
    # Where the working copy is.
    working_copy: Path


ADMITTED_RUN = job_record(AdmittedRun, Issue, Settings, AcceptanceTests, CommitId, Path)


class AdmissionRefusedError(Exception):
    """The admission phase refuses the run. `reasons` holds the reason from each check
    that refused it (FR-428-1)."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("\n\n".join(reasons))
        self.reasons = reasons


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


async def admission(
    request: RunRequest,
    services: Services,
    checked_issue: CheckedIssue,
    copy: WorkingCopy,
) -> AdmittedRun:
    """Runs the admission phase's checks of the project's repo.

    Raises AdmissionRefusedError when one of them, or a check of the issue, refuses
    the run. Each check runs unless it needs one that refused the run (FR-428-1).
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
        or issue is None
        or settings is Refused.REFUSED
        or acceptance is Refused.REFUSED
    ):
        raise AdmissionRefusedError(checks.reasons)
    return AdmittedRun(issue, settings, acceptance, copy.start, copy.path)


async def read_settings(copy: WorkingCopy) -> Settings:
    """Raises SettingsError when a setting isn't valid (FR-26)."""
    return project_settings(await read_settings_file(copy))


async def read_settings_file(copy: WorkingCopy) -> str | None:
    """The settings file on the project's default branch, which the run starts with.

    Meets FR-99.
    """
    return await settings_file_at(copy.path, copy.start, copy.user)
