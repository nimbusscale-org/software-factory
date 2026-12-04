from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.git.command import GitError
from software_factory.git.working_copy import (
    Remote,
    WorkingCopy,
    commit,
    push,
    run_branch_name,
    working_copy,
)
from software_factory.github.api import GitHubError
from software_factory.github.board import (
    Moment,
    end_without_pr,
    move_issue,
    refuse_on_github,
)
from software_factory.github.issue import Issue, read_issue
from software_factory.github.pull_request import (
    OpenedPullRequestError,
    PullRequest,
    open_pull_request,
    transcripts_line,
)
from software_factory.loop.acceptance import (
    AcceptanceBranchError,
    TakenTests,
    acceptance_tests,
    check_failing_before_work,
    put_back,
    put_back_text,
    take,
)
from software_factory.loop.check_step import CheckStepError, check_default_branch_docs
from software_factory.loop.contract import ContractError, check_contract
from software_factory.loop.plan_comment import (
    PlanCommentTooLongError,
    UnsettledPlanError,
    settled_plan,
)
from software_factory.loop.rounds import (
    NothingToReviewError,
    RunContext,
    work_and_rounds,
)
from software_factory.loop.settings import (
    CommandSettingsError,
    SettingsError,
    check_command_settings,
    run_settings,
    settings_file_at,
)
from software_factory.role_users import SFE_ROLE_USERS, RoleCommandError, RoleUsers
from software_factory.roles.definition import FACTORY_PLUGIN
from software_factory.roles.issue_tool import github_issue_tool
from software_factory.roles.run import RoleFailedError, RoleRunner
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime
    from pathlib import Path

    from software_factory.github.api import GraphQL, Repo

LEFT_WHEN_THE_RUN_ENDED = "Changes not yet committed when the run ended"

# The errors that end a run with a reason for the owner. Each one means a job aborted
# (FR-80), the check step still failed after its last try (FR-164), or a plan is too
# long for a comment (FR-153).
RUN_ENDING_ERRORS = (
    RoleFailedError,
    GitError,
    GitHubError,
    NothingToReviewError,
    CheckStepError,
    ContractError,
    RoleCommandError,
    TranscriptError,
    PlanCommentTooLongError,
)


class RunRefusedError(Exception):
    """The run is refused. The message says why, in words for the owner (FR-122).

    When GitHub fails as the run is refused, the message says that too (FR-125).
    """


class WorkingCopyLeftError(Exception):
    """The run is over, and then the removal of its working copy failed.

    `outcome` is how the run ended: its PR, or the error it ended with.
    """

    def __init__(
        self, outcome: PullRequest | BaseException | None, error: Exception
    ) -> None:
        super().__init__(f"The run's working copy wasn't removed: {error}")
        self.outcome = outcome


class RunEndedError(Exception):
    """The run ended without a PR.

    The message says why, in words for the owner. When GitHub fails as the run ends,
    the message says that too, since the issue may then not say why.
    """


@dataclass(frozen=True)
class RunRequest:
    repo: Repo
    issue_number: int
    # The number of rounds the command sets, or None when it sets none.
    rounds: int | None
    started_at: datetime


@dataclass(frozen=True)
class Services:
    graphql: GraphQL
    runner: RoleRunner
    # The folder that holds each run's working copy.
    home: Path
    remote: Callable[[Repo], Remote]
    factory_version: str
    run_folder_name: str
    # The run folder's list of reviews (FR-63), or None to keep no list.
    review_list: Path | None = None
    # The users the roles run as (TD-32).
    role_users: RoleUsers = SFE_ROLE_USERS
    # The folder of the factory plugin, which holds the doc check script.
    factory_plugin: Path = FACTORY_PLUGIN


def github_remote(repo: Repo, token: str) -> Remote:
    return Remote(url=f"https://github.com/{repo}.git", token=token)


async def run(request: RunRequest, services: Services) -> PullRequest:
    """Meets FR-1. Hands back the run's PR.

    Raises RunRefusedError when the run doesn't start, RunEndedError when it ends
    without a PR, OpenedPullRequestError when it ends after opening one, and
    WorkingCopyLeftError when its working copy isn't removed after any of these.
    """
    try:
        check_command_settings(request.rounds)
    except CommandSettingsError as error:
        # The issue stays as it is (FR-123).
        raise RunRefusedError(str(error)) from error
    try:
        issue = await read_issue(services.graphql, request.repo, request.issue_number)
    except GitHubError as error:
        status = factory_config().statuses["needs_attention"].name
        message = (
            f"{error}\n\nThe issue couldn't be read, so it has no comment that says"
            f" why, and isn't moved to {status}."
        )
        raise RunRefusedError(message) from error
    repo = request.repo
    branch = run_branch_name(request.issue_number, request.started_at)
    path = (services.home / "working-copies" / repo.owner / repo.name) / branch.replace(
        "/", "-"
    )
    remote = services.remote(repo)
    implementer = services.role_users.implementer
    made = False
    pull_request = None
    try:
        async with working_copy(remote, branch, path, implementer) as copy:
            made = True
            pull_request = await run_in(request, services, issue, copy)
    except (GitError, RoleCommandError) as error:
        if not made:
            # Meets FR-78 for the clone.
            raise await refuse(services, issue, str(error)) from error
        # Only the removal of the working copy raises them here. The run's outcome is
        # already on GitHub by then, so it stands, and the issue stays as it is.
        raise WorkingCopyLeftError(pull_request or error.__context__, error) from error
    return pull_request


async def run_in(
    request: RunRequest, services: Services, issue: Issue, copy: WorkingCopy
) -> PullRequest:
    try:
        # First, since it needs no project setup, which can take minutes.
        plan = await settled_plan(services.graphql, request.repo, request.issue_number)
        settings = run_settings(await read_settings_file(copy), request.rounds)
        acceptance = await acceptance_tests(copy, request.issue_number)
        await check_contract(copy)
        await check_default_branch_docs(copy, services.factory_plugin)
        if acceptance is not None:
            await check_failing_before_work(copy, acceptance)
    # Meets FR-78, FR-126 and FR-127 for the checks above.
    except (
        UnsettledPlanError,
        SettingsError,
        AcceptanceBranchError,
        ContractError,
        GitError,
        GitHubError,
        RoleCommandError,
    ) as error:
        raise await refuse(services, issue, str(error)) from error
    taken = None
    # Meets FR-129 for a plan settled before the run.
    try:
        await move_issue(services.graphql, issue, Moment.RUN_STARTED)
        if acceptance is not None:
            taken = await take(copy, acceptance)
        record = await work_and_rounds(
            RunContext(
                issue,
                copy,
                settings,
                services.runner,
                services.role_users,
                services.run_folder_name,
                services.review_list,
                taken,
                None if plan is None else plan.body,
                github_issue_tool(services.graphql, request.repo),
                services.factory_plugin,
            )
        )
        await push(copy)
        # Meets FR-15.
        return await open_pull_request(
            services.graphql, request.repo, record, services.factory_version
        )
    except OpenedPullRequestError:
        raise
    except RUN_ENDING_ERRORS as error:
        reason = await with_work_on_github(copy, str(error), taken)
        raise await end_run(services, issue, reason) from error
    except Exception as error:
        reason = f"The workflow failed with an error it doesn't handle: {error!r}"
        await end_run(services, issue, await with_work_on_github(copy, reason, taken))
        raise


async def read_settings_file(copy: WorkingCopy) -> str | None:
    """The settings file on the project's default branch, which the run starts with.

    Meets FR-99.
    """
    return await settings_file_at(copy.path, copy.start, copy.user)


async def with_work_on_github(
    copy: WorkingCopy, reason: str, taken: TakenTests | None
) -> str:
    """Pushes the run branch of a run that ends without a PR (FR-34).

    Hands back `reason`, with each acceptance test file the run put back, and where
    the work is or why it isn't on GitHub.
    """
    try:
        # Meets FR-68 for changes no result holds.
        if taken is not None:
            await put_back(copy, taken)
        # A role that stops partway, such as at its turn cap, leaves its changes
        # not yet committed. The SFE is thrown away, so they'd be lost.
        await commit(copy, LEFT_WHEN_THE_RUN_ENDED)
        await push(copy)
    except GitError as error:
        # Meets FR-100.
        return (
            f"{reason}{put_back_text(taken)}\n\nThe run branch couldn't be put on"
            f" GitHub: {error}"
        )
    # Meets FR-86.
    return (
        f"{reason}{put_back_text(taken)}\n\nThe run's work is on the branch"
        f" `{copy.run_branch}`."
    )


async def refuse(services: Services, issue: Issue, reason: str) -> RunRefusedError:
    """Moves the issue to Needs attention and posts why, and hands back the error."""
    try:
        await refuse_on_github(services.graphql, issue, reason)
    except GitHubError as error:
        status = factory_config().statuses["needs_attention"].name
        return RunRefusedError(
            f"{reason}\n\nGitHub failed, so the issue may have no comment that says"
            f" why, or not be in {status}: {error}"
        )
    return RunRefusedError(reason)


async def end_run(services: Services, issue: Issue, reason: str) -> RunEndedError:
    """Moves the issue to Needs attention and posts why, and hands back the error."""
    # Meets FR-43.
    reason = f"{reason}\n\n{transcripts_line(services.run_folder_name)}"
    try:
        await end_without_pr(services.graphql, issue, reason)
    except GitHubError as error:
        # Meets FR-161.
        return RunEndedError(f"{reason}\n\n{error}")
    return RunEndedError(reason)
