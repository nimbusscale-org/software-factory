"""The messages the planning loop gives the planner and the plan reviewer.

Each one holds what the role's prompt says that message holds.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.review_findings import MARK_NAMES, with_article
from software_factory.loop.messages import fenced
from software_factory.roles.plan_reviewer import PLAN_REVIEWER

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from software_factory.github.review_findings import Mark
    from software_factory.roles.plan_reviewer import PlanReviewerFinding
    from software_factory.roles.planner import FindingAnswer, PullRequestIssue


@dataclass(frozen=True)
class GivenFinding:
    """A finding the planner gets, or would get."""

    # Such as `P1-2`, for the second finding of the plan reviewer's first review.
    finding_id: str
    reviewer: str
    mark: Mark
    # The finding as the planner gets it, under its heading.
    text: str


def plan_review_findings(
    review: int, findings: Sequence[PlanReviewerFinding]
) -> list[GivenFinding]:
    """The findings of the plan reviewer's `review`th review, with their IDs."""
    return [
        GivenFinding(
            finding_id=f"P{review}-{place}",
            reviewer=PLAN_REVIEWER,
            mark=finding.mark,
            text=plan_review_finding_text(finding),
        )
        for place, finding in enumerate(findings, start=1)
    ]


def plan_review_finding_text(finding: PlanReviewerFinding) -> str:
    parts = [
        f"**Problem:** {finding.problem}",
        f"**Reasons:** {finding.reasons}",
    ]
    if finding.suggested_approach is not None:
        parts.append(f"**Suggested approach:** {finding.suggested_approach}")
    return "\n\n".join(parts)


def given_text(given: GivenFinding) -> str:
    return (
        f"### {given.finding_id}, {with_article(MARK_NAMES[given.mark])}\n\n"
        f"{given.text}"
    )


def planner_findings_message(given: Sequence[GivenFinding]) -> str:
    """The message that gives the planner a review's findings (FR-406-11)."""
    reviewers = list(dict.fromkeys(g.reviewer for g in given))
    parts = []
    for reviewer in reviewers:
        findings_text = "\n\n".join(
            given_text(g) for g in given if g.reviewer == reviewer
        )
        parts.append(
            f"The {reviewer} reviewed your changes. Here are its findings.\n\n"
            f"<findings>\n{findings_text}\n</findings>"
        )
    parts.append(
        "Take or decline each one, and give a reason for each important finding and"
        " each finding to check that you decline. Then hand back your result, with"
        " each decision as it stands."
    )
    return "\n\n".join(parts) + "\n"


def changes_text(diff: str) -> str:
    return f"<changes>\n{fenced(diff, 'diff')}\n</changes>"


def first_review_message(
    issue: PullRequestIssue | None, blueprint_path: str, diff: str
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
        f"The blueprint the PR changes is `{blueprint_path}`.\n\n"
        "The PR's changes since its head branch branched off its base branch, with the"
        f" planner's changes:\n\n{changes_text(diff)}\n"
    )


def second_review_message(
    diff: str, given: Sequence[GivenFinding], answers: Mapping[str, FindingAnswer]
) -> str:
    """The message that resumes the plan reviewer for its second review (TR-406-2).

    `answers` holds the planner's answer to each of the first review's findings in
    `given`, by the finding's ID.
    """
    answers_text = "\n\n".join(
        answer_text(finding, answers[finding.finding_id]) for finding in given
    )
    return (
        "The planner answered your findings. Here are the PR's changes as they stand"
        " after its answers, and its answer to each of your findings. Review the PR's"
        " changes a second time, and give your verdict.\n\n"
        f"{changes_text(diff)}\n\n"
        f"<answers>\n{answers_text}\n</answers>\n"
    )


def answer_text(given: GivenFinding, answer: FindingAnswer) -> str:
    taken = "taken" if answer.taken else "declined"
    parts = [f"### {given.finding_id}, {taken} by the planner", given.text]
    if answer.reason.strip():
        parts.append(f"**The planner's reason:** {answer.reason}")
    return "\n\n".join(parts)
