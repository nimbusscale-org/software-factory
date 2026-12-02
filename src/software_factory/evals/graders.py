"""Reading an eval case's graders, one grader a file: front matter, then a body."""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Annotated, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
)

from software_factory.evals.errors import EvalCaseError

if TYPE_CHECKING:
    from pathlib import Path

FRONT_MATTER_LINE = "---"
# The letters a regex grader's `flags` can hold.
REGEX_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}


class FrontMatter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class FileFocus(FrontMatter):
    source: Literal["file"]
    # The file's path in the eval case's repo.
    path: str

    @field_validator("path")
    @classmethod
    def path_in_repo(cls, path: str) -> str:
        # Meets TD-52.
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            message = f"{path} isn't a path inside the eval case's repo"
            raise ValueError(message)
        return path


# What a skill run's grader is about: the session's last message, or a file.
Focus = Literal["last_message"] | FileFocus


class RoleLlmFrontMatter(FrontMatter):
    # A role run's judge is always shown the role's result (TD-42), so the grader has
    # no `focus`.
    type: Literal["llm"]


class SkillLlmFrontMatter(FrontMatter):
    type: Literal["llm"]
    focus: Focus


class ToolUsedFrontMatter(FrontMatter):
    type: Literal["tool_used"]
    tool: str
    # A regex for the tool call's input as compact JSON, with no space after a `:` or
    # a `,`.
    input_match: str | None = None
    min: int = Field(ge=0)
    max: int | None = Field(default=None, ge=0)


class RegexFrontMatter(FrontMatter):
    type: Literal["regex"]
    target: Focus
    match: Literal["contains", "not_contains"]
    flags: str | None = None


SkillFrontMatter = TypeAdapter(
    Annotated[
        SkillLlmFrontMatter | ToolUsedFrontMatter | RegexFrontMatter,
        Field(discriminator="type"),
    ]
)


@dataclass(frozen=True)
class RoleGrader:
    # The grader's file name in the eval case's `graders/role/`.
    file: str
    statement: str


@dataclass(frozen=True)
class SkillLlmGrader:
    file: str
    focus: Focus
    statement: str


@dataclass(frozen=True)
class ToolUsedGrader:
    file: str
    tool: str
    input_match: re.Pattern[str] | None
    min: int
    max: int | None
    # The grader's body, which can be empty.
    statement: str


@dataclass(frozen=True)
class RegexGrader:
    file: str
    target: Focus
    match: Literal["contains", "not_contains"]
    # The grader's body, compiled with its `flags`.
    pattern: re.Pattern[str]


SkillGrader = SkillLlmGrader | ToolUsedGrader | RegexGrader


def read_role_graders(folder: Path) -> tuple[RoleGrader, ...]:
    return tuple(read_role_grader(path) for path in grader_files(folder))


def read_skill_graders(folder: Path) -> tuple[SkillGrader, ...]:
    return tuple(read_skill_grader(path) for path in grader_files(folder))


def grader_files(folder: Path) -> list[Path]:
    paths = sorted(folder.glob("*.md")) if folder.is_dir() else []
    if not paths:
        message = f"{folder} holds no grader."
        raise EvalCaseError(message)
    return paths


def read_role_grader(path: Path) -> RoleGrader:
    front_matter, body = split_grader(path)
    try:
        RoleLlmFrontMatter.model_validate(front_matter)
    except ValidationError as error:
        message = (
            f"{path} isn't a valid role run's grader, which is type llm with no other"
            f" key: {error}"
        )
        raise EvalCaseError(message) from error
    return RoleGrader(file=path.name, statement=statement_of(path, body))


def read_skill_grader(path: Path) -> SkillGrader:
    front_matter, body = split_grader(path)
    try:
        grader = SkillFrontMatter.validate_python(front_matter)
    except ValidationError as error:
        message = f"{path} isn't a valid skill run's grader: {error}"
        raise EvalCaseError(message) from error
    match grader:
        case SkillLlmFrontMatter():
            return SkillLlmGrader(path.name, grader.focus, statement_of(path, body))
        case ToolUsedFrontMatter():
            return tool_used_grader(path, grader, body)
        case RegexFrontMatter():
            # Only line breaks are stripped, since spaces at a pattern's ends are
            # part of what it matches.
            text = body.strip("\n")
            if not text.strip():
                message = f"{path} has no pattern after its front matter."
                raise EvalCaseError(message)
            pattern = compiled(path, text, grader.flags)
            return RegexGrader(path.name, grader.target, grader.match, pattern)


def tool_used_grader(
    path: Path, grader: ToolUsedFrontMatter, body: str
) -> ToolUsedGrader:
    if grader.max is not None and grader.max < grader.min:
        message = (
            f"{path} has a max of {grader.max}, less than its min of {grader.min}."
        )
        raise EvalCaseError(message)
    input_match = None
    if grader.input_match is not None:
        input_match = compiled(path, grader.input_match, None)
    return ToolUsedGrader(
        file=path.name,
        tool=grader.tool,
        input_match=input_match,
        min=grader.min,
        max=grader.max,
        statement=body.strip(),
    )


def split_grader(path: Path) -> tuple[object, str]:
    """The grader's front matter, as YAML loads it, and its body."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[0] != FRONT_MATTER_LINE or FRONT_MATTER_LINE not in lines[1:]:
        message = f"{path} has no front matter between two {FRONT_MATTER_LINE} lines."
        raise EvalCaseError(message)
    end = lines.index(FRONT_MATTER_LINE, 1)
    try:
        front_matter = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError as error:
        message = f"{path} has front matter that isn't valid YAML: {error}"
        raise EvalCaseError(message) from error
    return front_matter, "\n".join(lines[end + 1 :])


def statement_of(path: Path, body: str) -> str:
    statement = body.strip()
    if not statement:
        message = f"{path} has no statement after its front matter."
        raise EvalCaseError(message)
    return statement


def compiled(path: Path, pattern: str, flags: str | None) -> re.Pattern[str]:
    unknown = sorted(set(flags or "") - set(REGEX_FLAGS))
    if unknown:
        known = ", ".join(REGEX_FLAGS)
        message = (
            f"{path} has the regex flags {', '.join(unknown)}, which aren't one of:"
            f" {known}."
        )
        raise EvalCaseError(message)
    bits = re.NOFLAG
    for flag in flags or "":
        bits |= REGEX_FLAGS[flag]
    try:
        return re.compile(pattern, bits)
    except re.error as error:
        message = f"{path} has a regex that doesn't compile: {error}"
        raise EvalCaseError(message) from error
