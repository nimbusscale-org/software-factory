"""Loading an eval case from its folder, `evals/cases/<case>/` (TD-50)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from software_factory.evals.earlier_findings import REVIEWER_FINDING
from software_factory.evals.errors import EvalCaseError
from software_factory.evals.graders import (
    FRONT_MATTER_LINE,
    RoleGrader,
    SkillGrader,
    read_role_graders,
    read_skill_graders,
)
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.reviewers import REVIEWERS, Reviewer
from software_factory.loop.rounds import GIVEN_MARKS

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
# Which eval runs pick the eval case.
Tier = Literal["core", "extended"]
CORE: Final = "core"
# The tag of an eval case that passed as often in its ablation runs (TR-45).
REGRESSION = "regression"
# A role's name as an eval case's `case.yaml` writes it.
RoleName = Literal["quality-reviewer", "doc-reviewer"]
# Whether the implementer declined an earlier finding, didn't get it, or got it and
# didn't decline it.
EarlierFindingStatus = Literal["declined", "not_given", "given"]


class CaseFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SkillSettings(CaseFileModel):
    runs: int = Field(default=3, ge=1)
    model: str
    max_turns: int = Field(ge=1)


class EarlierFindingSettings(BaseModel):
    # Its other keys are the finding's fields, which only the role's result schema can
    # check, so they're checked once the role is known.
    model_config = ConfigDict(extra="allow", strict=True, frozen=True)

    # As a run numbers its findings (TD-12).
    finding_id: str = Field(alias="id", pattern=r"^R[1-9][0-9]*-[1-9][0-9]*$")
    status: EarlierFindingStatus


class RoleSettings(CaseFileModel):
    name: RoleName
    runs: int = Field(default=3, ge=1)
    earlier_findings: list[EarlierFindingSettings] = []
    acceptance_test_files: list[str] = []


class CaseFile(CaseFileModel):
    name: str
    # For people. A judge never sees it.
    description: str
    tier: Tier
    # The factory's issue the eval case came from, and why it's in its tier.
    issue: int | None = Field(default=None, ge=1)
    reason: str | None = None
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
class EarlierFinding:
    numbered: NumberedFinding
    status: EarlierFindingStatus


@dataclass(frozen=True)
class RoleRuns:
    reviewer: Reviewer
    role_name: RoleName
    runs: int
    # The body of the issue the reviewed work is for, or None when it has none.
    issue_body: str | None
    graders: tuple[RoleGrader, ...]
    # The reviewer's own findings from the run's earlier rounds.
    earlier_findings: tuple[EarlierFinding, ...]
    # Paths in the eval case's repo.
    acceptance_test_files: tuple[str, ...]


@dataclass(frozen=True)
class EvalCase:
    folder: Path
    name: str
    tier: Tier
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
        tier=case_file.tier,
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
    refuse_tier_named_tag(path, case_file)
    refuse_core_case_not_backed(path, case_file)
    return case_file


def refuse_tier_named_tag(path: Path, case_file: CaseFile) -> None:
    """Refuses a tag with a tier's name, since a tag is a marker too, and would put the
    eval case in that tier's eval runs."""
    if named := sorted(set(case_file.tags) & set(get_args(Tier))):
        message = f"{path} has the tag {named[0]}, which is a tier's name."
        raise EvalCaseError(message)


def refuse_core_case_not_backed(path: Path, case_file: CaseFile) -> None:
    if case_file.tier != CORE:
        return
    if case_file.issue is None or not (case_file.reason or "").strip():
        message = (
            f"{path} is a {CORE} eval case, so it needs the issue it came from and a"
            " reason: what an agent didn't do, or why the owner asked for it."
        )
        raise EvalCaseError(message)
    if REGRESSION in case_file.tags:
        message = (
            f"{path} is a {CORE} eval case tagged {REGRESSION}. Only a full run picks"
            f" an eval case tagged {REGRESSION}, so it's extended."
        )
        raise EvalCaseError(message)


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
    reviewer = reviewer_named(settings.name)
    return RoleRuns(
        reviewer=reviewer,
        role_name=settings.name,
        runs=settings.runs,
        issue_body=issue.read_text(encoding="utf-8") if issue.is_file() else None,
        graders=read_role_graders(graders),
        earlier_findings=earlier_findings(folder, settings, reviewer),
        acceptance_test_files=tuple(settings.acceptance_test_files),
    )


def earlier_findings(
    folder: Path, settings: RoleSettings, reviewer: Reviewer
) -> tuple[EarlierFinding, ...]:
    ids = [earlier.finding_id for earlier in settings.earlier_findings]
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        message = (
            f"{folder / CASE_FILE} has more than one earlier finding with the ID"
            f" {repeated[0]}."
        )
        raise EvalCaseError(message)
    found = [
        earlier_finding(folder, settings.name, reviewer, earlier)
        for earlier in settings.earlier_findings
    ]
    refuse_not_given_from_given_rounds(folder, found)
    # Meets TR-47: the role gets them in ID order, whatever order the case lists
    # them in.
    return tuple(sorted(found, key=lambda e: id_order(e.numbered.finding_id)))


def refuse_not_given_from_given_rounds(
    folder: Path, found: list[EarlierFinding]
) -> None:
    """Refuses a finding that's `not_given` though its round gave the implementer the
    round's findings with its mark (FR-23)."""
    given_rounds = {
        id_order(e.numbered.finding_id)[0]
        for e in found
        if e.numbered.finding.mark == "important"
    }
    for e in found:
        round_number = id_order(e.numbered.finding_id)[0]
        if (
            e.status == "not_given"
            and e.numbered.finding.mark in GIVEN_MARKS
            and round_number in given_rounds
        ):
            message = (
                f"{folder / CASE_FILE} has the earlier finding {e.numbered.finding_id},"
                f" with the status not_given and the mark {e.numbered.finding.mark}."
                f" Round {round_number} has an important finding, so a run gives the"
                f" implementer each of its findings marked"
                f" {' or '.join(sorted(GIVEN_MARKS))}."
            )
            raise EvalCaseError(message)


def id_order(finding_id: str) -> tuple[int, int]:
    """The finding's round and place, from an ID such as `R2-3` (TD-12)."""
    round_number, place = finding_id.removeprefix("R").split("-")
    return int(round_number), int(place)


def earlier_finding(
    folder: Path,
    role_name: RoleName,
    reviewer: Reviewer,
    earlier: EarlierFindingSettings,
) -> EarlierFinding:
    try:
        finding = REVIEWER_FINDING[role_name](earlier.model_extra or {})
    except ValidationError as error:
        message = (
            f"{folder / CASE_FILE} has the earlier finding {earlier.finding_id}, which"
            f" isn't a finding in the {reviewer.name}'s result schema: {error}"
        )
        raise EvalCaseError(message) from error
    if earlier.status != "not_given" and finding.mark not in GIVEN_MARKS:
        message = (
            f"{folder / CASE_FILE} has the earlier finding {earlier.finding_id}, with"
            f" the status {earlier.status} and the mark {finding.mark}. A run gives the"
            f" implementer only findings marked {' or '.join(sorted(GIVEN_MARKS))}."
        )
        raise EvalCaseError(message)
    return EarlierFinding(NumberedFinding(earlier.finding_id, finding), earlier.status)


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
