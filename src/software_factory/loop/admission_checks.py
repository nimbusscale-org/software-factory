"""How the admission phase runs its checks, each of which can refuse the run, and
reads the project's settings."""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.loop.acceptance import AcceptanceBranchError
from software_factory.loop.contract import ContractError
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.role_users import RoleCommandError

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from software_factory.config import Settings
    from software_factory.git.working_copy import WorkingCopy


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
