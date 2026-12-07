from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from software_factory.git.command import GitError
from software_factory.git.working_copy import (
    Remote,
    WorkingCopy,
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
from software_factory.github.issue import add_label
from software_factory.github.pull_request import (
    OpenedPullRequestError,
    PullRequest,
    open_pull_request,
    transcripts_line,
)
from software_factory.loop.acceptance import TakenTests, take
from software_factory.loop.admission import (
    ADMITTED_RUN,
    AdmittedRun,
    NotAdmittedError,
    admit,
)
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.comment_check import CommentCheckError
from software_factory.loop.contract import ContractError
from software_factory.loop.job_list import JobId, Jobs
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
from software_factory.roles.run import RoleFailedError, RoleRunner
from software_factory.roles.transcripts import TranscriptError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from datetime import datetime
    from pathlib import Path

    from software_factory.github.api import GraphQL, Repo
    from software_factory.github.issue import Issue
    from software_factory.roles.run import Query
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

TAKEN_TESTS = TypeAdapter(TakenTests)


class RunRefusedError(Exception):
    """The run is refused. The message says why, in words for whoever started the run
    (FR-122)."""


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
    WorkingCopyLeftError when its working copy isn't removed after any of these.
    """
    progress = RunProgress()
    try:
        return await run_from_start(request, services, progress)
    except Exception as error:
        outcome = error.outcome if isinstance(error, WorkingCopyLeftError) else error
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
    jobs = Jobs(services.job_list)
    branch = run_branch_name(request.issue_number, request.started_at)
    jobs.write_run_branch(branch)
    pull_request = None
    try:
        async with AsyncExitStack() as working_copy_removal:

            async def admission_job(_: JobId) -> AdmittedRun:
                try:
                    return await admit(request, services, branch, working_copy_removal)
                except NotAdmittedError as error:
                    raise refused(services, error.reasons) from error

            admitted = await jobs.run("admission", admission_job, ADMITTED_RUN)
            progress.admitted = True
            copy = WorkingCopy(
                admitted.working_copy,
                services.remote(request.repo),
                branch,
                admitted.start,
                services.role_users.implementer,
            )
            work = AdmittedWork(admitted, copy, jobs)
            pull_request = await run_in(request, services, work)
    except (GitError, RoleCommandError) as error:
        # Only the removal of the working copy raises them here, once the run has its
        # outcome. So the outcome stands, and the issue stays as it is.
        raise WorkingCopyLeftError(pull_request or error.__context__, error) from error
    return pull_request


@dataclass(frozen=True)
class AdmittedWork:
    """What the run's implementation phase starts from."""

    admitted: AdmittedRun
    copy: WorkingCopy
    jobs: Jobs


async def run_in(
    request: RunRequest, services: Services, work: AdmittedWork
) -> PullRequest:
    issue, settings = work.admitted.issue, work.admitted.settings
    acceptance = work.admitted.acceptance
    copy, jobs = work.copy, work.jobs
    graphql, repo = services.graphql, request.repo
    try:
        # Meets FR-429-1.
        await jobs.run_step(
            "factory_label", lambda: add_label(graphql, repo, issue, FACTORY_LABEL)
        )
        # Meets FR-157.
        await jobs.run_step(
            "parent_issue_move", lambda: move_parent_issue(graphql, repo, issue)
        )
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
        await jobs.run_step(
            "issue_move", lambda: move_issue(graphql, issue, Moment.RUN_STARTED)
        )
        if acceptance is not None:
            taken = await jobs.run(
                "acceptance_commit", lambda _: take(copy, acceptance), TAKEN_TESTS
            )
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
                github_issue_tool(services.graphql, request.repo),
                services.factory_plugin,
                services.comment_check_query,
                services.flagged_comments,
                jobs,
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
        reason = unhandled_reason(error)
        reason = await with_work_on_github(copy, reason, taken)
        await end_run(services, issue, reason, None)
        raise
    record_opened_pr(services.run_end, opened.pull_request.url, opened.changes)
    return opened.pull_request


def unhandled_reason(error: Exception) -> str:
    return f"The workflow failed with an error it doesn't handle: {error!r}"


def refused(services: Services, reasons: Sequence[str]) -> RunRefusedError:
    """The error that refuses the run, which gives each of `reasons` (FR-428-1).

    Records the refusal in the run folder.
    """
    error = RunRefusedError("\n\n".join(reasons))
    record_refused(services.run_end, str(error))
    return error


def usage_limit_of(error: BaseException) -> UsageLimit | None:
    """The usage limit the error says a job aborted on, or None."""
    if isinstance(error, (RoleFailedError, CommentCheckError)):
        return error.usage_limit
    return None


async def end_run(
    services: Services, issue: Issue, reason: str, usage_limit: UsageLimit | None
) -> RunEndedError:
    """Moves the issue to Needs attention and posts why, records how the run ended in
    the run folder, and hands back the error.

    `usage_limit` is the usage limit the run ends on, or None.
    """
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
