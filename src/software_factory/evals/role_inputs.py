"""The findings, answers and issues an eval case's `case.yaml` sets for a role run,
checked against what a run could give the role (TR-47)."""

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from software_factory.evals.errors import EvalCaseError
from software_factory.evals.reviewer_findings import REVIEWER_FINDING
from software_factory.github.issue_details import IssueDetails
from software_factory.github.review_findings import NumberedFinding
from software_factory.loop.messages import FindingAnswers
from software_factory.loop.reviewers import REVIEWERS, Reviewer

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.github.review_findings import ReviewerFinding

# A reviewer's name as an eval case's `case.yaml` writes it.
ReviewerName = Literal["quality-reviewer", "doc-reviewer"]
# The label of the findings to check a run gives the fact checker (FR-110).
FACT_LABEL = "V1"


class CaseFindingSettings(BaseModel):
    # Its other keys are the finding's fields, which only the reviewer's result schema
    # can check, so they're checked once the reviewer is known.
    model_config = ConfigDict(extra="allow", strict=True, frozen=True)

    # As a run numbers its findings (TD-12).
    finding_id: str = Field(alias="id", pattern=r"^R[1-9][0-9]*-[1-9][0-9]*$")


class ReviewersFindingSettings(CaseFindingSettings):
    # The reviewer whose result schema the finding's fields are in.
    reviewer: ReviewerName


class FindingToCheckSettings(ReviewersFindingSettings):
    pass


class FindingToValidateSettings(ReviewersFindingSettings):
    # The implementer's reason, for a finding it declined. It fixed each other one.
    declined: str | None = Field(default=None, min_length=1)


class CaseIssue(IssueDetails):
    model_config = ConfigDict(extra="forbid")


def refuse_repeated_ids(case_file: Path, ids: Sequence[str], kind: str) -> None:
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        message = f"{case_file} has more than one {kind} with the ID {repeated[0]}."
        raise EvalCaseError(message)


def findings_to_check(
    case_file: Path, settings: Sequence[FindingToCheckSettings]
) -> tuple[NumberedFinding, ...]:
    if not settings:
        message = (
            f"{case_file} has no findings_to_check for the fact checker, and a"
            " run starts it only on findings to check (FR-110)."
        )
        raise EvalCaseError(message)
    ids = [s.finding_id for s in settings]
    refuse_repeated_ids(case_file, ids, "finding to check")
    if len(rounds := rounds_of(ids)) > 1:
        message = (
            f"{case_file} has findings to check from rounds {rounds[0]} and"
            f" {rounds[1]}. A run gives the fact checker one round's findings to check"
            " (FR-110)."
        )
        raise EvalCaseError(message)
    found = [finding_to_check(case_file, s) for s in settings]
    # Meets TR-47: the fact checker gets them in ID order, as a round numbers them,
    # whatever order the case lists them in.
    return tuple(sorted(found, key=lambda n: id_order(n.finding_id)))


def rounds_of(ids: Sequence[str]) -> list[int]:
    return sorted({id_order(i)[0] for i in ids})


def reviewers_finding(
    case_file: Path, settings: ReviewersFindingSettings, kind: str
) -> ReviewerFinding:
    """The finding whose fields `settings` holds. `kind` is what the eval case lists
    it as, such as `finding to check`."""
    reviewer = reviewer_named(settings.reviewer)
    try:
        return REVIEWER_FINDING[settings.reviewer](settings.model_extra or {})
    except ValidationError as error:
        message = (
            f"{case_file} has the {kind} {settings.finding_id}, which isn't a finding"
            f" in the {reviewer.name}'s result schema: {error}"
        )
        raise EvalCaseError(message) from error


def finding_to_check(
    case_file: Path, settings: FindingToCheckSettings
) -> NumberedFinding:
    finding = reviewers_finding(case_file, settings, "finding to check")
    if (finding.label, finding.mark) != (FACT_LABEL, "to_check"):
        message = (
            f"{case_file} has the finding to check {settings.finding_id}, with"
            f" the label {finding.label} and the mark {finding.mark}. A run gives the"
            f" fact checker only findings marked to_check with the label {FACT_LABEL}"
            " (FR-110)."
        )
        raise EvalCaseError(message)
    return NumberedFinding(settings.finding_id, finding)


def findings_to_validate(
    case_file: Path, settings: Sequence[FindingToValidateSettings]
) -> tuple[tuple[NumberedFinding, ...], FindingAnswers]:
    """The findings whose answers the fix validator checks, and the implementer's
    answers to them."""
    if not settings:
        message = (
            f"{case_file} has no findings_to_validate for the fix validator, and a"
            " run starts it only on the answers to a round's important findings."
        )
        raise EvalCaseError(message)
    ids = [s.finding_id for s in settings]
    refuse_repeated_ids(case_file, ids, "finding to validate")
    if len(rounds := rounds_of(ids)) > 1:
        message = (
            f"{case_file} has findings to validate from rounds {rounds[0]} and"
            f" {rounds[1]}. A run gives the fix validator the answers to one round's"
            " important findings."
        )
        raise EvalCaseError(message)
    found = [finding_to_validate(case_file, s) for s in settings]
    declined = {s.finding_id: s.declined for s in settings if s.declined is not None}
    # Meets TR-47: the fix validator gets them in ID order, as a round numbers them,
    # whatever order the case lists them in.
    return (
        tuple(sorted(found, key=lambda n: id_order(n.finding_id))),
        FindingAnswers(declined=declined),
    )


def finding_to_validate(
    case_file: Path, settings: FindingToValidateSettings
) -> NumberedFinding:
    finding = reviewers_finding(case_file, settings, "finding to validate")
    if finding.mark != "important":
        message = (
            f"{case_file} has the finding to validate {settings.finding_id}, with the"
            f" mark {finding.mark}. A run gives the fix validator only the answers to"
            " important findings."
        )
        raise EvalCaseError(message)
    return NumberedFinding(settings.finding_id, finding)


def case_issues(
    case_file: Path, issues: Sequence[CaseIssue]
) -> tuple[IssueDetails, ...]:
    numbers = [i.number for i in issues]
    if repeated := sorted({n for n in numbers if numbers.count(n) > 1}):
        message = f"{case_file} has more than one issue with the number {repeated[0]}."
        raise EvalCaseError(message)
    return tuple(issues)


def id_order(finding_id: str) -> tuple[int, int]:
    """The finding's round and place, from an ID such as `R2-3` (TD-12)."""
    round_number, place = finding_id.removeprefix("R").split("-")
    return int(round_number), int(place)


def reviewer_named(name: ReviewerName) -> Reviewer:
    [reviewer] = [r for r in REVIEWERS if r.name.replace(" ", "-") == name]
    return reviewer
