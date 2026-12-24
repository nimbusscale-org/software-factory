"""The steps of a run between its admission phase and its implementer: the start of a
resume, with the working copy a continuation makes again, and the jobs before the
implementation phase."""

from typing import TYPE_CHECKING

from software_factory.git.working_copy import clone_run_branch
from software_factory.github.board import Moment, move_issue, move_parent_issue
from software_factory.github.issue import add_label
from software_factory.loop.contract import make, working_copy_folder
from software_factory.role_users import remove_as

if TYPE_CHECKING:
    from software_factory.git.command import CommitId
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
) -> CommitId | None:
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
) -> CommitId | None:
    """Meets FR-381-9, TR-526-1 and FR-645-1, as the resume of a run whose admission
    phase had ended starts. `fix_request` is the ID of the fix request the resume
    carries on, or None when it carries on the issue's work.

    Hands back the commit the working copy starts from when the resume made it again
    (TD-744-2), and None when it kept the copy.
    """
    copy = admitted.working_copy
    await move_issue(services.graphql, admitted.issue, Moment.RUN_RESUMED)
    copy_start = None
    if fix_request is not None and jobs.copy_made_for is None:
        copy_start = await make_copy_again(copy, jobs, fix_request)
    await make("setup", working_copy_folder(copy))
    return copy_start


async def make_copy_again(
    copy: WorkingCopy, jobs: JobList, fix_request: str
) -> CommitId:
    """Meets TD-744-2, as a job of the fix request with the ID `fix_request`."""
    jobs.fix_request = fix_request
    # Before the older copy is removed, so a resume after a stop here can tell that the
    # copy isn't whole.
    jobs.copy_started(copy.path)
    await remove_as(copy.user, copy.path)
    start = await clone_run_branch(copy)
    jobs.finished("working_copy", {"commit": start})
    jobs.fix_request = None
    return start
