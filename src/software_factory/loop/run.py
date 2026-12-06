from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.working_copy import (
    Remote,
    WorkingCopy,
    push,
    run_branch_name,
    working_copy,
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
from software_factory.loop.acceptance import (
    AcceptanceTests,
    acceptance_tests,
    check_failing_before_work,
    take,
)
from software_factory.loop.admission_checks import (
    AdmissionChecks,
    Refused,
    read_settings,
)
from software_factory.loop.check_step import CheckStepError, check_default_branch_docs
from software_factory.loop.comment_check import CommentCheckError
from software_factory.loop.contract import ContractError, check_specs, check_targets
from software_factory.loop.issue_rules import CheckedIssue, check_issue
from software_factory.loop.job_list import JobList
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

    from software_factory.config import Settings
    from software_factory.github.api import GraphQL, Repo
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
    progress = RunProgress(JobList(services.job_list))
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
    job_list: JobList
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
    job_list = progress.job_list
    job_list.run_branch(branch)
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
            admitted = await admission(request, services, checked_issue, copy)
            job_list.finish(
                "admission",
                {
                    "issue": admitted.issue,
                    "settings": admitted.settings,
                    "acceptance": admitted.acceptance,
                    "start": copy.start,
                    "working_copy": copy.path,
                },
            )
            progress.admitted = True
            pull_request = await run_in(request, services, admitted, job_list)
    except (GitError, RoleCommandError) as error:
        if not made:
            # Meets FR-78 for the clone, and FR-428-1 for the checks of the issue,
            # which ran before it.
            reasons = [*checked_issue.reasons, str(error)]
            raise refused(services, reasons) from error
        # Only the removal of the working copy raises them here, once the run has its
        # outcome. So the outcome stands, and the issue stays as it is.
        raise WorkingCopyLeftError(pull_request or error.__context__, error) from error
    return pull_request


@dataclass(frozen=True)
class AdmittedRun:
    """A run the admission phase didn't refuse, with what the admission phase read, and
    the working copy it read it from."""

    issue: Issue
    settings: Settings
    acceptance: AcceptanceTests | None
    working_copy: WorkingCopy


async def run_in(
    request: RunRequest, services: Services, admitted: AdmittedRun, job_list: JobList
) -> PullRequest:
    issue, settings = admitted.issue, admitted.settings
    acceptance, copy = admitted.acceptance, admitted.working_copy
    try:
        # Meets FR-429-1.
        await add_label(services.graphql, request.repo, issue, FACTORY_LABEL)
        job_list.finish("factory_label", {})
        # Meets FR-157.
        await move_parent_issue(services.graphql, request.repo, issue)
        job_list.finish("parent_issue_move", {})
    # The run branch holds no work before the implementation phase, so a run that ends
    # here doesn't put it on GitHub (FR-34).
    except RUN_ENDING_ERRORS as error:
        raise await end_run(services, issue, str(error), None) from error
    except Exception as error:
        await end_run(services, issue, unhandled_reason(error), None)
        raise
    taken = None
    try:
        await move_issue(services.graphql, issue, Moment.RUN_STARTED)
        job_list.finish("issue_move", {})
        if acceptance is not None:
            taken = await take(copy, acceptance)
            job_list.finish("acceptance_commit", {"first_commit": taken.first_commit})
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
                job_list,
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


async def admission(
    request: RunRequest,
    services: Services,
    checked_issue: CheckedIssue,
    copy: WorkingCopy,
) -> AdmittedRun:
    """Runs the admission phase's checks of the project's repo.

    Raises RunRefusedError when one of them, or a check of the issue, refuses the run.
    Each check runs unless it needs one that refused the run (FR-428-1).
    """
    checks = AdmissionChecks(list(checked_issue.reasons))
    settings = await checks.check(read_settings(copy))
    acceptance = await checks.check(acceptance_tests(copy, request.issue_number))
    await checks.check(check_specs(copy))
    # Before the project's targets, which can change the working copy.
    await checks.check(check_default_branch_docs(copy, services.factory_plugin))
    targets = await checks.check(check_targets(copy))
    if isinstance(acceptance, AcceptanceTests) and targets is not Refused.REFUSED:
        await checks.check(check_failing_before_work(copy, acceptance))
    issue = checked_issue.issue
    if (
        checks.reasons
        or issue is None
        or settings is Refused.REFUSED
        or acceptance is Refused.REFUSED
    ):
        raise refused(services, checks.reasons)
    return AdmittedRun(issue, settings, acceptance, copy)


def unhandled_reason(error: Exception) -> str:
    return f"The workflow failed with an error it doesn't handle: {error!r}"


def refused(services: Services, reasons: Sequence[str]) -> RunRefusedError:
    """The error that refuses the run, which gives each of `reasons` (FR-428-1).

    Records the refusal in the run folder.
    """
    error = RunRefusedError("\n\n".join(reasons))
    record_refused(services.run_end, str(error))
    return error


def usage_limit_of(error: Exception) -> UsageLimit | None:
    """The usage limit a job that aborts with `error` ended on, or None when it ended on
    none."""
    if isinstance(error, (RoleFailedError, CommentCheckError)):
        return error.usage_limit
    return None


async def end_run(
    services: Services, issue: Issue, reason: str, usage_limit: UsageLimit | None
) -> RunEndedError:
    """Moves the issue to Needs attention and posts why, records how the run ended in
    the run folder, and hands back the error.

    `usage_limit` is the usage limit the run ends on, or None when it ends on none.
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
