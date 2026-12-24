"""The steps of a run between its admission phase and its implementer: the start of a
resume, with the working copy a continuation goes on in, and the jobs before the
implementation phase."""

from typing import TYPE_CHECKING

from software_factory.git.run_branch import (
    MergeFailedError,
    clone_run_branch,
    fetch,
    fetch_missing,
    merge,
)
from software_factory.github.board import Moment, move_issue, move_parent_issue
from software_factory.github.issue import add_label
from software_factory.loop.contract import make, working_copy_folder
from software_factory.loop.pushes import commits_on_github
from software_factory.role_users import remove_as

if TYPE_CHECKING:
    from software_factory.git.run_branch import OnGitHub
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.admission import AdmittedRun
    from software_factory.loop.fix_requests import Continuation
    from software_factory.loop.job_list import JobList
    from software_factory.loop.run import RunRequest, Services

FACTORY_LABEL = "factory"


async def before_implementation(
    request: RunRequest, services: Services, admitted: AdmittedRun, jobs: JobList
) -> None:
    """The start of a resume of a run whose admission phase had ended, and whose
    implementation phase hadn't started, then the jobs before the implementation
    phase."""
    issue = admitted.issue
    if admitted.before_resume and not jobs.holds_finish("issue_move"):
        await start_resume(services, admitted, jobs)
    if jobs.next_job("factory_label").handed_back is None:
        # Meets FR-429-1.
        await add_label(services.graphql, request.repo, issue, FACTORY_LABEL)
        jobs.finished("factory_label", {})
    if jobs.next_job("parent_issue_move").handed_back is None:
        # Meets FR-157.
        await move_parent_issue(services.graphql, request.repo, issue)
        jobs.finished("parent_issue_move", {})


async def resume_in_phase(
    services: Services,
    admitted: AdmittedRun,
    jobs: JobList,
    continuation: Continuation | None,
) -> OnGitHub | None:
    """The start of a resume of a run whose implementation phase had started. Hands back
    what `start_resume` does. A run that opened its PR and has no `continuation` keeps
    the issue's status (FR-381-9)."""
    if continuation is not None:
        return await start_resume(services, admitted, jobs, continuation.newest.id)
    if not jobs.holds_finish("pull_request"):
        await start_resume(services, admitted, jobs)
    return None


async def start_resume(
    services: Services,
    admitted: AdmittedRun,
    jobs: JobList,
    fix_request: str | None = None,
) -> OnGitHub | None:
    """Meets FR-381-9, TR-526-1 and FR-645-1, as the resume of a run whose admission
    phase had ended starts. `fix_request` is the ID of the fix request the resume
    carries on, or None when it carries on the issue's work.

    Hands back what a continuation found on GitHub, and None for the issue's work.
    """
    copy = admitted.working_copy
    await move_issue(services.graphql, admitted.issue, Moment.RUN_RESUMED)
    on_github = None
    if fix_request is not None:
        on_github = await bring_copy_up_to_date(copy, jobs, fix_request)
        # Someone can have rewritten the run branch, and the run goes by commits that
        # it had before.
        await fetch_missing(copy, commits_on_github(jobs))
    await make("setup", working_copy_folder(copy))
    return on_github


async def bring_copy_up_to_date(
    copy: WorkingCopy, jobs: JobList, fix_request: str
) -> OnGitHub:
    """Has the working copy hold each commit the run branch has on GitHub (TR-744-3),
    in the copy a stopped continuation left, or in one made again (TD-744-2).

    Raises MergeFailedError when the merge into a kept copy fails and `fix_request`
    isn't new.
    """
    if jobs.copy_made_for is None:
        return await make_copy_again(copy, jobs, fix_request)
    on_github = await fetch(copy)
    try:
        await merge(copy, on_github.run_branch)
    except MergeFailedError:
        # A fix request with a job in the list isn't new, and the copy can then hold the
        # implementer's answer to it.
        if jobs.held_job_of(fix_request):
            raise
        return await make_copy_again(copy, jobs, fix_request)
    return on_github


async def make_copy_again(
    copy: WorkingCopy, jobs: JobList, fix_request: str
) -> OnGitHub:
    """Meets TD-744-2, as a job of the fix request with the ID `fix_request`."""
    jobs.fix_request = fix_request
    # Before the older copy is removed, so a resume after a stop here can tell that the
    # copy isn't whole.
    jobs.copy_started(copy.path)
    await remove_as(copy.user, copy.path)
    on_github = await clone_run_branch(copy)
    jobs.finished("working_copy", {"commit": on_github.run_branch})
    jobs.fix_request = None
    return on_github
