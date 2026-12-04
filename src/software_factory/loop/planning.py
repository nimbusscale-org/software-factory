"""The planning phase: the planner writes a plan, the plan reviewer reviews it up to
twice, with the doc reviewer reviewing its edits to the specs next to each review,
and the planner answers each review that raises concerns or gives it findings."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.loop.plan_comment import DeclinedPoint
from software_factory.loop.plan_doc_review import PlanDocReviewer
from software_factory.loop.plan_messages import (
    ReviewPoints,
    check_abort_reason,
    check_failures_message,
    first_review_message,
    numbered,
    planner_message,
    review_points_message,
    second_review_message,
)
from software_factory.loop.plan_review_copy import (
    plan_review_copy,
    write_planner_tests,
)
from software_factory.loop.planner_copy import planner_copy
from software_factory.loop.planner_test_files import check_test_files, spec_diff
from software_factory.loop.planning_list import add_planning_entry
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.planner import PLANNER, planner
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from collections.abc import Coroutine
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.working_copy import Remote
    from software_factory.github.issue import Issue
    from software_factory.loop.acceptance import AcceptanceTests
    from software_factory.loop.planner_copy import PlannerCopy
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.plan_reviewer import PlanReviewerResult
    from software_factory.roles.planner import Plan, PlanAnswer, PlannerResult
    from software_factory.roles.run import RoleOutcome, RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool


@dataclass(frozen=True)
class PlanningContext:
    issue: Issue
    remote: Remote
    # The issue's acceptance test files, or None when it has none.
    acceptance: AcceptanceTests | None
    settings: Settings
    runner: RoleRunner
    role_users: RoleUsers
    issue_tool: WorkflowTool
    pull_request_tool: WorkflowTool
    # A folder the planner's copy goes in, in a folder of its own.
    home: Path
    # The run folder's list of the planner's and the plan reviewer's results.
    planning_list: Path | None = None


@dataclass(frozen=True)
class PlannerQuestions:
    """Meets FR-132."""

    questions: list[str]


@dataclass(frozen=True)
class SettledPlan:
    """Meets FR-148."""

    plan: Plan
    # The text of each of the plan's acceptance test files, by its path from the
    # repo's root.
    test_files: dict[str, str]
    # The planner's edits to the files on the default branch, such as the specs, as a
    # diff.
    spec_diff: str
    declined: list[DeclinedPoint]
    # Each of `test_files` whose owner can run it in the planner's copy.
    executable: frozenset[str]


@dataclass(frozen=True)
class UnsettledPlan:
    """A plan the plan reviewer didn't pass in its second review."""

    plan: Plan
    test_files: dict[str, str]
    spec_diff: str
    declined: list[DeclinedPoint]
    # The plan reviewer's reason.
    reason: str


type PlanningOutcome = PlannerQuestions | SettledPlan | UnsettledPlan


@dataclass(frozen=True)
class Planned:
    """One of the planner's plans, once its acceptance test files pass the check."""

    plan: Plan
    test_files: dict[str, str]
    # The planner's answer to each point it was given, by the point's ID.
    answers: dict[str, PlanAnswer]
    # Each of `test_files` whose owner can run it in the planner's copy.
    executable: frozenset[str]


async def plan_issue(context: PlanningContext) -> PlanningOutcome:
    """Runs the planning phase's jobs on the issue, and hands back how it ended.

    Raises RoleFailedError when a job aborts.
    """
    acceptance_files = () if context.acceptance is None else context.acceptance.files
    planner_role = replace(
        planner(context.issue_tool, context.pull_request_tool, acceptance_files),
        turn_cap=context.settings.turn_caps.planner,
    )
    path = context.home / "planner" / "copy"
    users = context.role_users
    async with planner_copy(
        context.remote, path, users.planner, context.acceptance
    ) as copy:
        session = PlannerSession(
            context.runner, planner_role, copy, context.planning_list
        )
        planned = await session.planned(
            planner_message(context.issue.body, acceptance_files)
        )
        if isinstance(planned, PlannerQuestions):
            return planned
        async with plan_review_copy(
            context.remote, context.acceptance, users.plan_reviewer
        ) as review_path:
            reviewer = PlanReviewer(context, review_path)
            doc_reviewer = PlanDocReviewer(context, copy)
            return await reviewed(session, reviewer, doc_reviewer, planned)


async def reviewed(
    session: PlannerSession,
    reviewer: PlanReviewer,
    doc_reviewer: PlanDocReviewer,
    planned: Planned,
) -> PlanningOutcome:
    """Has the plan reviewer review the plan, with the doc reviewer reviewing its
    edits next to each review (FR-158), and the planner answer each review that
    raises concerns or gives it findings. A second review follows only when the
    planner answers the first review with a plan."""
    diff = await spec_diff(session.copy)
    first, findings = await together(
        reviewer.first_review(planned, diff), doc_reviewer.first_review()
    )
    points = ReviewPoints(numbered(1, first.concerns), findings)
    # Meets FR-342-1.
    if not points.points():
        return SettledPlan(
            planned.plan, planned.test_files, diff, [], planned.executable
        )
    answered = await session.planned(review_points_message(points))
    if isinstance(answered, PlannerQuestions):
        return answered
    declined = declined_points(points, answered.answers)
    diff = await spec_diff(session.copy)
    # Meets FR-145.
    second, later_findings = await together(
        reviewer.second_review(answered, diff, points),
        doc_reviewer.second_review(answered.answers),
    )
    if second.verdict is None:
        message = f"The {PLAN_REVIEWER} gave no verdict in its second review."
        raise RoleFailedError(message)
    if second.verdict == "to_owner":
        reason = second.to_owner_reason or ""
        # Meets FR-147.
        return UnsettledPlan(answered.plan, answered.test_files, diff, declined, reason)
    # The planner answers the second review's concerns and findings, with no third
    # review (FR-148).
    later = ReviewPoints(numbered(2, second.concerns), later_findings)
    if later.points():
        answered = await session.planned(review_points_message(later))
        if isinstance(answered, PlannerQuestions):
            return answered
        declined += declined_points(later, answered.answers)
        diff = await spec_diff(session.copy)
    # Meets FR-148.
    return SettledPlan(
        answered.plan, answered.test_files, diff, declined, answered.executable
    )


async def together[FirstT, SecondT](
    first: Coroutine[object, object, FirstT],
    second: Coroutine[object, object, SecondT],
) -> tuple[FirstT, SecondT]:
    """Runs `first` and `second` at the same time, and hands back what each hands
    back. When one raises, the other is cancelled, and the error of the one that
    raised is raised."""
    try:
        async with asyncio.TaskGroup() as group:
            first_task = group.create_task(first)
            second_task = group.create_task(second)
    except ExceptionGroup as group_error:
        # When both raise, the first one's error is enough to end the job.
        error = group_error.exceptions[0]
    else:
        return first_task.result(), second_task.result()
    # Raised outside the except block, since a raise in it needs a `from`, which would
    # replace the error's own cause.
    raise error


def declined_points(
    points: ReviewPoints, answers: dict[str, PlanAnswer]
) -> list[DeclinedPoint]:
    """Each concern and finding the planner declined, with its reason.

    Raises RoleFailedError when the planner didn't answer each one (FR-144, FR-148).
    """
    given = points.points()
    missing = [p.point_id for p in given if p.point_id not in answers]
    if missing:
        message = (
            "The planner didn't answer each of the plan reviewer's concerns and the"
            f" doc reviewer's findings. It left out {', '.join(missing)}."
        )
        raise RoleFailedError(message)
    return [
        DeclinedPoint(p.text, answers[p.point_id].reason)
        for p in given
        if not answers[p.point_id].taken
    ]


@dataclass
class PlannerSession:
    """The planner's one session for the planning phase (TD-67)."""

    runner: RoleRunner
    role: RoleDefinition[PlannerResult]
    copy: PlannerCopy
    planning_list: Path | None
    outcome: RoleOutcome[PlannerResult] | None = None

    async def planned(self, message: str) -> Planned | PlannerQuestions:
        """The planner's answer to `message`, once its acceptance test files pass the
        workflow's check (FR-137).

        Raises RoleFailedError when they still fail it after one chance to fix them
        (FR-139).
        """
        result = await self.answer(message)
        plan = result.plan
        if plan is None:
            return questions(result)
        # The ones the planner gives in its result after a failed check replace them.
        answers = {answer.point_id: answer for answer in result.answers}
        checked = await check_test_files(self.copy, plan.test_files)
        if checked.failures:
            # Meets FR-138.
            result = await self.answer(check_failures_message(checked.failures))
            plan = result.plan
            if plan is None:
                return questions(result)
            answers |= {answer.point_id: answer for answer in result.answers}
            checked = await check_test_files(self.copy, plan.test_files)
            if checked.failures:
                # Meets FR-139.
                raise RoleFailedError(check_abort_reason(checked.failures))
        return Planned(plan, checked.texts, answers, checked.executable)

    async def answer(self, message: str) -> PlannerResult:
        copy = self.copy
        if self.outcome is None:
            self.outcome = await self.runner.start(
                self.role, message, copy.path, copy.user
            )
        else:
            self.outcome = await self.runner.resume(
                self.outcome, self.role, message, copy.path
            )
        result = self.outcome.result
        # Meets FR-155.
        add_planning_entry(self.planning_list, PLANNER, result, {})
        return result


def questions(result: PlannerResult) -> PlannerQuestions:
    """The questions of a result with no plan."""
    return PlannerQuestions(list(result.questions))


@dataclass
class PlanReviewer:
    """The plan reviewer's session, and its copy, which holds the planner's acceptance
    test files (TR-56)."""

    context: PlanningContext
    path: Path
    outcome: RoleOutcome[PlanReviewerResult] | None = None
    # The planner's acceptance test files the copy holds.
    written: set[str] = field(default_factory=set)

    async def first_review(self, planned: Planned, diff: str) -> PlanReviewerResult:
        context = self.context
        await self.write_tests(planned)
        owners = () if context.acceptance is None else context.acceptance.files
        message = first_review_message(
            context.issue.body, [*owners, *planned.test_files], planned.plan, diff
        )
        self.outcome = await context.runner.start(
            self.role(), message, self.path, context.role_users.plan_reviewer
        )
        return self.kept(1, self.outcome.result)

    async def second_review(
        self, answered: Planned, diff: str, points: ReviewPoints
    ) -> PlanReviewerResult:
        """Reviews the plan the planner answered the first review's `points` with."""
        if self.outcome is None:
            message = "The second review of a plan resumes the first one's session."
            raise ValueError(message)
        await self.write_tests(answered)
        message = second_review_message(answered.plan, diff, points, answered.answers)
        # Meets TD-68.
        self.outcome = await self.context.runner.resume(
            self.outcome, self.role(), message, self.path
        )
        return self.kept(2, self.outcome.result)

    def kept(self, review: int, result: PlanReviewerResult) -> PlanReviewerResult:
        """Hands back `result`, the plan reviewer's result from its `review`th review,
        once the run folder keeps it (FR-155)."""
        concern_ids = {
            concern.concern_id: f"/concerns/{place}"
            for place, concern in enumerate(numbered(review, result.concerns))
        }
        add_planning_entry(
            self.context.planning_list, PLAN_REVIEWER, result, concern_ids
        )
        return result

    def role(self) -> RoleDefinition[PlanReviewerResult]:
        context = self.context
        return replace(
            plan_reviewer(context.issue_tool, context.pull_request_tool),
            turn_cap=context.settings.turn_caps.plan_reviewer,
        )

    async def write_tests(self, planned: Planned) -> None:
        files = set(planned.test_files)
        user = self.context.role_users.plan_reviewer
        await write_planner_tests(
            self.path, user, planned.test_files, self.written - files
        )
        self.written = files
