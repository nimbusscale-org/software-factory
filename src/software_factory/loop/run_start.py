"""The steps of a run between its admission phase and its implementer: the start of a
resume, and the jobs before the implementation phase."""

from typing import TYPE_CHECKING

from software_factory.github.board import Moment, move_issue, move_parent_issue
from software_factory.github.issue import add_label
from software_factory.loop.contract import make, working_copy_folder

if TYPE_CHECKING:
    from software_factory.loop.admission import AdmittedRun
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
        await start_resume(services, admitted)
    if jobs.next_job("factory_label").handed_back is None:
        # Meets FR-429-1.
        await add_label(services.graphql, request.repo, issue, FACTORY_LABEL)
        jobs.finished("factory_label", {})
    if jobs.next_job("parent_issue_move").handed_back is None:
        # Meets FR-157.
        await move_parent_issue(services.graphql, request.repo, issue)
        jobs.finished("parent_issue_move", {})


async def start_resume(services: Services, admitted: AdmittedRun) -> None:
    """Meets FR-381-9, TR-526-1 and TR-381-7, as the resume of a run whose admission
    phase had ended starts."""
    await move_issue(services.graphql, admitted.issue, Moment.RUN_RESUMED)
    await make("setup", working_copy_folder(admitted.working_copy))
