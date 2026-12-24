"""What a resumed run's job list says of the run's work on GitHub."""

from typing import TYPE_CHECKING

from software_factory.git.command import CommitId
from software_factory.loop.job_list import JobListError, from_json

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.loop.job_list import JobList


def last_push(jobs: JobList) -> dict[str, JsonValue]:
    """What the last job that put the run's work on its PR handed back, as the resumed
    run started.

    Raises JobListError when the list held no finish of one.
    """
    last = jobs.last_finish("pull_request")
    if last is None:
        message = "The job list has no finish of opening the run's PR."
        raise JobListError(message)
    return last.handed_back


def last_pushed(jobs: JobList) -> CommitId:
    """The commit that `last_push`'s job pushed."""
    return from_json(CommitId, last_push(jobs).get("commit"))


def commits_on_github(jobs: JobList) -> list[CommitId]:
    """Each last commit of the run branch on GitHub that a finish names, as the resumed
    run started."""
    finishes = [] if jobs.recorded is None else jobs.recorded.finishes.values()
    names = {"pull_request": "commit", "implementer": "run_branch"}
    found = [
        line.handed_back.get(names[line.kind])
        for line in finishes
        if line.kind in names
    ]
    return [from_json(CommitId, commit) for commit in found if commit is not None]
