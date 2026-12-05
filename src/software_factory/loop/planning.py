"""The planning loop: the planner finishes the PR's draft blueprint, the plan reviewer
and the doc reviewer review the PR's changes up to twice, and the planner answers the
findings it gets from each review that doesn't send the PR's changes to the owner."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.working_copy import bare_clone
from software_factory.loop.plan_answers import (
    DeclinedFinding,
    NotGivenFinding,
    declined_findings,
)
from software_factory.loop.plan_messages import numbered, plan_findings_message
from software_factory.loop.plan_reviews import (
    DocReviewer,
    PlanReviewer,
    ReviewFindings,
    together,
)
from software_factory.loop.planning_copies import (
    branch_copy,
    fork_point,
    plan_review_copy,
)
from software_factory.loop.planning_list import add_planning_entry
from software_factory.roles.planner import PLANNER, planner, planner_message

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.working_copy import Remote
    from software_factory.loop.plan_messages import GivenFinding
    from software_factory.loop.planning_copies import RoleCopy
    from software_factory.role_users import RoleUsers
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
    # The run folder's list of the planner's, the plan reviewer's and the doc
    # reviewer's results, or None to keep no list.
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
                return session.questions(result, declined=[], not_given=[])
            async with plan_review_copy(
                clone, context.head_branch, users.plan_reviewer
            ) as review_copy_path:
                reviewer = PlanReviewer(context, planner_copy, review_copy_path, start)
                doc_reviewer = DocReviewer(context, clone, start)
                return await reviewed(session, reviewer, doc_reviewer)


async def reviewed(
    session: PlannerSession, reviewer: PlanReviewer, doc_reviewer: DocReviewer
) -> PlanningOutcome:
    """Has the plan reviewer and the doc reviewer review the PR's changes, and the
    planner answer the findings it gets from each review that doesn't send the PR's
    changes to the owner. A second review follows only when the planner answers the
    first review's findings with the blueprint as finished."""
    # Meets FR-406-9.
    changes = await reviewer.planner_changes()
    first_plan, first_doc = await together(
        reviewer.first_review(changes.diff), doc_reviewer.review(1, changes.patch)
    )
    first = ReviewFindings(numbered(1, first_plan.findings), first_doc)
    given = first.given()
    not_given = first.not_given()
    # Meets FR-406-16.
    if not given:
        return BlueprintReady(session.decisions, declined=[], not_given=not_given)
    answered = await session.answer(plan_findings_message(given))
    declined = answer_check(given, answered)
    if answered.blueprint is None:
        return session.questions(answered, declined=declined, not_given=not_given)
    # Meets FR-406-13.
    changes = await reviewer.planner_changes()
    second, second_doc = await together(
        reviewer.second_review(changes.diff, first.plan, answered),
        doc_reviewer.review(2, changes.patch),
    )
    later = ReviewFindings(numbered(2, second.findings), second_doc)
    if second.verdict == "to_owner":
        # Meets FR-406-15, and FR-406-11, which gives the planner none of `later`.
        return BlueprintNotPassed(
            session.decisions,
            declined=declined,
            not_given=not_given
            + [NotGivenFinding(n.reviewer, n.text) for n in later.every()],
            reason=second.to_owner_reason or "",
        )
    later_given = later.given()
    not_given += later.not_given()
    # The planner answers the second review's findings, with no third review
    # (FR-406-17).
    if later_given:
        answered = await session.answer(plan_findings_message(later_given))
        declined += answer_check(later_given, answered)
        if answered.blueprint is None:
            return session.questions(answered, declined=declined, not_given=not_given)
    # Meets FR-406-17.
    return BlueprintReady(session.decisions, declined=declined, not_given=not_given)


def answer_check(
    given: Sequence[GivenFinding], answered: PlannerResult
) -> list[DeclinedFinding]:
    """The findings in `given` that the planner's `answered` result declines.

    Raises RoleFailedError when the result's answers break FR-406-12.
    """
    return declined_findings(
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
        self,
        result: PlannerResult,
        declined: list[DeclinedFinding],
        not_given: list[NotGivenFinding],
    ) -> PlannerQuestions:
        """How the loop ends when the planner's `result` holds questions."""
        return PlannerQuestions(
            self.decisions,
            declined=declined,
            not_given=not_given,
            questions=list(result.questions),
        )
