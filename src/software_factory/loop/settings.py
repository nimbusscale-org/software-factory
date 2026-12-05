import tomllib
from typing import TYPE_CHECKING

from pydantic import ValidationError

from software_factory.config import Settings, factory_config
from software_factory.git.working_copy import file_at

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.role_users import RoleUser

SETTINGS_FILE = "software-factory.toml"


class SettingsError(Exception):
    """A setting the project sets isn't valid (FR-26, FR-94).

    The message says why, in words for the owner.
    """


async def settings_file_at(
    repo: Path, commit: CommitId, user: RoleUser | None = None
) -> str | None:
    """The text of the project's settings file at `commit`, or None when it has none.

    `user` is the role's user that owns `repo`, or None for a repo of the workflow's
    own.
    """
    try:
        return await file_at(repo, commit, SETTINGS_FILE, user)
    except UnicodeDecodeError as error:
        message = f"The project's {SETTINGS_FILE} isn't UTF-8 text: {error}"
        raise SettingsError(message) from error


def project_settings(settings_file: str | None) -> Settings:
    """The settings from the project, else the factory. Meets TR-14 for the project's
    settings.

    `settings_file` is the text of the project's settings file, or None when the
    project has none.
    """
    defaults = factory_config().settings
    if settings_file is None:
        return defaults
    try:
        values = tomllib.loads(settings_file)
    except tomllib.TOMLDecodeError as error:
        message = f"The project's {SETTINGS_FILE} isn't valid TOML: {error}"
        raise SettingsError(message) from error
    try:
        return Settings.model_validate(merged(defaults.model_dump(), values))
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in problem['loc'])}: {problem['msg']}"
            for problem in error.errors()
        )
        message = f"The project's {SETTINGS_FILE} has a setting that isn't valid. "
        raise SettingsError(message + problems) from error


def merged(
    defaults: Mapping[str, object], values: Mapping[str, object]
) -> dict[str, object]:
    """The defaults, with each value the project sets in place of its default."""
    result = dict(defaults)
    for name, value in values.items():
        default = defaults.get(name)
        if isinstance(default, dict) and isinstance(value, dict):
            result[name] = merged(default, value)
        else:
            result[name] = value
    return result
