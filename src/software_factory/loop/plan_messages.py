"""The messages the planning phase gives the planner and the plan reviewer.

Each one holds what the role's prompt says that message holds.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.loop.contract import listed
from software_factory.loop.messages import ReviewedWork, work_text
from software_factory.loop.plan_comment import decisions_text, fenced_diff

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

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


def concerns_message(concerns: Sequence[NumberedConcern]) -> str:
    """The message that gives the planner a review's concerns (FR-144)."""
    concerns_text = "\n\n".join(concern_text(concern) for concern in concerns)
    return (
        "The plan reviewer reviewed your plan. Here are its concerns. Take or decline"
        " each one, and give a reason for each one you decline, other than a minor"
        " point. Then hand back your whole plan as it stands.\n\n"
        f"<concerns>\n{concerns_text}\n</concerns>\n"
    )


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
    concerns: Sequence[NumberedConcern],
    answers: Mapping[str, PlanAnswer],
) -> str:
    """The message that resumes the plan reviewer for its second review (FR-145).

    `answers` holds the planner's answer to each concern, by the concern's ID.
    """
    answers_text = "\n\n".join(
        answer_text(concern, answers[concern.concern_id]) for concern in concerns
    )
    return (
        "The planner answered your concerns. Here is the plan as it stands after its"
        " answers, and its answer to each concern. Review the plan a second time, and"
        " give your verdict.\n\n"
        f"<plan>\n{plan_text(plan, spec_diff)}\n</plan>\n\n"
        f"<answers>\n{answers_text}\n</answers>\n"
    )


def answer_text(numbered: NumberedConcern, answer: PlanAnswer) -> str:
    taken = "taken" if answer.taken else "declined"
    parts = [
        f"### {numbered.concern_id}, {taken} by the planner",
        f"**Concern:** {numbered.concern.concern}",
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
