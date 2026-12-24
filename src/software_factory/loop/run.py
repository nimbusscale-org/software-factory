import asyncio
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from software_factory.git.working_copy import Remote
from software_factory.github.board import (
    Moment,
    end_without_pr,
    move_issue,
)
from software_factory.github.changes import GitHubChangesError
from software_factory.github.pull_request import (
    OpenedPullRequestError,
    PullRequest,
    transcripts_line,
)
from software_factory.loop.acceptance import TakenTests, take_once
from software_factory.loop.admission import (
    AdmittedRun,
    RunRefusedError,
    admitted_before_resume,
)
from software_factory.loop.admission_phase import (
    CopiesLeftError,
    admit,
    remove_copies,
)
from software_factory.loop.continuation import answer_fix_requests
from software_factory.loop.fix_requests import continuation_of, continued_pr
from software_factory.loop.issue_rules import check_issue
from software_factory.loop.job_list import JobList, JobListError, resumed_job_list
from software_factory.loop.progress import (
    Progress,
    new_progress,
    resumed_progress,
)
from software_factory.loop.pull_request_job import pull_request_job
from software_factory.loop.rounds import work_and_rounds
from software_factory.loop.run_context import RunContext
from software_factory.loop.run_end import (
    Ending,
    record_ended,
    record_last_update,
    record_on_pr,
    record_refused,
)
from software_factory.loop.run_errors import (
    RUN_ENDING_ERRORS,
    ending_of,
    unhandled_reason,
)
from software_factory.loop.run_start import before_implementation, resume_in_phase
from software_factory.loop.work_on_github import with_work_on_github
from software_factory.role_users import SFE_ROLE_USERS, RoleUsers
from software_factory.roles.definition import STANDARDS_PLUGIN
from software_factory.roles.issue_tool import github_issue_tool

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from software_factory.github.api import GraphQL, Repo
    from software_factory.github.issue import Issue
    from software_factory.roles.run import Query, RoleRunner


class RunEndedError(Exception):
    """The run ended without a PR, or its continuation ended with its change not on the
    run's PR.

    The message says why, in words for the owner. When GitHub fails as the run ends,
    the message says that too, since the issue may then not say why. `pull_request` is
    the URL of the run's PR when a continuation ended, or None otherwise.
    """

    def __init__(self, message: str, pull_request: str | None = None) -> None:
        super().__init__(message)
        self.pull_request = pull_request


@dataclass(frozen=True)
class RunRequest:
    repo: Repo
    issue_number: int
    started_at: datetime
    # Whether to carry on the run whose job list is at `Services.job_list`, in place of
    # starting a new run.
    resume: bool = False


def utc_now() -> datetime:
    return datetime.now(UTC)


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
    # The run folder's list of what the model calls of each job done by code used and
    # cost (FR-591-1), or None to keep no list.
    model_call_list: Path | None = None
    # The file in the run folder that records how the run ended (FR-429-2), or None to
    # keep no record.
    run_end: Path | None = None
    # The run folder's job list (TD-381-4), or None to keep no list.
    job_list: Path | None = None
    # The run folder's progress file, or None to keep no file and post no progress
    # comment.
    progress: Path | None = None
    # The run folder's fix requests, or None when there's no such file to read. A path
    # with no file at it holds none.
    fix_requests: Path | None = None
    # Gives the current time, for when each job of the run's progress starts and ends.
    clock: Callable[[], datetime] = utc_now
    # The users the roles run as (TD-32).
    role_users: RoleUsers = SFE_ROLE_USERS
    # The folder of the standards plugin, which holds the doc check script.
    standards_plugin: Path = STANDARDS_PLUGIN


def github_remote(repo: Repo, token: str) -> Remote:
    return Remote(url=f"https://github.com/{repo}.git", token=token)


async def run(request: RunRequest, services: Services) -> PullRequest:
    """Meets FR-1, and FR-381-2 for a resumed run (TD-381-6). Hands back the run's PR.

    Raises RunRefusedError when the run doesn't start, RunEndedError when it ends
    without a PR, or with a continuation's change not on it, OpenedPullRequestError
    when its work is on its PR and a request after that failed, and CopiesLeftError
    when its copies aren't removed after a PR or a refusal.
    """
    kept = (
        resumed_progress(services.progress, request.started_at)
        if request.resume
        else new_progress(request.started_at)
    )
    progress = Progress(services.graphql, services.clock, services.progress, kept)
    if request.resume:
        progress.changed()
    try:
        pull_request = await run_from_start(request, services, progress)
    except Exception as error:
        outcome = error.outcome if isinstance(error, CopiesLeftError) else error
        if (
            progress.issue_id is None
            and isinstance(outcome, Exception)
            and not isinstance(outcome, (RunRefusedError, RunEndedError))
        ):
            # An error the workflow doesn't handle kept the run from starting, so the
            # record counts the run as refused.
            record_refused(services.run_end, unhandled_reason(outcome))
        update = await progress.run_ended(
            how_it_ended(outcome, progress.continued_pull_request)
        )
        record_last_update(services.run_end, update)
        raise
    except asyncio.CancelledError:
        # Ctrl-C cancels the run. Meets FR-745-12.
        update = await progress.run_ended("**Run stopped before it ended.**")
        record_last_update(services.run_end, update)
        raise
    update = await progress.run_ended(how_it_ended(pull_request))
    record_last_update(services.run_end, update)
    return pull_request


def how_it_ended(
    outcome: PullRequest | BaseException, continued: str | None = None
) -> str:
    """How the run ended, for its progress comment (FR-745-4). `continued` is the URL
    of the run's PR while a continuation goes, or None in any other run."""
    match outcome:
        case PullRequest():
            return f"**Run {outcome.run_did}:** {outcome.url}"
        case OpenedPullRequestError():
            return how_it_ended(outcome.pull_request)
        case Exception() if not isinstance(outcome, (RunRefusedError, RunEndedError)):
            reason = unhandled_reason(outcome)
        case _:
            reason = str(outcome)
    first_line = next((line for line in reason.splitlines() if line.strip()), "")
    url = outcome.pull_request if isinstance(outcome, RunEndedError) else continued
    if url is None:
        return f"**Run ended without a PR:** {first_line}"
    return (
        "**Continuation ended before its change was on the run's PR:**"
        f" {first_line}\n\nThe run's PR: {url}"
    )


async def run_from_start(
    request: RunRequest, services: Services, progress: Progress
) -> PullRequest:
    jobs = await job_list(request, services)
    admission_job = jobs.next_job("admission")
    if jobs.recorded is None or admission_job.handed_back is None:
        admitted = await admit(request, services, jobs, progress)
    else:
        try:
            admitted = admitted_before_resume(
                admission_job.handed_back,
                services.remote(request.repo),
                jobs.recorded.run_branch,
                services.role_users.implementer,
            )
        except JobListError as error:
            raise await job_list_ended(request, services, error) from error
    # Only once the job list holds the phase's finish, since a run counts as refused
    # until then.
    progress.admitted(admitted.issue.id, admitted.settings.time_zone)
    try:
        pull_request = await run_in(
            request, services, admitted, RunRecords(jobs, progress)
        )
    except Exception as error:
        # A run that ends without a PR after its admission phase keeps its copies, as
        # does one whose continuation's change isn't on the PR (TR-524-2).
        if isinstance(error, OpenedPullRequestError):
            await remove_copies(services, error)
        raise
    await remove_copies(services, pull_request)
    return pull_request


async def job_list(request: RunRequest, services: Services) -> JobList:
    """The run folder's job list, which a resumed run reads first.

    Raises RunEndedError when a resumed run's job list is missing, doesn't fit its
    schema, or names no run branch.
    """
    if not request.resume:
        return JobList(services.job_list)
    try:
        return resumed_job_list(services.job_list)
    except JobListError as error:
        raise await job_list_ended(request, services, error) from error


async def job_list_ended(
    request: RunRequest, services: Services, error: JobListError
) -> RunEndedError:
    """Ends a resumed run whose job list `error` is about, and hands back the error
    the run ends with."""
    # It ends as a run past its admission phase (FR-13, FR-14), which keeps its copies,
    # since the job list can't say whether the phase had ended.
    checked_issue = await check_issue(
        services.graphql, request.repo, request.issue_number
    )
    if checked_issue.issue is None:
        record_ended(services.run_end, Ending(str(error)), [])
        return RunEndedError(str(error))
    return await end_run(services, checked_issue.issue, Ending(str(error)))


@dataclass(frozen=True)
class RunRecords:
    """What a run writes down as its jobs go."""

    jobs: JobList
    progress: Progress


async def run_in(
    request: RunRequest,
    services: Services,
    admitted: AdmittedRun,
    records: RunRecords,
) -> PullRequest:
    jobs = records.jobs
    issue, settings = admitted.issue, admitted.settings
    acceptance, copy = admitted.acceptance, admitted.working_copy
    # A resume of a run that was in its implementation phase starts in it, so a run with
    # no PR that ends as it starts puts the stopped run's work on GitHub (FR-34).
    resumed_in_phase = admitted.before_resume and jobs.holds_finish("issue_move")
    continuation = None
    try:
        continuation = continuation_of(services.fix_requests, jobs)
        records.progress.continued_pull_request = continued_pr(continuation)
        await before_implementation(request, services, admitted, jobs)
    # Before the implementation phase, the run branch holds no work, so a run that ends
    # here doesn't put it on GitHub (FR-34). Fix requests that don't fit their schema
    # end a continuation here too, which leaves the run branch on GitHub as it was
    # (FR-744-11).
    except RUN_ENDING_ERRORS as error:
        raise await end_run(services, issue, ending_of(error, continuation)) from error
    except Exception as error:
        await end_run(services, issue, ending_of(error, continuation))
        raise
    taken = TakenTests()
    try:
        if jobs.next_job("issue_move").handed_back is None:
            await move_issue(services.graphql, issue, Moment.RUN_STARTED)
            jobs.finished("issue_move", {})
        if acceptance is not None:
            taken = await take_once(copy, acceptance, jobs)
        on_github = None
        if resumed_in_phase:
            on_github = await resume_in_phase(services, admitted, jobs, continuation)
        runner = services.runner.telling(jobs)
        runner.copy_made_for = jobs.copy_made_for
        context = RunContext(
            issue,
            copy,
            settings,
            runner,
            services.role_users,
            services.run_folder_name,
            services.review_list,
            taken,
            github_issue_tool(services.graphql, request.repo),
            services.standards_plugin,
            services.comment_check_query,
            services.flagged_comments,
            services.model_call_list,
            jobs,
            services.copies,
            records.progress,
            on_github,
        )
        work = await work_and_rounds(context)
        opened = await pull_request_job(services, request.repo, context, work.record)
        if continuation is not None:
            update = await answer_fix_requests(context, work, continuation)
            opened = await pull_request_job(services, request.repo, context, update)
    except OpenedPullRequestError as error:
        record_on_pr(services.run_end, error.pull_request, error.changes)
        raise
    except RUN_ENDING_ERRORS as error:
        ending = await with_work_on_github(copy, ending_of(error, continuation), taken)
        raise await end_run(services, issue, ending) from error
    except Exception as error:
        ending = await with_work_on_github(copy, ending_of(error, continuation), taken)
        await end_run(services, issue, ending)
        raise
    record_on_pr(services.run_end, opened.pull_request, opened.changes)
    return opened.pull_request


async def end_run(services: Services, issue: Issue, ending: Ending) -> RunEndedError:
    """Moves the issue to Needs attention and posts why, records how the run ended in
    the run folder, and hands back the error."""
    # Meets FR-43.
    url = ending.pull_request
    reason = f"{ending.reason}\n\n{transcripts_line(services.run_folder_name)}"
    try:
        changes = await end_without_pr(services.graphql, issue, reason, url)
    except GitHubChangesError as error:
        # Meets FR-161.
        ended = RunEndedError(f"{reason}\n\n{error}", url)
        changes = error.changes
    else:
        ended = RunEndedError(reason, url)
    record_ended(services.run_end, replace(ending, reason=str(ended)), changes)
    return ended
