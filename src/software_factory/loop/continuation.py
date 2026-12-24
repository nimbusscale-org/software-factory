"""The implementer's answers to a run's fix requests, and the fix validator's checks of
them."""

from contextlib import suppress
from functools import partial
from typing import TYPE_CHECKING

from software_factory.git.working_copy import head
from software_factory.github.review_findings import FixRequestFinding
from software_factory.loop.answer_messages import fix_request_given_back
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.continued_acceptance import take_in
from software_factory.loop.copies import fix_request_check_copies
from software_factory.loop.fix_checks import AnsweredFindings, validate_fixes
from software_factory.loop.fix_requests import fix_request_given, fix_request_message
from software_factory.loop.job_list import NoFinishError
from software_factory.loop.newer_work import newer_work
from software_factory.loop.pull_request_job import recorded_tests
from software_factory.loop.review_list import fix_check_entry
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    checked_answer,
    implementer_role,
)

if TYPE_CHECKING:
    from software_factory.loop.fix_requests import Continuation
    from software_factory.loop.rounds import IssueWork
    from software_factory.loop.run_context import RunContext


class AnswerNotOnPullRequestError(Exception):
    """The last check of the implementer's answer to a fix request ended, and the answer
    isn't on the run's PR. The message says whether the fix validator accepted it."""


async def answer_fix_requests(
    context: RunContext, work: IssueWork, continuation: Continuation
) -> None:
    """Has the implementer answer the continuation's newest fix request in its own
    session, and the fix validator check the answer (FR-744-3).

    Each earlier fix request's finished jobs first hand back their records (TD-381-6),
    as far as they go (FR-744-12).

    Raises AnswerNotOnPullRequestError once the last check of the answer ends.
    """
    jobs, kept = context.jobs, work.kept
    jobs.finished_only = True
    for earlier in continuation.earlier:
        jobs.fix_request = earlier.id
        # The check step can have failed after its last try there (FR-164).
        with suppress(NoFinishError, CheckStepError):
            await answer_and_check(
                context, work, FixRequestFinding(earlier.id, earlier.text)
            )
        # A fix that someone pushed after the last of these jobs is only in the record
        # of putting this fix request's change on the PR.
        pushed = jobs.finish_held("pull_request")
        if pushed is not None:
            context.taken.become(recorded_tests(pushed))
    jobs.finished_only = False
    fix_request = fix_request_given(continuation)
    jobs.fix_request = fix_request.finding_id
    await answer_and_check(
        context, work, fix_request, takes_in_others=bool(continuation.taken_in)
    )
    raise AnswerNotOnPullRequestError(
        not_on_the_pr(kept.fix_requests[fix_request.finding_id])
    )


async def answer_and_check(
    context: RunContext,
    work: IssueWork,
    fix_request: FixRequestFinding,
    *,
    takes_in_others: bool = False,
) -> None:
    """Takes in the acceptance test files, has the implementer answer `fix_request`, and
    has the fix validator check the answer. `takes_in_others` says whether `fix_request`
    holds the text of earlier ones too."""
    kept, on_github = work.kept, context.on_github
    if on_github is None:
        message = "A continuation needs what it found on GitHub."
        raise ValueError(message)
    await take_in(context, on_github)
    session = ImplementerSession(implementer_role(context), work.session.outcome)
    # The files as they were taken in, and other people's commits, aren't the answer's
    # changes.
    kept.work_end = await head(context.working_copy)
    kept.give([fix_request])
    made_again = context.jobs.copy_made_for == fix_request.finding_id
    outcome = await checked_answer(
        context,
        session,
        kept,
        ImplementerPrompt(
            fix_request_message(
                fix_request,
                await newer_work(context, on_github),
                earlier_changes_gone=takes_in_others and made_again,
            ),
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
            on_github.run_branch,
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
