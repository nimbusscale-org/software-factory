"""The comment check in a run, and the implementer's answer to what it flags."""

import dataclasses
import json
from typing import TYPE_CHECKING

from software_factory.git.working_copy import reading_repo
from software_factory.loop.comment_check import (
    COMMENT_CHECK_JOB,
    CommentCheckJob,
    check_comments,
)
from software_factory.loop.messages import flagged_comments_message
from software_factory.loop.run_context import ImplementerAsk, checked, run_implementer

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.loop.comment_check import FlaggedComment
    from software_factory.loop.job_list import JobId
    from software_factory.loop.run_context import ImplementerSession, Kept, RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


async def answer_comment_check(
    context: RunContext, session: ImplementerSession, kept: Kept, work_start: CommitId
) -> RoleOutcome[ImplementerResult]:
    """Runs the comment check on the implementer's work from `work_start` to
    `kept.head` (FR-444-1), and gives the implementer what it flags (FR-444-4).

    Hands back the outcome of the implementer's last result, which passes the check
    step.
    """

    async def comment_check(_: JobId) -> CommentCheckJob:
        async with reading_repo(context.working_copy) as repo:
            flagged = await check_comments(
                context.comment_check_query, repo, work_start, kept.head
            )
        keep_flagged(context.flagged_comments, flagged)
        return CommentCheckJob(flagged)

    job = await context.jobs.run("comment_check", comment_check, COMMENT_CHECK_JOB)
    if not job.flagged:
        return session.outcome
    # Meets TD-3.
    ask = ImplementerAsk(
        session.role, flagged_comments_message(job.flagged), session.outcome
    )
    outcome, changed = await run_implementer(context, kept, ask)
    # An answer that changes no file leaves the work that passed the check step.
    if not changed:
        return outcome
    return await checked(context, session.role, outcome, kept)


def keep_flagged(flagged_list: Path | None, flagged: Sequence[FlaggedComment]) -> None:
    """Adds each flagged comment to the end of the list, one JSON object a line.

    Meets FR-444-7. Does nothing when `flagged_list` is None, which keeps no list.
    """
    if flagged_list is None or not flagged:
        return
    with flagged_list.open("a", encoding="utf-8") as file:
        file.writelines(json.dumps(dataclasses.asdict(f)) + "\n" for f in flagged)
