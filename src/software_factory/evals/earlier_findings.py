"""Turning the earlier findings an eval case's `case.yaml` sets into the findings a run
gives a reviewer (TR-47)."""

from typing import TYPE_CHECKING

from software_factory.loop.findings import (
    doc_reviewer_findings,
    quality_reviewer_findings,
)
from software_factory.roles.doc_reviewer import (
    DocFinding,
    DocQuestion,
    DocReviewerResult,
    DocToCheck,
)
from software_factory.roles.quality_reviewer import Finding, QualityReviewerResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from pydantic import JsonValue

    from software_factory.evals.case import RoleName
    from software_factory.github.pull_request import ReviewerFinding


# Each finding goes through the same function a run turns the role's result with, so
# the role gets it in the form a run gives it (TR-47).


def quality_reviewer_finding(fields: dict[str, JsonValue]) -> ReviewerFinding:
    finding = Finding.model_validate(fields)
    [shared] = quality_reviewer_findings(
        QualityReviewerResult(status="done", reason="", findings=[finding], dropped=[])
    )
    return shared


def doc_reviewer_finding(fields: dict[str, JsonValue]) -> ReviewerFinding:
    findings: list[DocFinding] = []
    to_check: list[DocToCheck] = []
    questions: list[DocQuestion] = []
    # The doc reviewer's result has a list for each kind of finding, and only a
    # DocToCheck has the label V1, and only a DocQuestion the label V2.
    match fields.get("label"):
        case "V1":
            to_check.append(DocToCheck.model_validate(fields))
        case "V2":
            questions.append(DocQuestion.model_validate(fields))
        case _:
            findings.append(DocFinding.model_validate(fields))
    [shared] = doc_reviewer_findings(
        DocReviewerResult(
            status="done",
            reason="",
            findings=findings,
            to_check=to_check,
            questions=questions,
            dropped=[],
        )
    )
    return shared


# Each raises ValidationError when the fields aren't a finding in that role's result
# schema.
REVIEWER_FINDING: dict[RoleName, Callable[[dict[str, JsonValue]], ReviewerFinding]] = {
    "quality-reviewer": quality_reviewer_finding,
    "doc-reviewer": doc_reviewer_finding,
}
