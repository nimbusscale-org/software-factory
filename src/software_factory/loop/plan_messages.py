"""The messages the planning phase gives the planner and the plan reviewer.

Each one holds what the role's prompt says that message holds.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.github.review_findings import where
from software_factory.loop.contract import listed
from software_factory.loop.messages import ReviewedWork, finding_text, work_text
from software_factory.loop.plan_comment import decisions_text, fenced_diff

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from software_factory.github.review_findings import NumberedFinding
    from software_factory.loop.planner_test_files import FailedTestFile
    from software_factory.roles.plan_reviewer import Concern
    from software_factory.roles.planner import Plan, PlanAnswer


@dataclass(frozen=True)
class NumberedConcern:
    # Such as `C1-2`, for the second concern of the plan reviewer's first review.
    concern_id: str
    concern: Concern


def numbered(review: int, concerns: Sequence[Concern]) -> list[NumberedConcern]:
    return [
        NumberedConcern(f"C{review}-{place}", concern)
        for place, concern in enumerate(concerns, start=1)
    ]


def planner_message(issue_body: str, acceptance_files: Sequence[str]) -> str:
    """The message that starts the planner: the issue's body, and the acceptance
    branch's files."""
    return work_text(ReviewedWork(issue_body, acceptance_files)) + "\n"


def check_failures_message(failures: Sequence[FailedTestFile]) -> str:
    """Meets FR-138."""
    return (
        "The workflow checked your acceptance test files, and these failed its"
        " check:\n\n"
        f"{failures_text(failures)}\n\n"
        "Fix each one, and hand back your plan again. This is your one chance to fix"
        " them. If one still fails the check, your job ends.\n"
    )


def check_abort_reason(failures: Sequence[FailedTestFile]) -> str:
    """Meets FR-139: why the planner's job aborts, naming each file."""
    files = listed([failure.file for failure in failures])
    return (
        "The planner's acceptance test files still failed the workflow's check after"
        f" the planner had a chance to fix them: {files}.\n\n{failures_text(failures)}"
    )


def failures_text(failures: Sequence[FailedTestFile]) -> str:
    return "\n".join(f"- `{failure.file}` {failure.found}" for failure in failures)


@dataclass(frozen=True)
class Point:
    """A concern or a finding the planner got."""

    point_id: str
    # What kind of point it is, as a line of a message names it, such as `Concern`.
    kind: str
    text: str


@dataclass(frozen=True)
class ReviewPoints:
    """A review's concerns, and the findings the planner gets from the doc reviewer's
    review next to it (FR-159)."""

    concerns: list[NumberedConcern]
    findings: list[NumberedFinding]

    def points(self) -> list[Point]:
        return [
            *(Point(c.concern_id, "Concern", c.concern.concern) for c in self.concerns),
            *(
                Point(
                    n.finding_id,
                    "The doc reviewer's finding",
                    f"{where(n.finding)}: {n.finding.problem}",
                )
                for n in self.findings
            ),
        ]


def review_points_message(points: ReviewPoints) -> str:
    """The message that gives the planner a review's concerns and the doc reviewer's
    findings (FR-144, FR-159)."""
    parts = []
    if points.concerns:
        concerns_text = "\n\n".join(concern_text(c) for c in points.concerns)
        parts.append(
            "The plan reviewer reviewed your plan. Here are its concerns.\n\n"
            f"<concerns>\n{concerns_text}\n</concerns>"
        )
    if points.findings:
        findings_text = "\n\n".join(finding_text(n, mark="") for n in points.findings)
        parts.append(
            "The doc reviewer reviewed your edits to the specs. Here are its"
            f" findings.\n\n<findings>\n{findings_text}\n</findings>"
        )
    parts.append(
        "Take or decline each one, and give a reason for each one you decline, other"
        " than a minor point or a nit. Then hand back your whole plan as it stands."
    )
    return "\n\n".join(parts) + "\n"


def concern_text(numbered: NumberedConcern) -> str:
    concern = numbered.concern
    minor = ", a minor point" if concern.minor else ""
    parts = [
        f"### {numbered.concern_id}{minor}",
        f"**Concern:** {concern.concern}",
        f"**Reasons:** {concern.reasons}",
    ]
    if concern.suggested_approach is not None:
        parts.append(f"**Suggested approach:** {concern.suggested_approach}")
    return "\n\n".join(parts)


def first_review_message(
    issue_body: str,
    acceptance_files: Sequence[str],
    plan: Plan,
    spec_diff: str,
) -> str:
    """The message that starts the plan reviewer on the plan (FR-141).

    `acceptance_files` holds the acceptance branch's files, and the planner's.
    """
    return (
        f"{work_text(ReviewedWork(issue_body, acceptance_files))}\n\n"
        f"The plan:\n\n<plan>\n{plan_text(plan, spec_diff)}\n</plan>\n"
    )


def second_review_message(
    plan: Plan,
    spec_diff: str,
    points: ReviewPoints,
    answers: Mapping[str, PlanAnswer],
) -> str:
    """The message that resumes the plan reviewer for its second review (FR-145).

    `answers` holds the planner's answer to each of the first review's `points`, by
    the point's ID.
    """
    answered = " and ".join(
        part
        for part, given in (
            ("your concerns", points.concerns),
            ("the doc reviewer's findings", points.findings),
        )
        if given
    )
    answers_text = "\n\n".join(
        answer_text(point, answers[point.point_id]) for point in points.points()
    )
    return (
        f"The planner answered {answered}. Here is the plan as it stands after its"
        " answers, and its answer to each one. Review the plan a second time, and"
        " give your verdict.\n\n"
        f"<plan>\n{plan_text(plan, spec_diff)}\n</plan>\n\n"
        f"<answers>\n{answers_text}\n</answers>\n"
    )


def answer_text(point: Point, answer: PlanAnswer) -> str:
    taken = "taken" if answer.taken else "declined"
    parts = [
        f"### {point.point_id}, {taken} by the planner",
        f"**{point.kind}:** {point.text}",
    ]
    if answer.reason.strip():
        parts.append(f"**The planner's reason:** {answer.reason}")
    return "\n\n".join(parts)


def plan_text(plan: Plan, spec_diff: str) -> str:
    files = "\n".join(f"- `{file}`" for file in plan.test_files) or "None."
    return "\n\n".join(
        [
            "## Approach",
            plan.approach,
            "## Decisions on open points",
            *decisions_text(plan),
            "## Edits to the specs",
            fenced_diff(spec_diff) if spec_diff.strip() else "None.",
            "## Acceptance test files the planner wrote",
            files,
        ]
    )
