"""The planning loop: the planner finishes the PR's draft blueprint, the plan reviewer
reviews the PR's changes up to twice, and the planner answers the findings of each
review that doesn't send the PR's changes to the owner."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.working_copy import bare_clone
from software_factory.loop.plan_answers import (
    DeclinedFinding,
    NotGivenFinding,
    declined_findings,
)
from software_factory.loop.plan_messages import (
    first_review_message,
    numbered,
    plan_finding_text,
    plan_findings_message,
    second_review_message,
)
from software_factory.loop.planning_copies import (
    branch_copy,
    fork_point,
    plan_review_copy,
    with_planner_changes,
)
from software_factory.loop.planning_list import add_planning_entry
from software_factory.roles.plan_reviewer import PLAN_REVIEWER, plan_reviewer
from software_factory.roles.planner import PLANNER, planner, planner_message
from software_factory.roles.run import RoleFailedError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.command import CommitId
    from software_factory.git.working_copy import Remote
    from software_factory.loop.plan_messages import PlanFinding
    from software_factory.loop.planning_copies import RoleCopy
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.plan_reviewer import PlanReviewerResult
    from software_factory.roles.planner import (
        BlueprintDecision,
        PlannerResult,
        PullRequestIssue,
    )
    from software_factory.roles.run import RoleOutcome, RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool


@dataclass(frozen=True)
class PlanningContext:
    remote: Remote
    # The PR's head branch and base branch.
    head_branch: str
    base_branch: str
    # The path of the blueprint the PR changes, from the repo's root.
    blueprint: str
    # The issue the PR closes or is part of, or None when the PR names none (TD-406-5).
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
class PlanningEnd:
    """What the comment that FR-406-18 calls for lists, whichever way the loop ends
    (FR-406-22, FR-406-33, FR-406-34)."""

    # The decisions of the planner's last `finished` result, or empty when it handed
    # back none.
    decisions: list[BlueprintDecision]
    declined: list[DeclinedFinding]
    not_given: list[NotGivenFinding]


@dataclass(frozen=True)
class BlueprintReady(PlanningEnd):
    """Meets FR-406-16 and FR-406-17."""


@dataclass(frozen=True)
class PlannerQuestions(PlanningEnd):
    """Meets FR-406-6."""

    questions: list[str]


@dataclass(frozen=True)
class BlueprintNotPassed(PlanningEnd):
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
    async with bare_clone(context.remote) as clone:
        start = await fork_point(clone, context.base_branch, context.head_branch)
        path = context.home / "planner" / "copy"
        async with branch_copy(
            clone, context.head_branch, path, users.planner
        ) as planner_copy:
            session = PlannerSession(context, planner_copy)
            result = await session.answer(
                planner_message(context.blueprint, context.issue)
            )
            if result.blueprint is None:
                return session.questions(result, declined=[])
            async with plan_review_copy(
                clone, context.head_branch, users.plan_reviewer
            ) as review_copy:
                reviewer = PlanReviewer(context, planner_copy, review_copy, start)
                return await reviewed(session, reviewer)


async def reviewed(session: PlannerSession, reviewer: PlanReviewer) -> PlanningOutcome:
    """Has the plan reviewer review the PR's changes, and the planner answer the
    findings of each review that doesn't send the PR's changes to the owner. A second
    review follows only when the planner answers the first review's findings with the
    blueprint as finished."""
    first = await reviewer.first_review()
    given = numbered(1, first.findings)
    # Meets FR-406-11, with nits too, and FR-406-16.
    if not given:
        return BlueprintReady(session.decisions, declined=[], not_given=[])
    answered = await session.answer(plan_findings_message(given))
    declined = answer_check(given, answered)
    if answered.blueprint is None:
        return session.questions(answered, declined=declined)
    # Meets FR-406-13.
    second = await reviewer.second_review(given, answered)
    later = numbered(2, second.findings)
    if second.verdict == "to_owner":
        # Meets FR-406-15, and FR-406-11, which gives the planner none of `later`.
        return BlueprintNotPassed(
            session.decisions,
            declined=declined,
            not_given=[
                NotGivenFinding(PLAN_REVIEWER, plan_finding_text(n)) for n in later
            ],
            reason=second.to_owner_reason or "",
        )
    # The planner answers the second review's findings, with no third review
    # (FR-406-17).
    if later:
        answered = await session.answer(plan_findings_message(later))
        declined += answer_check(later, answered)
        if answered.blueprint is None:
            return session.questions(answered, declined=declined)
    # Meets FR-406-17.
    return BlueprintReady(session.decisions, declined=declined, not_given=[])


def answer_check(
    given: Sequence[PlanFinding], answered: PlannerResult
) -> list[DeclinedFinding]:
    """The findings in `given` that the planner's `answered` result declines.

    Raises RoleFailedError when the result's answers break FR-406-12.
    """
    return declined_findings(
        PLAN_REVIEWER,
        given,
        answered.answers,
        # A result with questions ends the loop (FR-406-6), so it may leave findings
        # unanswered.
        each_answered=answered.blueprint is not None,
    )


@dataclass
class PlannerSession:
    """The planner's one session for the planning loop (TD-406-3)."""

    context: PlanningContext
    copy: RoleCopy
    outcome: RoleOutcome[PlannerResult] | None = None
    # The decisions of the planner's last `finished` result.
    decisions: list[BlueprintDecision] = field(default_factory=list)

    async def answer(self, message: str) -> PlannerResult:
        context = self.context
        role = replace(
            planner(context.issue_tool, context.pull_request_tool),
            turn_cap=context.settings.turn_caps.planner,
        )
        if self.outcome is None:
            self.outcome = await context.runner.start(
                role, message, self.copy.path, self.copy.user
            )
        else:
            self.outcome = await context.runner.resume(
                self.outcome, role, message, self.copy.path
            )
        result = self.outcome.result
        # Meets FR-406-27.
        add_planning_entry(context.planning_list, PLANNER, result)
        if result.blueprint is not None:
            self.decisions = list(result.blueprint.decisions)
        return result

    def questions(
        self, result: PlannerResult, declined: list[DeclinedFinding]
    ) -> PlannerQuestions:
        """How the loop ends when the planner's `result` holds questions."""
        return PlannerQuestions(
            self.decisions,
            declined=declined,
            not_given=[],
            questions=list(result.questions),
        )


@dataclass
class PlanReviewer:
    context: PlanningContext
    planner_copy: RoleCopy
    copy: RoleCopy
    # Where the PR's head branch branched off its base branch.
    start: CommitId
    outcome: RoleOutcome[PlanReviewerResult] | None = None

    async def first_review(self) -> PlanReviewerResult:
        context = self.context
        diff = await with_planner_changes(self.planner_copy, self.copy, self.start)
        message = first_review_message(context.issue, context.blueprint, diff)
        self.outcome = await context.runner.start(
            self.role(), message, self.copy.path, self.copy.user
        )
        result = self.kept(self.outcome.result)
        if result.verdict is not None:
            message = f"The {PLAN_REVIEWER} gave a verdict in its first review."
            raise RoleFailedError(message)
        return result

    async def second_review(
        self, given: Sequence[PlanFinding], answered: PlannerResult
    ) -> PlanReviewerResult:
        """Reviews the PR's changes after the planner's `answered` result, which
        answers the first review's findings `given`."""
        if self.outcome is None:
            message = "The second review resumes the first one's session."
            raise ValueError(message)
        diff = await with_planner_changes(self.planner_copy, self.copy, self.start)
        answers = {answer.finding_id: answer for answer in answered.answers}
        message = second_review_message(diff, given, answers)
        # Meets TD-406-4.
        self.outcome = await self.context.runner.resume(
            self.outcome, self.role(), message, self.copy.path
        )
        result = self.kept(self.outcome.result)
        # Meets FR-406-14.
        if result.verdict is None:
            message = f"The {PLAN_REVIEWER} gave no verdict in its second review."
            raise RoleFailedError(message)
        return result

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
