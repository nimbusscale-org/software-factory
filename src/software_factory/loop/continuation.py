"""The implementer's answers to a run's fix requests."""

from contextlib import suppress
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.fix_requests import fix_request_message
from software_factory.loop.job_list import NoFinishError, from_json
from software_factory.loop.run_context import ImplementerPrompt, checked_answer

if TYPE_CHECKING:
    from software_factory.loop.fix_requests import Continuation
    from software_factory.loop.job_list import JobList
    from software_factory.loop.rounds import IssueWork
    from software_factory.loop.run_context import RunContext


class AnswerNotOnPullRequestError(Exception):
    """The implementer's answer to a fix request passed the check step, and isn't on
    the run's PR."""


async def answer_fix_requests(
    context: RunContext,
    work: IssueWork,
    continuation: Continuation,
    copy_start: CommitId | None,
) -> None:
    """Has the implementer answer the continuation's newest fix request in its own
    session, and runs the check step on the answer (FR-744-3).

    Each earlier fix request's finished jobs first hand back their records (TD-381-6),
    as far as they go (FR-744-12). `copy_start` is the commit the working copy starts
    from when this resume made it again, or None when it kept the copy.

    Raises AnswerNotOnPullRequestError once the answer passes the check step.
    """
    jobs = context.jobs
    prompt = ImplementerPrompt(
        fix_request_message(continuation),
        "a fix request",
        # The copy can hold changes from an earlier continuation that never passed the
        # check step.
        check_in_full=True,
    )
    jobs.finished_only = True
    for earlier in continuation.earlier:
        jobs.fix_request = earlier.id
        work.kept.work_end = recorded_copy_start(jobs) or work.kept.work_end
        # The check step can have failed after its last try there (FR-164).
        with suppress(NoFinishError, CheckStepError):
            await checked_answer(context, work.session, work.kept, prompt)
    jobs.finished_only = False
    jobs.fix_request = continuation.newest.id
    work.kept.work_end = copy_start or recorded_copy_start(jobs) or work.kept.work_end
    await checked_answer(context, work.session, work.kept, prompt)
    message = (
        f"The implementer answered `{jobs.fix_request}`, and its answer passed the"
        " check step. The factory put nothing on the run's PR. The change is in the"
        " run's working copy, on the machine that ran the run."
    )
    raise AnswerNotOnPullRequestError(message)


def recorded_copy_start(jobs: JobList) -> CommitId | None:
    """The commit the working copy made for `jobs.fix_request` starts from, or None when
    the job list held no finish of making one."""
    if not jobs.holds_finish("working_copy"):
        return None
    handed_back = jobs.next_job("working_copy").handed_back
    return (
        None if handed_back is None else from_json(CommitId, handed_back.get("commit"))
    )
