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
    CasePlan,
    CasePullRequest,
    EarlierFinding,
    EarlierFindingSettings,
    FindingToCheckSettings,
    ReviewerName,
    case_issues,
    case_pull_requests,
    earlier_findings,
    findings_to_check,
    reviewer_named,
)

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.issue_details import IssueDetails
    from software_factory.github.pull_request_details import PullRequestDetails
    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.reviewers import Reviewer
    from software_factory.roles.planner import Plan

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
RoleName = Literal[ReviewerName, "fact-checker", "planner", "plan-reviewer"]
FACT_CHECKER_NAME: Final = "fact-checker"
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
    earlier_findings: list[EarlierFindingSettings] = []
    acceptance_test_files: list[str] = []
    findings_to_check: list[FindingToCheckSettings] = []
    issues: list[CaseIssue] = []
    pull_requests: list[CasePullRequest] = []
    # CasePlan, not Plan, since pydantic needs the field's class at run time to build
    # this model, and Plan is imported here only for type checking.
    plan: CasePlan | None = None
    spec_diff: str = ""


# The keys of `role` that set an input a run gives the role, for each role (TR-47).
REVIEWER_INPUTS = ("earlier_findings", "acceptance_test_files")
PLANNING_INPUTS = ("acceptance_test_files", "issues", "pull_requests")
ROLE_INPUTS: dict[RoleName, tuple[str, ...]] = {
    "quality-reviewer": REVIEWER_INPUTS,
    "doc-reviewer": REVIEWER_INPUTS,
    "fact-checker": ("acceptance_test_files", "findings_to_check", "issues"),
    "planner": PLANNING_INPUTS,
    "plan-reviewer": (*PLANNING_INPUTS, "plan", "spec_diff"),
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
    # The body of the issue the work is for, or None when it has none.
    issue_body: str | None
    graders: tuple[RoleGrader, ...]
    # The reviewer's own findings from the run's earlier rounds. Empty for any other
    # role.
    earlier_findings: tuple[EarlierFinding, ...]
    # Paths in the eval case's repo.
    acceptance_test_files: tuple[str, ...]
    # The round's findings the fact checker checks. Empty for any other role.
    findings_to_check: tuple[NumberedFinding, ...]
    # What the issue tool and the PR tool hand back (TD-61).
    issues: tuple[IssueDetails, ...]
    pull_requests: tuple[PullRequestDetails, ...]
    # The plan the plan reviewer reviews, and the planner's edits to the specs as a
    # diff. None and empty for any other role.
    plan: Plan | None
    spec_diff: str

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
    issue_body = issue.read_text(encoding="utf-8") if issue.is_file() else None
    refuse_planning_role_without_its_start(folder, settings, issue_body)
    reviewer = None
    earlier: tuple[EarlierFinding, ...] = ()
    to_check: tuple[NumberedFinding, ...] = ()
    match name:
        case "quality-reviewer" | "doc-reviewer":
            reviewer = reviewer_named(name)
            earlier = earlier_findings(
                case_file, name, reviewer, settings.earlier_findings
            )
        case "fact-checker":
            to_check = findings_to_check(case_file, settings.findings_to_check)
    return RoleRuns(
        reviewer=reviewer,
        role_name=name,
        runs=settings.runs,
        issue_body=issue_body,
        graders=read_role_graders(graders),
        earlier_findings=earlier,
        acceptance_test_files=tuple(settings.acceptance_test_files),
        findings_to_check=to_check,
        issues=case_issues(case_file, settings.issues),
        pull_requests=case_pull_requests(case_file, settings.pull_requests),
        plan=settings.plan,
        spec_diff=settings.spec_diff,
    )


def refuse_keys_not_for(folder: Path, settings: RoleSettings) -> None:
    """Refuses each key the eval case's `role` sets for an input a run doesn't give
    the role (TR-47)."""
    taken = (*ROLE_RUN_KEYS, *ROLE_INPUTS[settings.name])
    set_keys = settings.model_fields_set
    if given := [k for k in RoleSettings.model_fields if k in set_keys - set(taken)]:
        message = (
            f"{folder / CASE_FILE} has {given[0]} for the role {settings.name}, and a"
            " run doesn't give that role that input."
        )
        raise EvalCaseError(message)


def refuse_planning_role_without_its_start(
    folder: Path, settings: RoleSettings, issue_body: str | None
) -> None:
    """Refuses an eval case of the planner or the plan reviewer that lacks an input a
    run always starts the role with (TR-47)."""
    if settings.name not in (PLANNER_NAME, PLAN_REVIEWER_NAME):
        return
    if issue_body is None:
        message = (
            f"{folder} has no {ISSUE_FILE}, and a run starts the {settings.name} with"
            " its issue's body."
        )
        raise EvalCaseError(message)
    if settings.name == PLAN_REVIEWER_NAME and settings.plan is None:
        message = (
            f"{folder / CASE_FILE} has no plan for the role {settings.name}, and a run"
            " starts that role on a plan."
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
