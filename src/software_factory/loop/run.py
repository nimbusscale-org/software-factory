from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.working_copy import (
    Remote,
    clone_working_copy,
    push,
    run_branch_name,
)
from software_factory.github.api import GitHubError
from software_factory.github.board import (
    Moment,
    end_without_pr,
    move_issue,
    move_parent_issue,
)
from software_factory.github.changes import GitHubChangesError
from software_factory.github.issue import Issue, add_label
from software_factory.github.pull_request import (
    OpenedPullRequestError,
    PullRequest,
    open_pull_request,
    transcripts_line,
)
from software_factory.loop.acceptance import take
from software_factory.loop.admission import (
    AdmittedRun,
    RunRefusedError,
    admission,
    admission_handed_back,
    refused,
)
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.comment_check import CommentCheckError
from software_factory.loop.contract import ContractError
from software_factory.loop.copies import empty_copies, working_copy_path
from software_factory.loop.issue_rules import check_issue
from software_factory.loop.job_list import JobList, as_json
from software_factory.loop.rounds import NothingToReviewError, work_and_rounds
from software_factory.loop.run_context import RunContext
from software_factory.loop.run_end import (
    record_ended_without_pr,
    record_opened_pr,
    record_refused,
)
from software_factory.loop.work_on_github import with_work_on_github
from software_factory.role_users import SFE_ROLE_USERS, RoleCommandError, RoleUsers
from software_factory.roles.definition import FACTORY_PLUGIN
from software_factory.roles.issue_tool import github_issue_tool
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime
    from pathlib import Path

    from software_factory.github.api import GraphQL, Repo
    from software_factory.roles.run import Query, RoleRunner
    from software_factory.roles.usage_limit import UsageLimit

# The errors that end a run with a reason for the owner. Each one means a job aborted
# (FR-80), or the check step still failed after its last try (FR-164).
RUN_ENDING_ERRORS = (
    RoleFailedError,
    CommentCheckError,
    GitError,
    GitHubError,
    NothingToReviewError,
    CheckStepError,
    ContractError,
    RoleCommandError,
    TranscriptError,
)

FACTORY_LABEL = "factory"


class CopiesLeftError(Exception):
    """The run is over, and then the removal of its copies failed.

    `outcome` is how the run ended: its PR, or the error it ended with.
    """

    def __init__(self, outcome: PullRequest | BaseException, error: Exception) -> None:
        super().__init__(f"The run's copies weren't removed: {error}")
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
    started_at: datetime


@dataclass(frozen=True)
class Services:
    graphql: GraphQL
    runner: RoleRunner
    # The run's copies folder (TD-381-1).
    copies: Path
    remote: Callable[[Repo], Remote]
    factory_version: str
    run_folder_name: str
    # Makes the comment check's calls. It has no default, so leaving it out can't make a
    # real call.
    comment_check_query: Query
    # The run folder's list of reviews (FR-63), or None to keep no list.
    review_list: Path | None = None
    # The run folder's list of the comments the comment check flagged (FR-444-7), or
    # None to keep no list.
    flagged_comments: Path | None = None
    # The file in the run folder that records how the run ended (FR-429-2), or None to
    # keep no record.
    run_end: Path | None = None
    # The run folder's job list (TD-381-4), or None to keep no list.
    job_list: Path | None = None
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
    CopiesLeftError when its copies aren't removed after a PR or a refusal.
    """
    progress = RunProgress()
    try:
        return await run_from_start(request, services, progress)
    except Exception as error:
        outcome = error.outcome if isinstance(error, CopiesLeftError) else error
        if (
            not progress.admitted
            and isinstance(outcome, Exception)
            and not isinstance(outcome, RunRefusedError)
        ):
            # An error the workflow doesn't handle kept the run from starting, so the
            # record counts the run as refused.
            record_refused(services.run_end, unhandled_reason(outcome))
        raise


@dataclass
class RunProgress:
    # True once the admission phase has ended without refusing the run.
    admitted: bool = False


async def run_from_start(
    request: RunRequest, services: Services, progress: RunProgress
) -> PullRequest:
    checked_issue = await check_issue(
        services.graphql, request.repo, request.issue_number
    )
    repo = request.repo
    branch = run_branch_name(request.issue_number, request.started_at)
    path = working_copy_path(services.copies, repo)
    remote = services.remote(repo)
    implementer = services.role_users.implementer
    jobs = JobList(services.job_list)
    jobs.run_branch(branch)
    try:
        copy = await clone_working_copy(remote, branch, path, implementer)
    except (GitError, RoleCommandError, OSError) as error:
        # Meets FR-78 for the clone, and FR-428-1 for the checks of the issue, which
        # ran before it.
        reasons = [*checked_issue.reasons, str(error)]
        refusal = refused(services, reasons)
        await remove_copies(services, refusal)
        raise refusal from error
    try:
        admitted = await admission(request, services, checked_issue, copy)
        progress.admitted = True
        jobs.finished("admission", admission_handed_back(admitted))
        pull_request = await run_in(request, services, admitted, jobs)
    except Exception as error:
        # A run that ends without a PR after its admission phase keeps its copies
        # (TR-524-2). One that never got through it counts as refused.
        if not progress.admitted or isinstance(error, OpenedPullRequestError):
            await remove_copies(services, error)
        raise
    await remove_copies(services, pull_request)
    return pull_request


async def remove_copies(
    services: Services, outcome: PullRequest | BaseException
) -> None:
    """Meets TR-524-1. `outcome` is how the run ended: its PR, or the error it ended
    with.

    Raises CopiesLeftError when a copy isn't removed.
    """
    try:
        await empty_copies(services.copies, services.role_users)
    except (OSError, RoleCommandError) as error:
        raise CopiesLeftError(outcome, error) from error


async def run_in(
    request: RunRequest,
    services: Services,
    admitted: AdmittedRun,
    jobs: JobList,
) -> PullRequest:
    issue, settings = admitted.issue, admitted.settings
    acceptance, copy = admitted.acceptance, admitted.working_copy
    try:
        # Meets FR-429-1.
        await add_label(services.graphql, request.repo, issue, FACTORY_LABEL)
        jobs.finished("factory_label", {})
        # Meets FR-157.
        await move_parent_issue(services.graphql, request.repo, issue)
        jobs.finished("parent_issue_move", {})
    # The run branch holds no work before the implementation phase, so a run that ends
    # here doesn't put it on GitHub (FR-34).
    except RUN_ENDING_ERRORS as error:
        raise await end_run(
            services, issue, str(error), usage_limit_of(error)
        ) from error
    except Exception as error:
        await end_run(services, issue, unhandled_reason(error), None)
        raise
    taken = None
    try:
        await move_issue(services.graphql, issue, Moment.RUN_STARTED)
        jobs.finished("issue_move", {})
        if acceptance is not None:
            taken = await take(copy, acceptance)
            jobs.finished("acceptance_commit", {"taken": as_json(taken)})
        record = await work_and_rounds(
            RunContext(
                issue,
                copy,
                settings,
                services.runner.telling(jobs),
                services.role_users,
                services.run_folder_name,
                services.review_list,
                taken,
                github_issue_tool(services.graphql, request.repo),
                services.factory_plugin,
                services.comment_check_query,
                services.flagged_comments,
                jobs,
                services.copies,
            )
        )
        await push(copy)
        # Meets FR-15.
        opened = await open_pull_request(
            services.graphql, request.repo, record, services.factory_version
        )
    except OpenedPullRequestError as error:
        record_opened_pr(services.run_end, error.pull_request.url, error.changes)
        raise
    except RUN_ENDING_ERRORS as error:
        reason = await with_work_on_github(copy, str(error), taken)
        raise await end_run(services, issue, reason, usage_limit_of(error)) from error
    except Exception as error:
        reason = await with_work_on_github(copy, unhandled_reason(error), taken)
        await end_run(services, issue, reason, None)
        raise
    record_opened_pr(services.run_end, opened.pull_request.url, opened.changes)
    return opened.pull_request


def unhandled_reason(error: Exception) -> str:
    return f"The workflow failed with an error it doesn't handle: {error!r}"


def usage_limit_of(error: Exception) -> UsageLimit | None:
    """The usage limit `error` says its job reached, or None when it names none."""
    if isinstance(error, (RoleFailedError, CommentCheckError)):
        return error.usage_limit
    return None


async def end_run(
    services: Services, issue: Issue, reason: str, usage_limit: UsageLimit | None
) -> RunEndedError:
    """Moves the issue to Needs attention and posts why, records how the run ended in
    the run folder, and hands back the error."""
    # Meets FR-43.
    reason = f"{reason}\n\n{transcripts_line(services.run_folder_name)}"
    try:
        changes = await end_without_pr(services.graphql, issue, reason)
    except GitHubChangesError as error:
        # Meets FR-161.
        ended = RunEndedError(f"{reason}\n\n{error}")
        changes = error.changes
    else:
        ended = RunEndedError(reason)
    record_ended_without_pr(services.run_end, str(ended), changes, usage_limit)
    return ended
