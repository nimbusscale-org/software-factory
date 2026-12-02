"""Loading an eval case from its folder, `evals/cases/<case>/` (TD-50)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from software_factory.evals.errors import EvalCaseError
from software_factory.evals.graders import (
    FRONT_MATTER_LINE,
    RoleGrader,
    SkillGrader,
    read_role_graders,
    read_skill_graders,
)
from software_factory.loop.reviewers import REVIEWERS, Reviewer

if TYPE_CHECKING:
    from pathlib import Path

CASE_FILE = "case.yaml"
PLACE_FILES = "place-files.sh"
PROMPT_FILE = "prompt.md"
ISSUE_FILE = "issue.md"
GRADERS = "graders"
SKILL: Final = "skill"
ROLE: Final = "role"

RunKind = Literal["skill", "role"]
# A role's name as an eval case's `case.yaml` writes it.
RoleName = Literal["quality-reviewer", "doc-reviewer"]


class CaseFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SkillSettings(CaseFileModel):
    runs: int = Field(default=3, ge=1)
    model: str
    max_turns: int = Field(ge=1)


class RoleSettings(CaseFileModel):
    name: RoleName
    runs: int = Field(default=3, ge=1)


class CaseFile(CaseFileModel):
    name: str
    # For people. A judge never sees it.
    description: str
    tags: list[str]
    default: RunKind
    skill: SkillSettings | None = None
    role: RoleSettings | None = None


@dataclass(frozen=True)
class SkillRuns:
    runs: int
    model: str
    max_turns: int
    prompt: str
    graders: tuple[SkillGrader, ...]


@dataclass(frozen=True)
class RoleRuns:
    reviewer: Reviewer
    role_name: RoleName
    runs: int
    # The body of the issue the reviewed work is for, or None when it has none.
    issue_body: str | None
    graders: tuple[RoleGrader, ...]


@dataclass(frozen=True)
class EvalCase:
    folder: Path
    name: str
    tags: tuple[str, ...]
    default: RunKind
    # The script that builds the eval case's repo, which its skill runs and its role
    # runs both use (TD-50).
    place_files: Path
    # Each is None when the eval case has no runs of that kind.
    skill: SkillRuns | None
    role: RoleRuns | None


def find_cases(cases: Path) -> list[EvalCase]:
    """Every eval case in `cases`, by its folder's path."""
    folders = sorted(path.parent for path in cases.glob(f"*/{CASE_FILE}"))
    return [load_case(folder) for folder in folders]


def load_case(folder: Path) -> EvalCase:
    """The eval case in `folder`. Raises EvalCaseError when its files aren't valid."""
    case_file = read_case_file(folder / CASE_FILE)
    place_files = folder / PLACE_FILES
    if not place_files.is_file():
        message = f"{folder} has no {PLACE_FILES}."
        raise EvalCaseError(message)
    return EvalCase(
        folder=folder,
        name=case_file.name,
        tags=tuple(case_file.tags),
        default=case_file.default,
        place_files=place_files,
        skill=skill_runs(folder, case_file.skill),
        role=role_runs(folder, case_file.role),
    )


def read_case_file(path: Path) -> CaseFile:
    try:
        case_file = CaseFile.model_validate(
            yaml.safe_load(path.read_text(encoding="utf-8"))
        )
    except (yaml.YAMLError, ValidationError) as error:
        message = f"{path} isn't a valid {CASE_FILE}: {error}"
        raise EvalCaseError(message) from error
    kinds = [k for k, s in ((SKILL, case_file.skill), (ROLE, case_file.role)) if s]
    if not kinds:
        message = (
            f"{path} has neither {SKILL} nor {ROLE}, so the eval case has no runs."
        )
        raise EvalCaseError(message)
    if case_file.default not in kinds:
        message = (
            f"{path} has the default {case_file.default}, which the eval case doesn't"
            f" have. It has only {kinds[0]}."
        )
        raise EvalCaseError(message)
    return case_file


def skill_runs(folder: Path, settings: SkillSettings | None) -> SkillRuns | None:
    prompt = folder / PROMPT_FILE
    graders = folder / GRADERS / SKILL
    if settings is None:
        refuse_files_without(folder, SKILL, (prompt, graders))
        return None
    if not prompt.is_file():
        message = f"{folder} has {SKILL} in its {CASE_FILE}, and no {PROMPT_FILE}."
        raise EvalCaseError(message)
    text = prompt.read_text(encoding="utf-8")
    if text.split("\n", maxsplit=1)[0] == FRONT_MATTER_LINE:
        message = (
            f"{prompt} starts with front matter. It holds only the prompt, and the"
            f" skill run's settings go in {CASE_FILE}."
        )
        raise EvalCaseError(message)
    if not text.strip():
        message = f"{prompt} is empty."
        raise EvalCaseError(message)
    return SkillRuns(
        runs=settings.runs,
        model=settings.model,
        max_turns=settings.max_turns,
        prompt=text,
        graders=read_skill_graders(graders),
    )


def role_runs(folder: Path, settings: RoleSettings | None) -> RoleRuns | None:
    issue = folder / ISSUE_FILE
    graders = folder / GRADERS / ROLE
    if settings is None:
        refuse_files_without(folder, ROLE, (issue, graders))
        return None
    return RoleRuns(
        reviewer=reviewer_named(settings.name),
        role_name=settings.name,
        runs=settings.runs,
        issue_body=issue.read_text(encoding="utf-8") if issue.is_file() else None,
        graders=read_role_graders(graders),
    )


def refuse_files_without(folder: Path, kind: RunKind, paths: tuple[Path, ...]) -> None:
    """Refuses the files of a kind of run the eval case's `case.yaml` doesn't give it,
    since they'd never be used."""
    for path in paths:
        if path.exists():
            message = (
                f"{path} is for {kind} runs, and {folder / CASE_FILE} has no {kind}."
            )
            raise EvalCaseError(message)


def reviewer_named(name: RoleName) -> Reviewer:
    [reviewer] = [r for r in REVIEWERS if r.name.replace(" ", "-") == name]
    return reviewer
