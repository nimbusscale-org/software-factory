"""The planning phase: the planner writes a plan, the plan reviewer reviews it up to
twice, and the planner answers each review that raises concerns."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.loop.plan_comment import DeclinedPoint
from software_factory.loop.plan_messages import (
    check_abort_reason,
    check_failures_message,
    concerns_message,
    first_review_message,
    numbered,
    planner_message,
    second_review_message,
)
from software_factory.loop.plan_review_copy import (
    plan_review_copy,
    write_planner_tests,
)
from software_factory.loop.planner_copy import planner_copy
from software_factory.loop.planner_test_files import check_test_files, spec_diff
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.planner import planner
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.working_copy import Remote
    from software_factory.github.issue import Issue
    from software_factory.loop.acceptance import AcceptanceTests
    from software_factory.loop.plan_messages import NumberedConcern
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
        session = PlannerSession(context.runner, planner_role, copy)
        planned = await session.planned(
            planner_message(context.issue.body, acceptance_files)
        )
        if isinstance(planned, PlannerQuestions):
            return planned
        async with plan_review_copy(
            context.remote, context.acceptance, users.plan_reviewer
        ) as review_path:
            reviewer = PlanReviewer(context, review_path)
            return await reviewed(session, reviewer, planned)


async def reviewed(
    session: PlannerSession, reviewer: PlanReviewer, planned: Planned
) -> PlanningOutcome:
    """Has the plan reviewer review the plan, and the planner answer each review
    that raises concerns. A first review with no concern ends the reviews, else a
    second review follows."""
    diff = await spec_diff(session.copy)
    first = await reviewer.first_review(planned, diff)
    concerns = numbered(1, first.concerns)
    # With no concern, the planner has nothing to answer, so there's nothing for a
    # second review to check.
    if not concerns:
        return SettledPlan(planned.plan, planned.test_files, diff, [])
    answered = await session.planned(concerns_message(concerns))
    if isinstance(answered, PlannerQuestions):
        return answered
    declined = declined_points(concerns, answered.answers)
    diff = await spec_diff(session.copy)
    # Meets FR-145.
    second = await reviewer.second_review(answered, diff, concerns)
    if second.verdict is None:
        message = f"The {PLAN_REVIEWER} gave no verdict in its second review."
        raise RoleFailedError(message)
    if second.verdict == "to_owner":
        reason = (second.to_owner_reason or "").strip()
        # The plan comment says why the plan is unsettled (FR-152), so it needs one.
        if not reason:
            message = (
                f"The {PLAN_REVIEWER} sent the plan to the owner, and gave no reason"
                " for it."
            )
            raise RoleFailedError(message)
        # Meets FR-147.
        return UnsettledPlan(answered.plan, answered.test_files, diff, declined, reason)
    # The planner answers the second review's concerns, with no third review (FR-148).
    later_concerns = numbered(2, second.concerns)
    if later_concerns:
        answered = await session.planned(concerns_message(later_concerns))
        if isinstance(answered, PlannerQuestions):
            return answered
        declined += declined_points(later_concerns, answered.answers)
        diff = await spec_diff(session.copy)
    # Meets FR-148.
    return SettledPlan(answered.plan, answered.test_files, diff, declined)


def declined_points(
    concerns: Sequence[NumberedConcern], answers: dict[str, PlanAnswer]
) -> list[DeclinedPoint]:
    """Each concern the planner declined, with its reason.

    Raises RoleFailedError when the planner didn't answer each one (FR-144, FR-148).
    """
    missing = [c.concern_id for c in concerns if c.concern_id not in answers]
    if missing:
        message = (
            "The planner didn't answer each of the plan reviewer's concerns. It left"
            f" out {', '.join(missing)}."
        )
        raise RoleFailedError(message)
    return [
        DeclinedPoint(c.concern.concern, answers[c.concern_id].reason)
        for c in concerns
        if not answers[c.concern_id].taken
    ]


@dataclass
class PlannerSession:
    """The planner's one session for the planning phase (TD-67)."""

    runner: RoleRunner
    role: RoleDefinition[PlannerResult]
    copy: PlannerCopy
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
        return Planned(plan, checked.texts, answers)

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
        return self.outcome.result


def questions(result: PlannerResult) -> PlannerQuestions:
    """The questions of a result with no plan.

    Raises RoleFailedError when it has none, since the run would then end with no
    questions for the owner (FR-133).
    """
    if not result.questions:
        message = "The planner handed back neither a plan nor questions."
        raise RoleFailedError(message)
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
        return self.outcome.result

    async def second_review(
        self, answered: Planned, diff: str, concerns: Sequence[NumberedConcern]
    ) -> PlanReviewerResult:
        """Reviews the plan the planner answered the first review's `concerns` with."""
        if self.outcome is None:
            message = "The second review of a plan resumes the first one's session."
            raise ValueError(message)
        await self.write_tests(answered)
        message = second_review_message(answered.plan, diff, concerns, answered.answers)
        # Meets TD-68.
        self.outcome = await self.context.runner.resume(
            self.outcome, self.role(), message, self.path
        )
        return self.outcome.result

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
