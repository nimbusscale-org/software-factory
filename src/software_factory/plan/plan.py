"""The plan command's planning of one PR's draft blueprint (FR-406-1)."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from software_factory.git.command import git
from software_factory.git.working_copy import bare_clone
from software_factory.github.api import GitHubError
from software_factory.github.issue import post_comment, read_issue
from software_factory.loop.planning import (
    JOB_ABORTING_ERRORS,
    BlueprintNotPassed,
    BlueprintReady,
    PlannerQuestions,
    PlanningAborted,
    PlanningContext,
    plan_blueprint,
)
from software_factory.loop.planning_copies import fork_point
from software_factory.loop.settings import (
    SettingsError,
    project_settings,
    settings_file_at,
)
from software_factory.plan.comment import planning_lists
from software_factory.plan.pull_request import read_pull_request_to_plan
from software_factory.role_users import SFE_ROLE_USERS, RoleUsers
from software_factory.roles.issue_tool import github_issue_tool
from software_factory.roles.planner import PullRequestIssue
from software_factory.roles.pull_request_tool import github_pull_request_tool

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from software_factory.config import Settings
    from software_factory.git.working_copy import Remote
    from software_factory.github.api import GraphQL, Repo
    from software_factory.loop.planning import PlanningOutcome
    from software_factory.plan.pull_request import PullRequestToPlan
    from software_factory.roles.run import RoleRunner

# Meets FR-406-24 and FR-406-31.
PLAN_ENDING_ERRORS = (*JOB_ABORTING_ERRORS, SettingsError)

BLUEPRINTS_FOLDER = "docs/blueprints/"

READY = "The blueprint is ready."
NOT_READY = "The blueprint isn't ready."


class PlanEndedError(Exception):
    """The plan command ended without planning, or a job in it aborted before the
    planner handed back a result. The message says why."""


@dataclass(frozen=True)
class PlanRequest:
    repo: Repo
    pull_request_number: int


@dataclass(frozen=True)
class PlanServices:
    graphql: GraphQL
    runner: RoleRunner
    remote: Callable[[Repo], Remote]
    home: Path
    # The run folder's planning list (FR-406-27), or None to keep no list.
    planning_list: Path | None = None
    # Meets TD-32.
    role_users: RoleUsers = SFE_ROLE_USERS


@dataclass(frozen=True)
class Plan:
    outcome: PlanningOutcome
    # The comment the plan command posts on the PR (FR-406-18).
    comment: str
    # Why the comment couldn't be posted, or None when it was.
    comment_error: str | None = None

    def printed(self) -> str:
        """What the plan command prints when the planning loop ends (FR-406-25)."""
        said = ending(self.outcome)
        if self.comment_error is None:
            return (
                f"{said}\nThe planner's decisions and the reviews' findings are in a"
                " comment on the PR.\n"
            )
        # Meets FR-406-23.
        return (
            f"{said}\nThe comment couldn't be posted on the PR: {self.comment_error}"
            f"\n\nHere it is instead:\n\n{self.comment}"
        )


def plan_comment(outcome: PlanningOutcome) -> str:
    """The comment that FR-406-18 calls for."""
    return f"{ending(outcome)}\n{planning_lists(outcome)}"


def ending(outcome: PlanningOutcome) -> str:
    """Meets FR-406-19, FR-406-20, FR-406-21 and FR-406-25."""
    match outcome:
        case BlueprintReady():
            return f"{READY}\n"
        case PlannerQuestions(questions=questions):
            listed = "\n\n".join(
                f"{place}. {question}"
                for place, question in enumerate(questions, start=1)
            )
            return f"{NOT_READY} The planner has questions for the owner:\n\n{listed}\n"
        case BlueprintNotPassed(reason=reason):
            return (
                f"{NOT_READY} The plan reviewer didn't pass the PR's changes the"
                f" second time it reviewed them. Its reason:\n\n{reason}\n"
            )
        case PlanningAborted(reason=reason):
            return f"{NOT_READY} The plan command aborted. Its reason:\n\n{reason}\n"


@dataclass(frozen=True)
class PullRequestStart:
    """What the plan command reads from the PR before the planning loop starts."""

    settings: Settings
    # The path of the one blueprint the PR changes, from the repo's root.
    blueprint: str


async def plan_pull_request(request: PlanRequest, services: PlanServices) -> Plan:
    """Has the planning loop finish the draft blueprint the PR changes, posts the
    plan's comment on the PR, and hands back how it ended.

    Raises PlanEndedError when the plan command ends before the planning loop hands
    back how it ended.
    """
    try:
        pull_request = await read_pull_request_to_plan(
            services.graphql, request.repo, request.pull_request_number
        )
        start = await read_start(services.remote(request.repo), pull_request)
        issue = await pull_request_issue(services.graphql, request.repo, pull_request)
        context = PlanningContext(
            remote=services.remote(request.repo),
            head_branch=pull_request.head_ref_name,
            base_branch=pull_request.base_ref_name,
            blueprint=start.blueprint,
            issue=issue,
            settings=start.settings,
            runner=services.runner,
            role_users=services.role_users,
            issue_tool=github_issue_tool(services.graphql, request.repo),
            pull_request_tool=github_pull_request_tool(services.graphql, request.repo),
            home=services.home,
            planning_list=services.planning_list,
        )
        outcome = await plan_blueprint(context)
    except PLAN_ENDING_ERRORS as error:
        raise PlanEndedError(str(error)) from error
    plan = Plan(outcome, plan_comment(outcome))
    try:
        # Meets FR-406-18.
        await post_comment(services.graphql, pull_request.id, plan.comment)
    except GitHubError as error:
        return replace(plan, comment_error=str(error))
    return plan


async def read_start(
    remote: Remote, pull_request: PullRequestToPlan
) -> PullRequestStart:
    """Reads the project's settings and the blueprint the PR changes, from a clone of
    the remote.

    Raises PlanEndedError when the PR's head branch isn't in the repo, or when the PR
    changes no blueprint or more than one (FR-406-2).
    """
    head = f"refs/heads/{pull_request.head_ref_name}"
    async with bare_clone(remote) as clone:
        if not await git("for-each-ref", "--format=%(refname)", head, cwd=clone):
            message = (
                f"The PR's head branch, {pull_request.head_ref_name}, isn't in the"
                " repo, such as for a PR from a fork. So the planner can't work on it."
            )
            raise PlanEndedError(message)
        start = await fork_point(
            clone, pull_request.base_ref_name, pull_request.head_ref_name
        )
        # Meets FR-99, which FR-406-26 applies to the plan command.
        settings = project_settings(await settings_file_at(clone, start))
        # With no renames, a renamed blueprint counts as added at its new path.
        changed = await git(
            *("diff", "--name-only", "-z", "--no-renames", "--diff-filter=AM"),
            *(start, head),
            cwd=clone,
        )
    blueprints = sorted(
        path
        for path in changed.split("\0")
        if path.startswith(BLUEPRINTS_FOLDER) and path.endswith(".md")
    )
    if not blueprints:
        message = (
            f"The PR changes no blueprint, a .md file in {BLUEPRINTS_FOLDER},"
            " so there's nothing to plan."
        )
        raise PlanEndedError(message)
    if len(blueprints) > 1:
        listed = ", ".join(f"`{path}`" for path in blueprints)
        message = (
            "The PR changes more than one blueprint, so the planner can't tell which"
            f" one to finish. It changes {listed}."
        )
        raise PlanEndedError(message)
    return PullRequestStart(settings=settings, blueprint=blueprints[0])


async def pull_request_issue(
    graphql: GraphQL, repo: Repo, pull_request: PullRequestToPlan
) -> PullRequestIssue | None:
    number = pull_request.issue_number()
    if number is None:
        return None
    issue = await read_issue(graphql, repo, number)
    return PullRequestIssue(number=issue.number, body=issue.body)
