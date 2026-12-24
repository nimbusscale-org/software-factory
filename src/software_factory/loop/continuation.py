"""The implementer's answers to a run's fix requests, and the fix validator's checks of
them."""

from contextlib import suppress
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId
from software_factory.git.working_copy import head
from software_factory.github.pull_request import PullRequestUpdate
from software_factory.loop.answer_messages import fix_request_given_back
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.copies import fix_request_check_copies
from software_factory.loop.fix_checks import AnsweredFindings, validate_fixes
from software_factory.loop.fix_requests import fix_request_given, fix_request_message
from software_factory.loop.job_list import NoFinishError, from_json
from software_factory.loop.review_list import fix_check_entry
from software_factory.loop.rounds import run_record
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    checked_answer,
)

if TYPE_CHECKING:
    from software_factory.github.review_findings import FixRequestFinding
    from software_factory.loop.fix_requests import Continuation
    from software_factory.loop.job_list import JobList
    from software_factory.loop.rounds import IssueWork
    from software_factory.loop.run_context import RunContext
    from software_factory.roles.implementer import ImplementerResult


async def answer_fix_requests(
    context: RunContext,
    work: IssueWork,
    continuation: Continuation,
    copy_start: CommitId | None,
) -> PullRequestUpdate:
    """Has the implementer answer the continuation's newest fix request in its own
    session, and the fix validator check the answer (FR-744-3). Hands back what then
    goes on the run's PR.

    Each earlier fix request's finished jobs first hand back their records (TD-381-6),
    as far as they go (FR-744-12). `copy_start` is the commit the working copy starts
    from when this resume made it again, or None when it kept the copy.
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
                context, work, fix_request_given(continuation, earlier), on_the_pr
            )
    jobs.finished_only = False
    fix_request = fix_request_given(continuation, continuation.newest)
    jobs.fix_request = fix_request.finding_id
    if (start := copy_start or recorded_copy_start(jobs)) is not None:
        on_the_pr = kept.work_end = start
    result = await answer_and_check(context, work, fix_request, on_the_pr)
    return await pull_request_update(context, work, continuation, result)


async def answer_and_check(
    context: RunContext,
    work: IssueWork,
    fix_request: FixRequestFinding,
    on_the_pr: CommitId,
) -> ImplementerResult:
    """Has the implementer answer `fix_request`, and the fix validator check the answer.
    `on_the_pr` is the commit of the PR that the working copy was made from. Hands back
    the implementer's last result."""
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
    last = await validate_fixes(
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
    return last.result


async def pull_request_update(
    context: RunContext,
    work: IssueWork,
    continuation: Continuation,
    result: ImplementerResult,
) -> PullRequestUpdate:
    """What goes on the run's PR once the last check of the answer to the newest fix
    request ends. `result` is the implementer's last one."""
    kept, taken = work.kept, context.taken
    newest = continuation.newest.id
    # Not where the last job's changes end, since every commit in the copy goes on the
    # PR, even one whose job stopped before its finish.
    kept.work_end = await head(context.working_copy)
    record = await run_record(context, kept, work.record.reviewers, result)
    fix_requests = {newest, *(earlier.id for earlier in continuation.earlier)}
    # A fix request that isn't done has no answer of its own, since the newest one took
    # it in (FR-744-22).
    answered = {newest, *continuation.done}
    record = replace(
        record,
        declined=[d for d in record.declined if d.finding_id not in fix_requests],
        fix_requests_to_check=[
            each
            for each in kept.fix_requests.values()
            if each.finding_id in answered
            and each.fix_verdict is not None
            and not each.fix_verdict.accepted
        ],
    )
    put_back = {
        file
        for handed_back in context.jobs.all_handed_back("implementer")
        for file in from_json(list[str], handed_back.get("put_back"))
    }
    declined = kept.declined.get(newest)
    return PullRequestUpdate(
        record=record,
        pull_request=continuation.pull_request,
        fix_request=kept.fix_requests[newest],
        how_fixed=result.how_fixed,
        decline_reason=None if declined is None else declined.reason,
        put_back_acceptance_files=(
            None if taken is None else [f for f in taken.tests.files if f in put_back]
        ),
        starts=[each for each in context.runner.starts if each.fix_request == newest],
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
