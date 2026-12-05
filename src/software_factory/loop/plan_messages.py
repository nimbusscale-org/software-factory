"""The messages the planning loop gives the planner and the plan reviewer, and the
findings it gives the planner."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.review_findings import (
    MARK_NAMES,
    NumberedFinding,
    with_article,
)
from software_factory.loop.messages import block_quote, fenced, finding_text
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.plan_reviewer import PLAN_REVIEWER

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from software_factory.github.review_findings import Mark, ReviewerFinding
    from software_factory.roles.plan_reviewer import PlanReviewerFinding
    from software_factory.roles.planner import FindingAnswer, PullRequestIssue


@dataclass(frozen=True)
class PlanFinding:
    # Such as `P1-2`, for the second finding of the plan reviewer's first review.
    finding_id: str
    finding: PlanReviewerFinding


def numbered(review: int, findings: Sequence[PlanReviewerFinding]) -> list[PlanFinding]:
    return [
        PlanFinding(f"P{review}-{place}", finding)
        for place, finding in enumerate(findings, start=1)
    ]


def doc_numbered(
    review: int, findings: Sequence[ReviewerFinding]
) -> list[NumberedFinding]:
    """The doc reviewer's findings of its `review`th review, numbered in the order of
    `findings`, such as `D1-2` for the second finding of its first review."""
    return [
        NumberedFinding(f"D{review}-{place}", finding)
        for place, finding in enumerate(findings, start=1)
    ]


@dataclass(frozen=True)
class GivenFinding:
    """A finding of the plan reviewer or the doc reviewer, with the text that
    `plan_findings_message` gives for it."""

    reviewer: str
    finding_id: str
    mark: Mark
    text: str


def plan_given(numbered: PlanFinding) -> GivenFinding:
    return GivenFinding(
        PLAN_REVIEWER,
        numbered.finding_id,
        numbered.finding.mark,
        plan_finding_text(numbered),
    )


def doc_given(numbered: NumberedFinding) -> GivenFinding:
    return GivenFinding(
        DOC_REVIEWER, numbered.finding_id, numbered.finding.mark, finding_text(numbered)
    )


def plan_finding_text(numbered: PlanFinding) -> str:
    """The finding as the planner gets it."""
    finding = numbered.finding
    parts = [
        f"### {numbered.finding_id}, {with_article(MARK_NAMES[finding.mark])}",
        f"**Problem:** {finding.problem}",
        f"**Reasons:** {finding.reasons}",
    ]
    if finding.suggested_approach is not None:
        parts.append(f"**Suggested approach:** {finding.suggested_approach}")
    return "\n\n".join(parts)


def plan_findings_message(given: Sequence[GivenFinding]) -> str:
    """The message that gives the planner the findings of a review by the plan
    reviewer and the doc reviewer (FR-406-11)."""
    findings_text = "\n\n".join(n.text for n in given)
    return (
        "The plan reviewer and the doc reviewer reviewed your changes. Here are their"
        " findings.\n\n"
        f"<findings>\n{findings_text}\n</findings>\n\n"
        "Take or decline each one, and give a reason for each important finding and"
        " each finding to check you decline. Then hand back your result, with each of"
        " your decisions as it stands.\n"
    )


def first_review_message(
    issue: PullRequestIssue | None, blueprint: str, diff: str
) -> str:
    """The message that starts the plan reviewer (TR-406-2).

    `diff` holds the PR's changes since its head branch branched off its base branch,
    with the planner's changes.
    """
    if issue is None:
        issue_text = "The PR names no issue that it closes or is part of."
    else:
        # Tags, not headings, since the issue's body has headings of its own.
        issue_text = (
            f"The PR's issue is issue #{issue.number}. Its body:\n\n"
            f"<issue>\n{issue.body.strip()}\n</issue>"
        )
    return (
        f"{issue_text}\n\n"
        f"The blueprint the PR changes is `{blueprint}`.\n\n"
        "The PR's changes since its head branch branched off its base branch, with the"
        f" planner's changes:\n\n{diff_text(diff)}\n"
    )


def second_review_message(
    diff: str, given: Sequence[PlanFinding], answers: Mapping[str, FindingAnswer]
) -> str:
    """The message that resumes the plan reviewer for its second review (TR-406-2).

    `given` holds the plan reviewer's own findings that the planner got from the first
    review, and `answers` the planner's answer to each of them, by its ID.
    """
    if not given:
        # The plan reviewer gets the planner's answers to its own findings only
        # (TR-406-2).
        return (
            "You reported no finding in your first review, and the planner answered"
            " the doc reviewer's findings. Here are the PR's changes as they stand"
            " after its answers. Review the PR's changes a second time, and give your"
            f" verdict.\n\n{diff_text(diff)}\n"
        )
    answers_text = "\n\n".join(answer_text(n, answers[n.finding_id]) for n in given)
    return (
        "The planner answered your findings. Here are the PR's changes as they stand"
        " after its answers, and its answer to each of your findings. Review the PR's"
        " changes a second time, and give your verdict.\n\n"
        f"{diff_text(diff)}\n\n"
        f"<answers>\n{answers_text}\n</answers>\n"
    )


def answer_text(numbered: PlanFinding, answer: FindingAnswer) -> str:
    taken = "Taken" if answer.taken else "Declined"
    text = f"{plan_finding_text(numbered)}\n\n**The planner's answer:** {taken}."
    if answer.reason.strip():
        text += f"\n\n**The planner's reason:**\n\n{block_quote(answer.reason)}"
    return text


def diff_text(diff: str) -> str:
    return f"<diff>\n{fenced(diff)}\n</diff>"
