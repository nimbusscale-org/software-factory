"""The implementer's answers to a run's fix requests, and the fix validator's checks of
them."""

from contextlib import suppress
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from software_factory.git.working_copy import head
from software_factory.github.pull_request import PullRequestUpdate
from software_factory.loop.answer_messages import fix_request_given_back
from software_factory.loop.check_step import CheckStepError
from software_factory.loop.continued_acceptance import take_in
from software_factory.loop.copies import fix_request_check_copies
from software_factory.loop.fix_checks import AnsweredFindings, validate_fixes
from software_factory.loop.fix_requests import fix_request_given, fix_request_message
from software_factory.loop.job_list import NoFinishError, from_json
from software_factory.loop.pull_request_job import recorded_tests
from software_factory.loop.review_list import fix_check_entry
from software_factory.loop.rounds import run_record
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    checked_answer,
    implementer_role,
)

if TYPE_CHECKING:
    from software_factory.github.review_findings import FixRequestFinding
    from software_factory.loop.fix_requests import Continuation
    from software_factory.loop.rounds import IssueWork
    from software_factory.loop.run_context import RunContext
    from software_factory.roles.implementer import ImplementerResult


async def answer_fix_requests(
    context: RunContext, work: IssueWork, continuation: Continuation
) -> PullRequestUpdate:
    """Has the implementer answer the continuation's newest fix request in its own
    session, and the fix validator check the answer (FR-744-3). Hands back what then
    goes on the run's PR.

    Each earlier fix request's finished jobs first hand back their records (TD-381-6),
    as far as they go (FR-744-12).
    """
    jobs = context.jobs
    jobs.finished_only = True
    for earlier in continuation.earlier:
        jobs.fix_request = earlier.id
        # The check step can have failed after its last try there (FR-164).
        with suppress(NoFinishError, CheckStepError):
            await answer_and_check(
                context, work, fix_request_given(continuation, earlier)
            )
        # A fix that someone pushed after the last of these jobs is only in the record
        # of putting this fix request's change on the PR.
        pushed = jobs.finish_held("pull_request")
        if pushed is not None:
            context.taken.become(recorded_tests(pushed))
    jobs.finished_only = False
    fix_request = fix_request_given(continuation, continuation.newest)
    jobs.fix_request = fix_request.finding_id
    result = await answer_and_check(context, work, fix_request)
    return await pull_request_update(context, work, continuation, result)


async def answer_and_check(
    context: RunContext,
    work: IssueWork,
    fix_request: FixRequestFinding,
) -> ImplementerResult:
    """Takes in the acceptance test files, has the implementer answer `fix_request`, and
    has the fix validator check the answer. Hands back the implementer's last result."""
    kept, on_github = work.kept, context.on_github
    if on_github is None:
        message = "A continuation needs what it found on GitHub."
        raise ValueError(message)
    await take_in(context, on_github)
    session = ImplementerSession(implementer_role(context), work.session.outcome)
    # The files as they were taken in, and other people's commits, aren't the answer's
    # changes.
    kept.work_end = await head(context.working_copy)
    kept.told_of = None
    kept.give([fix_request])
    made_again = context.jobs.copy_made_for == fix_request.finding_id
    outcome = await checked_answer(
        context,
        session,
        kept,
        ImplementerPrompt(
            fix_request_message(
                fix_request,
                # With one text, it takes in no earlier fix request.
                earlier_changes_gone=len(fix_request.texts) > 1 and made_again,
            ),
            "a fix request",
            # The acceptance test files can have changed, or the copy can hold changes
            # from an earlier continuation that never passed the check step.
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
            on_github.run_branch,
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
    # The copy can hold a later commit than `work_end`, from a job that stopped before
    # its finish.
    kept.work_end = await head(context.working_copy)
    record = await run_record(context, kept, work.record.reviewers, result)
    fix_requests = {newest, *(earlier.id for earlier in continuation.earlier)}
    # An earlier fix request that isn't in `done` has no answer of its own, since a
    # later one took it in (FR-744-22).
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
            # Not each file in `put_back`, since someone can have changed one after its
            # job (FR-744-19).
            [f for f in taken.changed_files() if f in put_back] if taken.files else None
        ),
        starts=[each for each in context.runner.starts if each.fix_request == newest],
    )
