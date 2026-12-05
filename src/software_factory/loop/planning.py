"""The planning loop: the planner finishes a draft blueprint, the plan reviewer reviews
the PR's changes up to twice, and the planner answers the findings it gets."""

from collections import Counter
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.loop.plan_messages import (
    first_review_message,
    plan_review_findings,
    planner_findings_message,
    second_review_message,
)
from software_factory.loop.plan_review_copy import (
    plan_review_copy,
    show_planner_changes,
)
from software_factory.loop.planner_copy import (
    PullRequestBranches,
    changes_diff,
    planner_changes,
    planner_copy,
)
from software_factory.loop.planning_list import add_planning_entry
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.planner import PLANNER, planner, planner_message
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.working_copy import Remote
    from software_factory.loop.plan_messages import GivenFinding
    from software_factory.loop.planner_copy import PlannerCopy
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.plan_reviewer import PlanReviewerResult
    from software_factory.roles.planner import (
        BlueprintDecision,
        FindingAnswer,
        PlannerResult,
        PullRequestIssue,
    )
    from software_factory.roles.run import RoleOutcome, RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool


@dataclass(frozen=True)
class PlanningContext:
    remote: Remote
    # The PR's branches.
    head_branch: str
    base_branch: str
    # The blueprint's path from the repo's root.
    blueprint: str
    # None when the PR names no issue that it closes or is part of (TD-406-5).
    issue: PullRequestIssue | None
    settings: Settings
    runner: RoleRunner
    role_users: RoleUsers
    issue_tool: WorkflowTool
    pull_request_tool: WorkflowTool
    # A folder the planner's copy goes in, in a folder of its own.
    home: Path
    # The run folder's list of the planner's and the plan reviewer's results, or None
    # to keep no list.
    planning_list: Path | None = None


@dataclass(frozen=True)
class DeclinedFinding:
    """Meets FR-406-22."""

    reviewer: str
    finding_id: str
    # The finding as the planner got it.
    text: str
    reason: str


@dataclass(frozen=True)
class NotGivenFinding:
    """Meets FR-406-34."""

    reviewer: str
    text: str


@dataclass(frozen=True)
class PlanningRecord:
    # From the planner's last `finished` result, or empty when it gave none
    # (FR-406-33).
    decisions: list[BlueprintDecision]
    declined: list[DeclinedFinding]
    not_given: list[NotGivenFinding]


@dataclass(frozen=True)
class BlueprintReady(PlanningRecord):
    """Meets FR-406-16 and FR-406-17."""


@dataclass(frozen=True)
class PlannerQuestions(PlanningRecord):
    """Meets FR-406-6."""

    questions: list[str]


@dataclass(frozen=True)
class BlueprintNotPassed(PlanningRecord):
    """Meets FR-406-15."""

    # The plan reviewer's `to_owner_reason`.
    reason: str


type PlanningOutcome = BlueprintReady | PlannerQuestions | BlueprintNotPassed


async def plan_blueprint(context: PlanningContext) -> PlanningOutcome:
    """Runs the planning loop's jobs on the PR's draft blueprint, and hands back how it
    ended.

    Raises RoleFailedError when a job aborts.
    """
    users = context.role_users
    async with planner_copy(
        context.remote,
        PullRequestBranches(head=context.head_branch, base=context.base_branch),
        context.home / "planner" / "copy",
        users.planner,
    ) as copy:
        session = PlannerSession(context, copy)
        result = await session.answer(planner_message(context.blueprint, context.issue))
        if result.status == "questions":
            return session.questions(result)
        async with plan_review_copy(users.plan_reviewer) as review_path:
            reviewer = PlanReviewer(context, copy, review_path)
            return await reviewed(session, reviewer)


async def reviewed(session: PlannerSession, reviewer: PlanReviewer) -> PlanningOutcome:
    """Has the plan reviewer review the PR's changes, and the planner answer each review
    with findings. A second review follows only when the planner answers the first."""
    first = plan_review_findings(1, (await reviewer.first_review()).findings)
    # Meets FR-406-16.
    if not first:
        return session.ended()
    result = await session.answered(first)
    if result.status == "questions":
        return session.questions(result)
    # Meets FR-406-13.
    second_result = await reviewer.second_review(first, result.answers)
    second = plan_review_findings(2, second_result.findings)
    if second_result.verdict == "to_owner":
        # Meets FR-406-15. The planner doesn't get this review's findings (FR-406-11).
        not_given = [NotGivenFinding(g.reviewer, g.text) for g in second]
        return BlueprintNotPassed(
            decisions=session.decisions,
            declined=session.declined,
            not_given=not_given,
            reason=second_result.to_owner_reason or "",
        )
    # The planner answers the second review's findings, with no third review
    # (FR-406-17).
    if second:
        result = await session.answered(second)
        if result.status == "questions":
            return session.questions(result)
    return session.ended()


@dataclass
class PlannerSession:
    """The planner's one session for the planning loop (TD-406-3)."""

    context: PlanningContext
    copy: PlannerCopy
    outcome: RoleOutcome[PlannerResult] | None = None
    decisions: list[BlueprintDecision] = field(default_factory=list)
    declined: list[DeclinedFinding] = field(default_factory=list)

    async def answered(self, given: list[GivenFinding]) -> PlannerResult:
        """The planner's answer to the findings in `given` (FR-406-11).

        Raises RoleFailedError when the blueprint it hands back as finished doesn't
        answer them as FR-406-12 says.
        """
        result = await self.answer(planner_findings_message(given))
        if result.status == "finished":
            self.declined += declined_findings(given, result.answers)
        return result

    async def answer(self, message: str) -> PlannerResult:
        role = self.role()
        if self.outcome is None:
            self.outcome = await self.context.runner.start(
                role, message, self.copy.path, self.copy.user
            )
        else:
            self.outcome = await self.context.runner.resume(
                self.outcome, role, message, self.copy.path
            )
        result = self.outcome.result
        # Meets FR-406-27.
        add_planning_entry(self.context.planning_list, PLANNER, result)
        if result.blueprint is not None:
            self.decisions = list(result.blueprint.decisions)
        return result

    def role(self) -> RoleDefinition[PlannerResult]:
        context = self.context
        return replace(
            planner(context.issue_tool, context.pull_request_tool),
            turn_cap=context.settings.turn_caps.planner,
        )

    def questions(self, result: PlannerResult) -> PlannerQuestions:
        return PlannerQuestions(
            decisions=self.decisions,
            declined=self.declined,
            not_given=[],
            questions=list(result.questions),
        )

    def ended(self) -> BlueprintReady:
        return BlueprintReady(
            decisions=self.decisions, declined=self.declined, not_given=[]
        )


def declined_findings(
    given: Sequence[GivenFinding], answers: Sequence[FindingAnswer]
) -> list[DeclinedFinding]:
    """Each finding in `given` that the planner declined in `answers`, with its reason.

    Raises RoleFailedError when `answers` leaves out a finding in `given`, answers one
    twice or answers an ID that isn't in `given`, or declines an important finding or
    a finding to check with no reason (FR-406-12).
    """
    by_id = {g.finding_id: g for g in given}
    counts = Counter(answer.finding_id for answer in answers)
    problems = []
    missing = [g.finding_id for g in given if g.finding_id not in counts]
    if missing:
        problems.append(f"It left out {', '.join(missing)}.")
    twice = [finding_id for finding_id, count in counts.items() if count > 1]
    if twice:
        problems.append(f"It answered {', '.join(twice)} more than once.")
    unknown = [finding_id for finding_id in counts if finding_id not in by_id]
    if unknown:
        problems.append(f"It answered {', '.join(unknown)}, which it didn't get.")
    no_reason = [
        answer.finding_id
        for answer in answers
        if answer.finding_id in by_id
        and not answer.taken
        and by_id[answer.finding_id].mark in ("important", "to_check")
        and not answer.reason.strip()
    ]
    if no_reason:
        problems.append(f"It declined {', '.join(no_reason)} with no reason.")
    if problems:
        message = (
            f"The {PLANNER}'s answer doesn't answer each finding it got once:"
            f" {' '.join(problems)}"
        )
        raise RoleFailedError(message)
    return [
        DeclinedFinding(
            reviewer=by_id[answer.finding_id].reviewer,
            finding_id=answer.finding_id,
            text=by_id[answer.finding_id].text,
            reason=answer.reason,
        )
        for answer in answers
        if not answer.taken
    ]


@dataclass
class PlanReviewer:
    """The plan reviewer's session, and its copy."""

    context: PlanningContext
    planner_copy: PlannerCopy
    path: Path
    outcome: RoleOutcome[PlanReviewerResult] | None = None

    async def first_review(self) -> PlanReviewerResult:
        """Meets FR-406-8.

        Raises RoleFailedError when the review gives a verdict (FR-406-14).
        """
        context = self.context
        diff = await self.planner_changes()
        message = first_review_message(context.issue, context.blueprint, diff)
        self.outcome = await context.runner.start(
            self.role(), message, self.path, context.role_users.plan_reviewer
        )
        result = self.kept(self.outcome.result)
        if result.verdict is not None:
            message = f"The {PLAN_REVIEWER} gave a verdict in its first review."
            raise RoleFailedError(message)
        return result

    async def second_review(
        self, given: Sequence[GivenFinding], answers: Sequence[FindingAnswer]
    ) -> PlanReviewerResult:
        """Reviews the PR's changes after the planner's `answers` to the first review's
        findings in `given`.

        Raises RoleFailedError when the review gives no verdict (FR-406-14).
        """
        if self.outcome is None:
            message = "The second review resumes the first one's session."
            raise ValueError(message)
        diff = await self.planner_changes()
        by_id = {answer.finding_id: answer for answer in answers}
        message = second_review_message(diff, given, by_id)
        # Meets TD-406-4.
        self.outcome = await self.context.runner.resume(
            self.outcome, self.role(), message, self.path
        )
        result = self.kept(self.outcome.result)
        if result.verdict is None:
            message = f"The {PLAN_REVIEWER} gave no verdict in its second review."
            raise RoleFailedError(message)
        return result

    async def planner_changes(self) -> str:
        """Puts the planner's changes as they stand in the plan reviewer's copy, and
        hands back the PR's changes with them, as a diff."""
        copy = self.planner_copy
        changes = await planner_changes(copy)
        await show_planner_changes(
            self.path, self.context.role_users.plan_reviewer, copy
        )
        return await changes_diff(copy, changes)

    def kept(self, result: PlanReviewerResult) -> PlanReviewerResult:
        """Hands back `result` once the run folder keeps it (FR-406-27)."""
        add_planning_entry(self.context.planning_list, PLAN_REVIEWER, result)
        return result

    def role(self) -> RoleDefinition[PlanReviewerResult]:
        context = self.context
        return replace(
            plan_reviewer(context.issue_tool, context.pull_request_tool),
            turn_cap=context.settings.turn_caps.plan_reviewer,
        )
