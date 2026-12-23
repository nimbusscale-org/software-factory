import tomllib
from functools import cache
from importlib.resources import files
from typing import Literal, get_args
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

type StatusKey = Literal[
    "backlog",
    "ready",
    "needs_attention",
    "in_development",
    "in_review",
    "done",
]

# The colors GitHub's API takes for a status on a board, and for an issue type.
type GitHubColor = Literal[
    "GRAY", "BLUE", "GREEN", "YELLOW", "ORANGE", "RED", "PINK", "PURPLE"
]


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class BoardName(ConfigModel):
    owner: str
    number: int = Field(ge=1)


class BoardStatus(ConfigModel):
    name: str
    color: GitHubColor
    description: str


class IssueType(ConfigModel):
    color: GitHubColor
    description: str


class RepoLabel(ConfigModel):
    # Six hex digits, lowercase, as GitHub's API hands a label's color back.
    color: str = Field(pattern=r"^[0-9a-f]{6}$")
    description: str


class TurnBudgets(ConfigModel):
    implementer: int = Field(ge=1)
    quality_reviewer: int = Field(ge=1)
    doc_reviewer: int = Field(ge=1)
    decision_reviewer: int = Field(ge=1)
    fact_checker: int = Field(ge=1)
    fix_validator: int = Field(ge=1)
    planner: int = Field(ge=1)
    plan_reviewer: int = Field(ge=1)


class CheckDocs(ConfigModel):
    ignore: list[str]


class CheckTests(ConfigModel):
    ignore: list[str]


class ProtectedFiles(ConfigModel):
    paths: list[str]

    @field_validator("paths")
    @classmethod
    def paths_from_the_root(cls, paths: list[str]) -> list[str]:
        """Meets TD-647-1. An entry that's empty or starts with `/` would match no
        file, so the project would think a file is protected when it isn't."""
        for entry in paths:
            if not entry or entry.startswith("/"):
                message = (
                    "Each entry is a path from the repo's root, so it can't be empty or"
                    f" start with `/`: {entry!r}"
                )
                raise ValueError(message)
        return paths


class Settings(ConfigModel):
    """The settings a run and the review command use. A project can set each one in its
    settings file."""

    # Meets FR-745-8. The name of a time zone, such as `America/New_York`.
    time_zone: str
    turn_budgets: TurnBudgets
    # The doc check script and the test check script read these from the settings file
    # themselves. They're here so the factory checks them, and doesn't treat them as
    # settings that aren't valid (TR-14, FR-26, FR-94).
    check_docs: CheckDocs
    check_tests: CheckTests
    # Meets FR-647-1.
    protected_files: ProtectedFiles

    @field_validator("time_zone")
    @classmethod
    def names_a_time_zone(cls, time_zone: str) -> str:
        try:
            ZoneInfo(time_zone)
        # A name with no time zone raises a KeyError, one that isn't a path inside the
        # time zone folder a ValueError, and one of a folder, such as `America`, can
        # raise an OSError.
        except (KeyError, ValueError, OSError) as error:
            message = f"{time_zone!r} isn't the name of a time zone."
            raise ValueError(message) from error
        return time_zone


class ProgressCommentConfig(ConfigModel):
    # Meets TR-745-1.
    request_time_limit_seconds: int = Field(ge=1)


class FactoryConfig(ConfigModel):
    board: BoardName
    statuses: dict[StatusKey, BoardStatus]
    # Each issue type the board's owner has, by its name.
    issue_types: dict[str, IssueType]
    # Each label by its name.
    labels: dict[str, RepoLabel]
    # The factory's default for each setting, such as each turn budget (FR-528-2).
    settings: Settings
    progress_comment: ProgressCommentConfig

    @field_validator("statuses")
    @classmethod
    def has_every_status(
        cls, statuses: dict[StatusKey, BoardStatus]
    ) -> dict[StatusKey, BoardStatus]:
        missing = set(get_args(StatusKey.__value__)) - set(statuses)
        if missing:
            names = ", ".join(sorted(missing))
            message = f"The factory's config has no status {names}."
            raise ValueError(message)
        return statuses


@cache
def factory_config() -> FactoryConfig:
    text = (files("software_factory") / "factory.toml").read_text(encoding="utf-8")
    return FactoryConfig.model_validate(tomllib.loads(text))
