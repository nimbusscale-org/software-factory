"""Turning the earlier findings an eval case's `case.yaml` sets into the findings a run
gives a reviewer (TR-47)."""

from typing import TYPE_CHECKING

from pydantic import ValidationError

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
    from software_factory.roles.definition import ResultModel


# Each finding goes through the same function a run turns the role's result with, so
# the role gets it in the form a run gives it (TR-47).


def quality_reviewer_finding(fields: dict[str, JsonValue]) -> ReviewerFinding:
    finding = Finding.model_validate(fields)
    [shared] = quality_reviewer_findings(
        QualityReviewerResult(status="done", reason="", findings=[finding], dropped=[])
    )
    return shared


# By the name of the DocReviewerResult list each kind of finding goes in.
DOC_REVIEWER_KINDS: dict[str, type[ResultModel]] = {
    "findings": DocFinding,
    "to_check": DocToCheck,
    "questions": DocQuestion,
}


def doc_reviewer_finding(fields: dict[str, JsonValue]) -> ReviewerFinding:
    errors: dict[str, ValidationError] = {}
    for kind, model in DOC_REVIEWER_KINDS.items():
        try:
            finding = model.model_validate(fields)
        except ValidationError as error:
            errors[kind] = error
            continue
        lists: dict[str, list[ResultModel]] = {k: [] for k in DOC_REVIEWER_KINDS}
        lists[kind].append(finding)
        [shared] = doc_reviewer_findings(
            DocReviewerResult.model_validate(
                {"status": "done", "reason": "", "dropped": []} | lists
            )
        )
        return shared
    # When no kind fits, the error is the one for the kind that usually has the label,
    # so it names the fields that kind lacks, not another kind's.
    likely = {"V1": "to_check", "V2": "questions"}.get(str(fields.get("label")))
    raise errors[likely or "findings"]


# Each raises ValidationError when the fields aren't a finding in that role's result
# schema.
REVIEWER_FINDING: dict[RoleName, Callable[[dict[str, JsonValue]], ReviewerFinding]] = {
    "quality-reviewer": quality_reviewer_finding,
    "doc-reviewer": doc_reviewer_finding,
}
