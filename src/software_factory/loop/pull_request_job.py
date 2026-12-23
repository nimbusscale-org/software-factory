"""Opening the run's PR, as one job of the run."""

from typing import TYPE_CHECKING

from software_factory.git.working_copy import head, push
from software_factory.github.api import GitHubError
from software_factory.github.changes import GitHubChange
from software_factory.github.pull_request import (
    OpenedPullRequest,
    OpenedPullRequestError,
    PullRequest,
    open_pull_request,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.run_end import RecordedChange, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic import JsonValue

    from software_factory.git.command import CommitId
    from software_factory.github.api import Repo
    from software_factory.github.pull_request import RunRecord
    from software_factory.loop.job_list import JobList
    from software_factory.loop.run import Services
    from software_factory.loop.run_context import RunContext


async def pull_request_job(
    services: Services, repo: Repo, context: RunContext, record: RunRecord
) -> OpenedPullRequest:
    """Pushes the run branch and opens the run's PR (FR-15).

    In a resumed run whose job list holds the job's finish, hands back the PR and the
    changes its record holds, and pushes and opens nothing (TD-381-6). It then raises
    no OpenedPullRequestError for a change that failed, since the job is over, and each
    change says whether it got through.
    """
    copy, jobs = context.working_copy, context.jobs
    job = jobs.next_job("pull_request")
    if job.handed_back is not None:
        return recorded_pull_request(job.handed_back)
    await push(copy)
    pushed = await head(copy)
    try:
        opened = await open_pull_request(
            services.graphql, repo, record, services.factory_version
        )
    except OpenedPullRequestError as error:
        finished(jobs, error.pull_request, pushed, error.changes)
        raise
    finished(jobs, opened.pull_request, pushed, opened.changes)
    return opened


def finished(
    jobs: JobList,
    pull_request: PullRequest,
    pushed: CommitId,
    changes: Sequence[GitHubChange],
) -> None:
    jobs.finished(
        "pull_request",
        {
            "pull_request": as_json(pull_request),
            "commit": pushed,
            "changes": [as_json(change) for change in recorded(changes)],
        },
    )


def recorded_pull_request(handed_back: dict[str, JsonValue]) -> OpenedPullRequest:
    changes = from_json(list[RecordedChange], handed_back.get("changes"))
    return OpenedPullRequest(
        from_json(PullRequest, handed_back.get("pull_request")),
        [
            GitHubChange(
                each.change, None if each.error is None else GitHubError(each.error)
            )
            for each in changes
        ],
    )
