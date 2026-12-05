"""The planning loop: the planner finishes the PR's draft blueprint, the plan reviewer
and the doc reviewer review the PR's changes up to twice, and the planner answers the
findings it gets from each review that doesn't send the PR's changes to the owner."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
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
    push_planner_changes,
)
from software_factory.loop.planning_list import add_planning_entry
from software_factory.role_users import RoleCommandError
from software_factory.roles.planner import (
    PLANNER,
    aborts_job,
    planner,
    planner_message,
)
from software_factory.roles.run import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.command import CommitId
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


@dataclass(frozen=True)
class PlanningAborted(PlanningEnd):
    """Meets FR-406-24, for a job that aborts after the planner has handed back a
    result."""

    # Why the job aborted, or why the planner's changes couldn't be pushed.
    reason: str


type PlanningOutcome = (
    BlueprintReady | PlannerQuestions | BlueprintNotPassed | PlanningAborted
)

# The errors that abort a job in the planning loop (FR-406-24).
JOB_ABORTS = (RoleFailedError, TranscriptError, GitError, RoleCommandError)


async def plan_blueprint(context: PlanningContext) -> PlanningOutcome:
    """Runs the planning loop's jobs on the PR's draft blueprint, pushes the planner's
    changes to the PR's head branch, and hands back how it ended.

    Raises RoleFailedError, or another of JOB_ABORTS, when a job aborts before the
    planner has handed back a result. Then nothing is pushed.
    """
    async with bare_clone(context.remote) as clone:
        start = await fork_point(clone, context.base_branch, context.head_branch)
        path = context.home / "planner" / "copy"
        async with branch_copy(
            clone, context.head_branch, path, context.role_users.planner
        ) as planner_copy:
            session = PlannerSession(context, planner_copy)
            found = FoundFindings()
            try:
                outcome = await planned(session, found, clone, start)
            except JOB_ABORTS as error:
                if not session.handed_back:
                    raise
                outcome = found.aborted(session, str(error))
            return await pushed(outcome, session, found, clone)


async def planned(
    session: PlannerSession, found: FoundFindings, clone: Path, start: CommitId
) -> PlanningOutcome:
    """Has the planner finish the PR's draft blueprint, and the reviewers review the
    PR's changes when the planner hands it back as finished."""
    context = session.context
    result = await session.answer(planner_message(context.blueprint, context.issue))
    if result.blueprint is None:
        return found.questions(session, result)
    async with plan_review_copy(
        clone, context.head_branch, context.role_users.plan_reviewer
    ) as review_copy_path:
        reviewer = PlanReviewer(context, session.copy, review_copy_path, start)
        doc_reviewer = DocReviewer(context, clone, start)
        return await reviewed(session, found, reviewer, doc_reviewer)


async def pushed(
    outcome: PlanningOutcome,
    session: PlannerSession,
    found: FoundFindings,
    clone: Path,
) -> PlanningOutcome:
    """Pushes the planner's changes to the PR's head branch (FR-406-32), and hands back
    `outcome`, or how the loop ended when the push fails."""
    context = session.context
    try:
        await push_planner_changes(
            clone,
            session.copy,
            context.remote,
            context.head_branch,
            f"Plan `{context.blueprint}`",
        )
    except GitError as error:
        reason = (
            "The planner's changes couldn't be pushed to the PR's head branch,"
            f" {context.head_branch}: {error}"
        )
        # An abort's own reason stays first, since it's why the loop ended.
        if isinstance(outcome, PlanningAborted):
            reason = f"{outcome.reason}\n\n{reason}"
        return found.aborted(session, reason)
    return outcome


async def reviewed(
    session: PlannerSession,
    found: FoundFindings,
    reviewer: PlanReviewer,
    doc_reviewer: DocReviewer,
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
    found.not_given += first.not_given()
    # Meets FR-406-16.
    if not given:
        return BlueprintReady(
            session.decisions, declined=[], not_given=list(found.not_given)
        )
    answered = await session.answer(plan_findings_message(given))
    found.declined += answer_check(given, answered)
    if answered.blueprint is None:
        return found.questions(session, answered)
    # Meets FR-406-13.
    changes = await reviewer.planner_changes()
    second, second_doc = await together(
        reviewer.second_review(changes.diff, first.plan, answered),
        doc_reviewer.review(2, changes.patch),
    )
    later = ReviewFindings(numbered(2, second.findings), second_doc)
    if second.verdict == "to_owner":
        # Meets FR-406-15, and FR-406-11, which gives the planner none of `later`.
        found.not_given += [NotGivenFinding(n.reviewer, n.text) for n in later.every()]
        return BlueprintNotPassed(
            session.decisions,
            declined=list(found.declined),
            not_given=list(found.not_given),
            reason=second.to_owner_reason or "",
        )
    later_given = later.given()
    found.not_given += later.not_given()
    # The planner answers the second review's findings, with no third review
    # (FR-406-17).
    if later_given:
        answered = await session.answer(plan_findings_message(later_given))
        found.declined += answer_check(later_given, answered)
        if answered.blueprint is None:
            return found.questions(session, answered)
    # Meets FR-406-17.
    return BlueprintReady(
        session.decisions,
        declined=list(found.declined),
        not_given=list(found.not_given),
    )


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
    # Whether any result of the planner's that fits its result schema came back, even
    # one that aborts its job.
    handed_back: bool = False

    async def answer(self, message: str) -> PlannerResult:
        context = self.context
        role = replace(
            planner(context.issue_tool, context.pull_request_tool),
            turn_cap=context.settings.turn_caps.planner,
            aborts_job=self.kept,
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
        if result.blueprint is not None:
            self.decisions = list(result.blueprint.decisions)
        return result

    def kept(self, result: PlannerResult) -> str | None:
        """Keeps the planner's `result`, and hands back why it aborts the planner's
        job, or None when it doesn't.

        It's the planner's `aborts_job`, so it gets each result that fits the
        planner's result schema, including one that aborts its job.
        """
        self.handed_back = True
        # Meets FR-406-27.
        add_planning_entry(self.context.planning_list, PLANNER, result)
        return aborts_job(result)


@dataclass
class FoundFindings:
    """The findings the comment that FR-406-18 calls for lists, as the loop has them
    so far."""

    declined: list[DeclinedFinding] = field(default_factory=list)
    not_given: list[NotGivenFinding] = field(default_factory=list)

    def questions(
        self, session: PlannerSession, result: PlannerResult
    ) -> PlannerQuestions:
        """How the loop ends when the planner's `result` holds questions."""
        return PlannerQuestions(
            session.decisions,
            declined=list(self.declined),
            not_given=list(self.not_given),
            questions=list(result.questions),
        )

    def aborted(self, session: PlannerSession, reason: str) -> PlanningAborted:
        return PlanningAborted(
            session.decisions,
            declined=list(self.declined),
            not_given=list(self.not_given),
            reason=reason,
        )
