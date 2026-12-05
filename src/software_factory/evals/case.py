"""Loading an eval case from its folder, `evals/cases/<case>/` (TD-50)."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal, get_args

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
from software_factory.evals.role_inputs import (
    CaseIssue,
    CasePullRequest,
    FindingToCheckSettings,
    FindingToValidateSettings,
    ReviewerName,
    case_issues,
    case_pull_requests,
    findings_to_check,
    findings_to_validate,
    planning_issue,
    read_issue,
    reviewer_named,
)
from software_factory.loop.messages import FindingAnswers

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.issue_details import IssueDetails
    from software_factory.github.pull_request_details import PullRequestDetails
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.reviewers import Reviewer
    from software_factory.roles.planner import PullRequestIssue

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
RoleName = Literal[
    ReviewerName,
    "fact-checker",
    "fix-validator",
    "implementer",
    "planner",
    "plan-reviewer",
]
FIX_VALIDATOR_NAME: Final = "fix-validator"
IMPLEMENTER_NAME: Final = "implementer"
PLANNER_NAME: Final = "planner"
PLAN_REVIEWER_NAME: Final = "plan-reviewer"


class CaseFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SkillSettings(CaseFileModel):
    runs: int = Field(default=3, ge=1)
    model: str
    max_turns: int = Field(ge=1)


class RoleSettings(CaseFileModel):
    name: RoleName
    runs: int = Field(default=3, ge=1)
    acceptance_test_files: list[str] = []
    findings_to_check: list[FindingToCheckSettings] = []
    issues: list[CaseIssue] = []
    findings_to_validate: list[FindingToValidateSettings] = []
    # The path of the blueprint the PR changes, from the repo's root.
    blueprint: str | None = Field(default=None, min_length=1)
    # The number of the issue whose body is the eval case's issue.md.
    issue_number: int | None = Field(default=None, ge=1)
    pull_requests: list[CasePullRequest] = []


# The keys of `role` that set an input a run gives the role, for each role (TR-47).
WITH_ACCEPTANCE_TEST_FILES = ("acceptance_test_files",)
PLANNING_INPUTS = ("blueprint", "issue_number", "issues", "pull_requests")
ROLE_INPUTS: dict[RoleName, tuple[str, ...]] = {
    "quality-reviewer": WITH_ACCEPTANCE_TEST_FILES,
    "doc-reviewer": WITH_ACCEPTANCE_TEST_FILES,
    "implementer": WITH_ACCEPTANCE_TEST_FILES,
    "fact-checker": (*WITH_ACCEPTANCE_TEST_FILES, "findings_to_check", "issues"),
    # No acceptance test files (TR-439-1).
    "fix-validator": ("findings_to_validate",),
    "planner": PLANNING_INPUTS,
    "plan-reviewer": PLANNING_INPUTS,
}
# The keys of `role` that aren't an input.
ROLE_RUN_KEYS = ("name", "runs")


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
class RoleRuns:
    # None when the role isn't a reviewer.
    reviewer: Reviewer | None
    role_name: RoleName
    runs: int
    # The body of the run's issue, or for the planner and the plan reviewer, of the
    # PR's issue. None when there's none. Never None for the implementer or the fix
    # validator.
    issue_body: str | None
    graders: tuple[RoleGrader, ...]
    # Paths in the eval case's repo.
    acceptance_test_files: tuple[str, ...]
    # The round's findings the fact checker checks. Empty for another role.
    findings_to_check: tuple[NumberedFinding, ...]
    # The issues the issue tool of the fact checker, the planner or the plan reviewer
    # hands back (TD-61). Empty for another role.
    issues: tuple[IssueDetails, ...]
    # The findings whose answers the fix validator checks, in ID order, and the
    # implementer's answers to them. Empty for another role.
    findings_to_validate: tuple[NumberedFinding, ...]
    answers: FindingAnswers
    # For the planner and the plan reviewer, the path of the blueprint the PR changes,
    # and the PR's issue, or None when the PR names none. None for another role.
    blueprint: str | None
    pull_request_issue: PullRequestIssue | None
    # The PRs the PR tool of the planner or the plan reviewer hands back (TD-61).
    # Empty for another role.
    pull_requests: tuple[PullRequestDetails, ...]

    @property
    def name(self) -> str:
        """The role's name as the workflow gives it, such as `quality reviewer`."""
        return self.role_name.replace("-", " ")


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
    case_file = folder / CASE_FILE
    name = settings.name
    refuse_keys_not_for(folder, settings)
    issue_body = read_issue(issue)
    reviewer = None
    to_check: tuple[NumberedFinding, ...] = ()
    to_validate: tuple[NumberedFinding, ...] = ()
    answers = FindingAnswers()
    pull_request_issue = None
    match name:
        case "implementer":
            # An implementer role run is the implementer's first start in a run,
            # which has the run's issue (TR-47).
            refuse_no_issue(folder, name)
        case "fix-validator":
            refuse_no_issue(folder, name)
            to_validate, answers = findings_to_validate(
                case_file, settings.findings_to_validate
            )
        case "fact-checker":
            to_check = findings_to_check(case_file, settings.findings_to_check)
        case "planner" | "plan-reviewer":
            pull_request_issue = planning_issue(case_file, settings, issue)
        case _:
            reviewer = reviewer_named(name)
    return RoleRuns(
        reviewer=reviewer,
        role_name=name,
        runs=settings.runs,
        issue_body=issue_body,
        graders=read_role_graders(graders),
        acceptance_test_files=tuple(settings.acceptance_test_files),
        findings_to_check=to_check,
        issues=case_issues(case_file, settings.issues),
        findings_to_validate=to_validate,
        answers=answers,
        blueprint=settings.blueprint,
        pull_request_issue=pull_request_issue,
        pull_requests=case_pull_requests(case_file, settings.pull_requests),
    )


def refuse_no_issue(folder: Path, name: RoleName) -> None:
    """Refuses an eval case for the role `name` that has no issue.md (TR-47)."""
    if not (folder / ISSUE_FILE).is_file():
        message = (
            f"{folder / CASE_FILE} has the role {name}, and the eval case has no"
            f" {ISSUE_FILE}. A run starts the {name} with the run's issue."
        )
        raise EvalCaseError(message)


def refuse_keys_not_for(folder: Path, settings: RoleSettings) -> None:
    """Refuses each key the eval case's `role` sets for an input a run doesn't give
    the role (TR-47)."""
    taken = {*ROLE_RUN_KEYS, *ROLE_INPUTS[settings.name]}
    set_keys = settings.model_fields_set - taken
    if given := [k for k in RoleSettings.model_fields if k in set_keys]:
        message = (
            f"{folder / CASE_FILE} has {given[0]} for the role {settings.name}, and a"
            " run doesn't give that role that input."
        )
        raise EvalCaseError(message)


def refuse_files_without(folder: Path, kind: RunKind, paths: tuple[Path, ...]) -> None:
    """Refuses the files of a kind of run the eval case's `case.yaml` doesn't give it,
    since they'd never be used."""
    for path in paths:
        if path.exists():
            message = (
                f"{path} is for {kind} runs, and {folder / CASE_FILE} has no {kind}."
            )
            raise EvalCaseError(message)
