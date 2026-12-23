"""Runs a run's admission phase in a new clone, and removes a run's copies once it's
over."""

from typing import TYPE_CHECKING

from software_factory.git.command import GitError
from software_factory.git.working_copy import clone_working_copy, run_branch_name
from software_factory.loop.admission import (
    RunRefusedError,
    admission,
    admission_handed_back,
    refused,
)
from software_factory.loop.copies import empty_copies, working_copy_path
from software_factory.loop.issue_rules import check_issue
from software_factory.loop.progress import ADMISSION_PHASE
from software_factory.role_users import RoleCommandError, remove_as

if TYPE_CHECKING:
    from software_factory.github.pull_request import PullRequest
    from software_factory.loop.admission import AdmittedRun
    from software_factory.loop.job_list import JobList
    from software_factory.loop.progress import Progress
    from software_factory.loop.run import RunRequest, Services


class CopiesLeftError(Exception):
    """The run is over, and then the removal of its copies failed.

    `outcome` is how the run ended: its PR, or the error it ended with.
    """

    def __init__(self, outcome: PullRequest | BaseException, error: Exception) -> None:
        super().__init__(f"The run's copies weren't removed: {error}")
        self.outcome = outcome


async def admit(
    request: RunRequest, services: Services, jobs: JobList, progress: Progress
) -> AdmittedRun:
    """Runs the admission phase in a new clone, and adds its finish to the job list.

    Raises RunRefusedError when it refuses the run, once the run's copies are removed.
    """
    with progress.job(ADMISSION_PHASE, when_it_fails="Refused the run.") as end:
        try:
            admitted = await admit_in_new_clone(request, services, jobs)
        except (RunRefusedError, CopiesLeftError) as error:
            outcome = error.outcome if isinstance(error, CopiesLeftError) else error
            if isinstance(outcome, RunRefusedError) and outcome.settings is not None:
                # Meets FR-745-8 for the line that says the phase ended.
                progress.kept.time_zone = outcome.settings.time_zone
            raise
        progress.admitted(admitted.issue.id, admitted.settings.time_zone)
        end("Passed.")
        jobs.finished("admission", admission_handed_back(admitted))
        return admitted


async def admit_in_new_clone(
    request: RunRequest, services: Services, jobs: JobList
) -> AdmittedRun:
    checked_issue = await check_issue(
        services.graphql, request.repo, request.issue_number
    )
    repo = request.repo
    path = working_copy_path(services.copies, repo)
    implementer = services.role_users.implementer
    if jobs.recorded is None:
        branch = run_branch_name(request.issue_number, request.started_at)
        jobs.run_branch(branch)
    else:
        # Meets FR-381-3.
        branch = jobs.recorded.run_branch
    try:
        # A resumed run's stopped admission phase can have left a working copy where
        # the clone goes, half made.
        await remove_as(implementer, path)
        copy = await clone_working_copy(
            services.remote(repo), branch, path, implementer
        )
    except (GitError, RoleCommandError, OSError) as error:
        # Meets FR-78 for the clone, and FR-428-1 for the checks of the issue, which
        # ran before it.
        reasons = [*checked_issue.reasons, str(error)]
        refusal = refused(services, reasons)
        await remove_copies(services, refusal)
        raise refusal from error
    try:
        return await admission(request, services, checked_issue, copy)
    except Exception as error:
        # A run that never got through its admission phase counts as refused.
        await remove_copies(services, error)
        raise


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
