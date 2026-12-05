"""The planning loop: the planner finishes the PR's draft blueprint, the plan reviewer
and the doc reviewer review the PR's changes up to twice, and the planner answers the
findings it gets from each review that doesn't send the PR's changes to the owner."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.working_copy import bare_clone
from software_factory.github.api import GitHubError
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
from software_factory.roles.planner import PLANNER, planner, planner_message
from software_factory.roles.run import ResultAbortsJobError, RoleFailedError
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
    """Meets FR-406-24."""

    # Why the job aborted, or why the planner's changes couldn't be pushed.
    reason: str


type PlanningOutcome = (
    BlueprintReady | PlannerQuestions | BlueprintNotPassed | PlanningAborted
)

# Meets FR-406-24.
JOB_ABORTING_ERRORS = (
    GitHubError,
    GitError,
    RoleFailedError,
    RoleCommandError,
    TranscriptError,
)


async def plan_blueprint(context: PlanningContext) -> PlanningOutcome:
    """Runs the planning loop's jobs on the PR's draft blueprint, pushes the planner's
    changes as FR-406-32 says, and hands back how it ended.

    Raises one of JOB_ABORTING_ERRORS when a job aborts before the planner has handed
    back a result.
    """
    users = context.role_users
    async with bare_clone(context.remote) as clone:
        start = await fork_point(clone, context.base_branch, context.head_branch)
        path = context.home / "planner" / "copy"
        async with branch_copy(
            clone, context.head_branch, path, users.planner
        ) as planner_copy:
            session = PlannerSession(context, planner_copy)
            outcome = await planned(clone, start, session)
            return await with_changes_pushed(outcome, session, clone)


async def planned(
    clone: Path, start: CommitId, session: PlannerSession
) -> PlanningOutcome:
    """Runs the planning loop's jobs, and hands back how they ended, PlanningAborted
    for a job that aborts once the planner has handed back a result."""
    findings = LoopFindings()
    try:
        return await planning_jobs(clone, start, session, findings)
    except JOB_ABORTING_ERRORS as error:
        if not session.handed_back:
            raise
        return PlanningAborted(
            list(session.decisions),
            declined=list(findings.declined),
            not_given=list(findings.not_given),
            reason=str(error),
        )


async def planning_jobs(
    clone: Path, start: CommitId, session: PlannerSession, findings: LoopFindings
) -> PlanningOutcome:
    """Has the planner work on the PR's draft blueprint in its copy, then has the PR's
    changes reviewed when it hands back the blueprint as finished."""
    context = session.context
    result = await session.answer(planner_message(context.blueprint, context.issue))
    if result.blueprint is None:
        return session.questions(result, findings)
    async with plan_review_copy(
        clone, context.head_branch, context.role_users.plan_reviewer
    ) as review_copy_path:
        reviewer = PlanReviewer(context, session.copy, review_copy_path, start)
        doc_reviewer = DocReviewer(context, clone, start)
        return await reviewed(session, reviewer, doc_reviewer, findings)


async def with_changes_pushed(
    outcome: PlanningOutcome, session: PlannerSession, clone: Path
) -> PlanningOutcome:
    """Pushes the planner's changes (FR-406-32), and hands back `outcome`, or
    PlanningAborted with its lists when the push fails."""
    context = session.context
    try:
        await push_planner_changes(
            clone, session.copy, context.head_branch, context.remote
        )
    except JOB_ABORTING_ERRORS as error:
        reason = (
            f"The planner's changes couldn't be pushed to the PR's head branch: {error}"
        )
        if isinstance(outcome, PlanningAborted):
            reason = f"{outcome.reason}\n\n{reason}"
        return PlanningAborted(
            outcome.decisions,
            declined=outcome.declined,
            not_given=outcome.not_given,
            reason=reason,
        )
    return outcome


async def reviewed(
    session: PlannerSession,
    reviewer: PlanReviewer,
    doc_reviewer: DocReviewer,
    findings: LoopFindings,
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
    findings.not_given += first.not_given()
    # Meets FR-406-16.
    if not given:
        return findings.ready(session)
    answered = await session.answer(plan_findings_message(given))
    findings.declined += answer_check(given, answered)
    if answered.blueprint is None:
        return session.questions(answered, findings)
    # Meets FR-406-13.
    changes = await reviewer.planner_changes()
    second, second_doc = await together(
        reviewer.second_review(changes.diff, first.plan, answered),
        doc_reviewer.review(2, changes.patch),
    )
    later = ReviewFindings(numbered(2, second.findings), second_doc)
    if second.verdict == "to_owner":
        # Meets FR-406-15, and FR-406-11, which gives the planner none of `later`.
        findings.not_given += [
            NotGivenFinding(n.reviewer, n.text) for n in later.every()
        ]
        return BlueprintNotPassed(
            list(session.decisions),
            declined=list(findings.declined),
            not_given=list(findings.not_given),
            reason=second.to_owner_reason or "",
        )
    later_given = later.given()
    findings.not_given += later.not_given()
    # The planner answers the second review's findings, with no third review
    # (FR-406-17).
    if later_given:
        answered = await session.answer(plan_findings_message(later_given))
        findings.declined += answer_check(later_given, answered)
        if answered.blueprint is None:
            return session.questions(answered, findings)
    # Meets FR-406-17.
    return findings.ready(session)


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
class LoopFindings:
    """The findings the planner declined and the findings it didn't get, as the loop
    collects them, so a job that aborts still ends with them (FR-406-22,
    FR-406-34)."""

    declined: list[DeclinedFinding] = field(default_factory=list)
    not_given: list[NotGivenFinding] = field(default_factory=list)

    def ready(self, session: PlannerSession) -> BlueprintReady:
        return BlueprintReady(
            list(session.decisions),
            declined=list(self.declined),
            not_given=list(self.not_given),
        )


@dataclass
class PlannerSession:
    """The planner's one session for the planning loop (TD-406-3)."""

    context: PlanningContext
    copy: RoleCopy
    outcome: RoleOutcome[PlannerResult] | None = None
    # The decisions of the planner's last `finished` result.
    decisions: list[BlueprintDecision] = field(default_factory=list)
    # Whether the planner has handed back a result, including one that aborts its
    # job, so the loop pushes its changes (FR-406-32).
    handed_back: bool = False

    async def answer(self, message: str) -> PlannerResult:
        context = self.context
        role = replace(
            planner(context.issue_tool, context.pull_request_tool),
            turn_cap=context.settings.turn_caps.planner,
        )
        try:
            if self.outcome is None:
                self.outcome = await context.runner.start(
                    role, message, self.copy.path, self.copy.user
                )
            else:
                self.outcome = await context.runner.resume(
                    self.outcome, role, message, self.copy.path
                )
        except ResultAbortsJobError as error:
            self.handed_back = True
            # Meets FR-406-27.
            add_planning_entry(context.planning_list, PLANNER, error.result)
            raise
        self.handed_back = True
        result = self.outcome.result
        # Meets FR-406-27.
        add_planning_entry(context.planning_list, PLANNER, result)
        if result.blueprint is not None:
            self.decisions = list(result.blueprint.decisions)
        return result

    def questions(
        self, result: PlannerResult, findings: LoopFindings
    ) -> PlannerQuestions:
        """How the loop ends when the planner's `result` holds questions."""
        return PlannerQuestions(
            list(self.decisions),
            declined=list(findings.declined),
            not_given=list(findings.not_given),
            questions=list(result.questions),
        )
