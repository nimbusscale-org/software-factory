"""The implementer's answers to a run's fix requests, and the fix validator's checks of
them."""

from contextlib import suppress
from functools import partial
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId
from software_factory.github.review_findings import FixRequestFinding
from software_factory.loop.answer_messages import fix_request_given_back
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.copies import fix_request_check_copies
from software_factory.loop.fix_checks import AnsweredFindings, validate_fixes
from software_factory.loop.fix_requests import fix_request_given, fix_request_message
from software_factory.loop.job_list import NoFinishError, from_json
from software_factory.loop.review_list import fix_check_entry
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    checked_answer,
)

if TYPE_CHECKING:
    from software_factory.loop.fix_requests import Continuation
    from software_factory.loop.job_list import JobList
    from software_factory.loop.rounds import IssueWork
    from software_factory.loop.run_context import RunContext


class AnswerNotOnPullRequestError(Exception):
    """The last check of the implementer's answer to a fix request ended, and the answer
    isn't on the run's PR. The message says whether the fix validator accepted it."""


async def answer_fix_requests(
    context: RunContext,
    work: IssueWork,
    continuation: Continuation,
    copy_start: CommitId | None,
) -> None:
    """Has the implementer answer the continuation's newest fix request in its own
    session, and the fix validator check the answer (FR-744-3).

    Each earlier fix request's finished jobs first hand back their records (TD-381-6),
    as far as they go (FR-744-12). `copy_start` is the commit the working copy starts
    from when this resume made it again, or None when it kept the copy.

    Raises AnswerNotOnPullRequestError once the last check of the answer ends.
    """
    jobs, kept = context.jobs, work.kept
    # The commit the newest copy was made from, which was the PR's last one on GitHub at
    # that time. An earlier fix request can have made that copy.
    on_the_pr = kept.work_end
    jobs.finished_only = True
    for earlier in continuation.earlier:
        jobs.fix_request = earlier.id
        if (start := recorded_copy_start(jobs)) is not None:
            on_the_pr = kept.work_end = start
        # The check step can have failed after its last try there (FR-164).
        with suppress(NoFinishError, CheckStepError):
            await answer_and_check(
                context, work, FixRequestFinding(earlier.id, earlier.text), on_the_pr
            )
    jobs.finished_only = False
    fix_request = fix_request_given(continuation)
    jobs.fix_request = fix_request.finding_id
    if (start := copy_start or recorded_copy_start(jobs)) is not None:
        on_the_pr = kept.work_end = start
    await answer_and_check(context, work, fix_request, on_the_pr)
    raise AnswerNotOnPullRequestError(
        not_on_the_pr(kept.fix_requests[fix_request.finding_id])
    )


async def answer_and_check(
    context: RunContext,
    work: IssueWork,
    fix_request: FixRequestFinding,
    on_the_pr: CommitId,
) -> None:
    """Has the implementer answer `fix_request`, and the fix validator check the answer.
    `on_the_pr` is the commit of the PR that the working copy was made from."""
    session, kept = work.session, work.kept
    kept.give([fix_request])
    outcome = await checked_answer(
        context,
        session,
        kept,
        ImplementerPrompt(
            fix_request_message(fix_request),
            "a fix request",
            # The copy can hold changes from an earlier continuation that never passed
            # the check step.
            check_in_full=True,
        ),
    )
    fix_request_id = fix_request.finding_id
    await validate_fixes(
        context,
        ImplementerSession(session.role, outcome),
        kept,
        AnsweredFindings(
            [fix_request],
            fix_request_given_back(fix_request_id),
            "a fix request",
            on_the_pr,
            partial(fix_request_check_copies, context.copies, fix_request_id),
            partial(fix_check_entry, fix_request=fix_request_id),
            every_change=True,
        ),
    )


def not_on_the_pr(fix_request: FixRequestFinding) -> str:
    """Why a continuation ended whose `fix_request` has its last verdict."""
    verdict = fix_request.fix_verdict
    accepted, reason = "The fix validator accepted the answer.", ""
    if verdict is not None and not verdict.accepted:
        accepted = (
            "The fix validator didn't accept the answer, even after it gave the fix"
            " request back to the implementer once."
        )
        reason = f"\n\nWhat to check: {verdict.reason}"
    return (
        f"The implementer answered `{fix_request.finding_id}`, and its answer passed"
        f" the check step. {accepted} The factory put nothing on the run's PR. The"
        " change is in the run's working copy, on the machine that ran the run."
        f"{reason}"
    )


def recorded_copy_start(jobs: JobList) -> CommitId | None:
    """The commit the working copy made for `jobs.fix_request` starts from, or None when
    the job list held no finish of making one."""
    if not jobs.holds_finish("working_copy"):
        return None
    handed_back = jobs.next_job("working_copy").handed_back
    return (
        None if handed_back is None else from_json(CommitId, handed_back.get("commit"))
    )
