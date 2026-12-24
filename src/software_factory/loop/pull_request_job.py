"""Opening the run's PR, as one job of the run."""

from typing import TYPE_CHECKING

from software_factory.git.working_copy import push
from software_factory.github.api import GitHubError
from software_factory.github.changes import GitHubChange
from software_factory.github.pull_request import (
    OpenedPullRequest,
    OpenedPullRequestError,
    PullRequest,
    open_pull_request,
)
from software_factory.loop.acceptance import TakenTests
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.own_work import own_files
from software_factory.loop.run_end import RecordedChange, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pydantic import JsonValue

    from software_factory.git.command import CommitId
    from software_factory.github.api import Repo
    from software_factory.github.pull_request import RunRecord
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
    job = context.jobs.next_job("pull_request")
    if job.handed_back is not None:
        context.taken.become(recorded_tests(job.handed_back))
        return recorded_pull_request(job.handed_back)
    pushed = await push(context.working_copy)
    try:
        opened = await open_pull_request(
            services.graphql, repo, record, services.factory_version
        )
    except OpenedPullRequestError as error:
        await finished(context, pushed, error.pull_request, error.changes)
        raise
    await finished(context, pushed, opened.pull_request, opened.changes)
    return opened


async def finished(
    context: RunContext,
    pushed: CommitId,
    pull_request: PullRequest,
    changes: Sequence[GitHubChange],
) -> None:
    own = sorted(await own_files(context))
    context.taken.run_branch = pushed
    context.jobs.finished(
        "pull_request",
        {
            "pull_request": as_json(pull_request),
            "commit": pushed,
            "changes": [as_json(change) for change in recorded(changes)],
            "taken": as_json(context.taken),
            "own_files": as_json(own),
        },
    )


def recorded_tests(handed_back: dict[str, JsonValue]) -> TakenTests:
    """The acceptance test files as they stood once the job had pushed the run's
    work."""
    return from_json(TakenTests, handed_back.get("taken"))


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
