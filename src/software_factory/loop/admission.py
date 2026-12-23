"""The admission phase of a run: the checks that refuse the run, or admit it with
what they read."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.config import Settings
from software_factory.git.command import CommitId, GitError
from software_factory.git.working_copy import WorkingCopy
from software_factory.github.issue import Issue
from software_factory.loop.acceptance import (
    AcceptanceBranchError,
    AcceptanceTests,
    acceptance_tests,
    check_failing_before_work,
)
from software_factory.loop.check_step import check_default_branch_docs
from software_factory.loop.contract import ContractError, check_specs, check_targets
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.run_end import record_refused
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.role_users import RoleCommandError, RoleUser

if TYPE_CHECKING:
    from collections.abc import Awaitable, Sequence

    from pydantic import JsonValue

    from software_factory.git.working_copy import Remote
    from software_factory.loop.issue_rules import CheckedIssue
    from software_factory.loop.run import RunRequest, Services


class RunRefusedError(Exception):
    """The run is refused. The message says why, in words for whoever started the run
    (FR-122).

    `settings` is the project's settings, or None when the run was refused before it
    read them, or because they couldn't be read or one of them isn't valid.
    """

    def __init__(self, message: str, settings: Settings | None = None) -> None:
        super().__init__(message)
        self.settings = settings


@dataclass(frozen=True)
class AdmittedRun:
    """A run the admission phase didn't refuse, with what the admission phase read and
    the working copy it read it from."""

    issue: Issue
    settings: Settings
    acceptance: AcceptanceTests | None
    working_copy: WorkingCopy
    # Whether a resumed run took this from the admission phase's finish in its job
    # list.
    before_resume: bool = False


def admission_handed_back(admitted: AdmittedRun) -> dict[str, JsonValue]:
    acceptance, copy = admitted.acceptance, admitted.working_copy
    return {
        "issue": as_json(admitted.issue),
        "settings": as_json(admitted.settings),
        "acceptance": None if acceptance is None else as_json(acceptance),
        "start": copy.start,
        "working_copy": str(copy.path),
    }


def admitted_before_resume(
    handed_back: dict[str, JsonValue], remote: Remote, run_branch: str, user: RoleUser
) -> AdmittedRun:
    """The run that the admission phase's finish in a resumed run's job list admitted.
    `remote`, `run_branch` and `user` are its working copy's.

    Raises JobListError when the finish doesn't fit what `admission_handed_back` gives.
    """
    acceptance = handed_back.get("acceptance")
    copy = WorkingCopy(
        path=Path(from_json(str, handed_back.get("working_copy"))),
        remote=remote,
        run_branch=run_branch,
        start=from_json(CommitId, handed_back.get("start")),
        user=user,
    )
    return AdmittedRun(
        issue=from_json(Issue, handed_back.get("issue")),
        settings=from_json(Settings, handed_back.get("settings")),
        acceptance=None
        if acceptance is None
        else from_json(AcceptanceTests, acceptance),
        working_copy=copy,
        before_resume=True,
    )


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

    Raises RunRefusedError when one of them, or a check of the issue, refuses the run.
    Each check runs unless it needs one that refused the run (FR-428-1).
    """
    checks = AdmissionChecks(list(checked_issue.reasons))
    settings = await checks.check(read_settings(copy))
    acceptance = await checks.check(acceptance_tests(copy, request.issue_number))
    await checks.check(check_specs(copy))
    # Before the project's targets, which can change the working copy.
    await checks.check(check_default_branch_docs(copy, services.standards_plugin))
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
        raise refused(
            services,
            checks.reasons,
            None if settings is Refused.REFUSED else settings,
        )
    return AdmittedRun(issue, settings, acceptance, copy)


async def read_settings(copy: WorkingCopy) -> Settings:
    """Raises SettingsError when a setting isn't valid (FR-26)."""
    return project_settings(await read_settings_file(copy))


async def read_settings_file(copy: WorkingCopy) -> str | None:
    """The settings file on the project's default branch, which the run starts with.

    Meets FR-99.
    """
    return await settings_file_at(copy.path, copy.start, copy.user)


def refused(
    services: Services, reasons: Sequence[str], settings: Settings | None = None
) -> RunRefusedError:
    """The error that refuses the run, which gives each of `reasons` (FR-428-1).

    Records the refusal in the run folder.
    """
    error = RunRefusedError("\n\n".join(reasons), settings)
    record_refused(services.run_end, str(error))
    return error
