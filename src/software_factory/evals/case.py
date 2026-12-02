"""Loading a role eval case from its folder, `evals/roles/<role>/<case>/`."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from software_factory.loop.reviewers import REVIEWERS, Reviewer

if TYPE_CHECKING:
    from pathlib import Path

CASE_FILE = "case.yaml"
PLACE_FILES = "place-files.sh"
FILES = "files"
ISSUE_FILE = "issue.md"
GRADERS = "graders"
LLM_GRADER = "llm"
FRONT_MATTER_LINE = "---"


class EvalCaseError(Exception):
    """An eval case's files aren't valid. The message names the file and says why."""


class CaseFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    name: str
    # For people. The judge never sees it.
    description: str
    # How many times the role runs on the eval case.
    runs: int = Field(default=3, ge=1)
    # The name of the folder in `evals/docs/` whose eval case this one is the twin of.
    twin_of: str | None = None


class GraderFrontMatter(BaseModel):
    # A docs eval case's grader has more keys, such as `focus`, which say what its
    # judge is shown. A role eval's judge is always shown the role's result (TD-42).
    model_config = ConfigDict(extra="ignore", strict=True, frozen=True)

    type: str


@dataclass(frozen=True)
class Grader:
    # The grader's file name in the eval case's `graders/`.
    file: str
    statement: str


@dataclass(frozen=True)
class EvalCase:
    folder: Path
    name: str
    reviewer: Reviewer
    runs: int
    # The script that builds the eval case's repo, in the eval case's own folder, or
    # in its docs eval case's when it's a twin (TD-38).
    place_files: Path
    # The body of the issue the reviewed work is for, or None when it has none.
    issue_body: str | None
    graders: tuple[Grader, ...]


def find_cases(role_evals: Path, docs_evals: Path) -> list[EvalCase]:
    """Every eval case in `role_evals`, by its folder's path.

    `docs_evals` is the folder of the docs eval cases a twin is made from.
    """
    folders = sorted(path.parent for path in role_evals.glob(f"*/*/{CASE_FILE}"))
    return [load_case(folder, docs_evals) for folder in folders]


def load_case(folder: Path, docs_evals: Path) -> EvalCase:
    """The eval case in `folder`. Raises EvalCaseError when its files aren't valid."""
    case_file = read_case_file(folder / CASE_FILE)
    issue = folder / ISSUE_FILE
    return EvalCase(
        folder=folder,
        name=case_file.name,
        reviewer=reviewer_of(folder),
        runs=case_file.runs,
        place_files=place_files_of(folder, case_file.twin_of, docs_evals),
        issue_body=issue.read_text(encoding="utf-8") if issue.is_file() else None,
        graders=read_graders(folder / GRADERS),
    )


def read_case_file(path: Path) -> CaseFile:
    try:
        return CaseFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (yaml.YAMLError, ValidationError) as error:
        message = f"{path} isn't a valid {CASE_FILE}: {error}"
        raise EvalCaseError(message) from error


def reviewer_of(folder: Path) -> Reviewer:
    """The reviewer the eval case's role folder names, such as `quality-reviewer`."""
    role = folder.parent.name
    for reviewer in REVIEWERS:
        if reviewer.name.replace(" ", "-") == role:
            return reviewer
    names = ", ".join(r.name.replace(" ", "-") for r in REVIEWERS)
    message = (
        f"{folder} is in the folder {role}, which names no role. Use one of: {names}."
    )
    raise EvalCaseError(message)


def place_files_of(folder: Path, twin_of: str | None, docs_evals: Path) -> Path:
    """The script that builds the eval case's repo."""
    own_files = [p for p in (folder / PLACE_FILES, folder / FILES) if p.exists()]
    if twin_of is None:
        if not (folder / PLACE_FILES).is_file():
            message = f"{folder} has no {PLACE_FILES}, and isn't a twin."
            raise EvalCaseError(message)
        return folder / PLACE_FILES
    # Meets TD-38.
    if own_files:
        names = " and ".join(p.name for p in own_files)
        message = (
            f"{folder} is a twin of {twin_of}, so it uses that eval case's files,"
            f" and can't have {names} of its own."
        )
        raise EvalCaseError(message)
    place_files = docs_evals / twin_of / PLACE_FILES
    if not place_files.is_file():
        message = f"{folder} is a twin of {twin_of}, and {place_files} doesn't exist."
        raise EvalCaseError(message)
    return place_files


def read_graders(folder: Path) -> tuple[Grader, ...]:
    paths = sorted(folder.glob("*.md")) if folder.is_dir() else []
    if not paths:
        message = f"{folder} holds no grader."
        raise EvalCaseError(message)
    return tuple(read_grader(path) for path in paths)


def read_grader(path: Path) -> Grader:
    """The grader in the file at `path`: front matter, then the statement."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[0] != FRONT_MATTER_LINE or FRONT_MATTER_LINE not in lines[1:]:
        message = f"{path} has no front matter between two {FRONT_MATTER_LINE} lines."
        raise EvalCaseError(message)
    end = lines.index(FRONT_MATTER_LINE, 1)
    try:
        front_matter = GraderFrontMatter.model_validate(
            yaml.safe_load("\n".join(lines[1:end]))
        )
    except (yaml.YAMLError, ValidationError) as error:
        message = f"{path} has front matter that isn't valid: {error}"
        raise EvalCaseError(message) from error
    if front_matter.type != LLM_GRADER:
        message = (
            f"{path} is a grader of type {front_matter.type}, and a role eval supports"
            f" only {LLM_GRADER} graders."
        )
        raise EvalCaseError(message)
    statement = "\n".join(lines[end + 1 :]).strip()
    if not statement:
        message = f"{path} has no statement after its front matter."
        raise EvalCaseError(message)
    return Grader(file=path.name, statement=statement)
