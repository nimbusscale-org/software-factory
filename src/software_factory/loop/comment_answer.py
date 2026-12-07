"""The comment check in a run, and the implementer's answer to what it flags."""

import dataclasses
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from software_factory.git.working_copy import reading_repo
from software_factory.loop.comment_check import FlaggedComment, check_comments
from software_factory.loop.messages import flagged_comments_message
from software_factory.loop.run_context import (
    ImplementerCall,
    apply_implementer_job,
    checked,
    implementer_job,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.loop.job_list import JobId
    from software_factory.loop.run_context import ImplementerSession, Kept, RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


@dataclass(frozen=True)
class CommentCheckJob:
    """What one run of the comment check hands back (TD-381-4)."""

    flagged: list[FlaggedComment]


COMMENT_CHECK_JOB = TypeAdapter(CommentCheckJob)


async def answer_comment_check(
    context: RunContext, session: ImplementerSession, kept: Kept, work_start: CommitId
) -> RoleOutcome[ImplementerResult]:
    """Runs the comment check on the implementer's work from `work_start` to the
    working copy's last commit (FR-444-1), and gives the implementer what it flags
    (FR-444-4).

    Hands back the outcome of the implementer's last result, which passes the check
    step.
    """
    copy = context.working_copy
    work_end = kept.head

    async def job(_: JobId) -> CommentCheckJob:
        async with reading_repo(copy) as repo:
            flagged = await check_comments(
                context.comment_check_query, repo, work_start, work_end
            )
        keep_flagged(context.flagged_comments, flagged)
        return CommentCheckJob(flagged)

    flagged = (await context.jobs.run("comment_check", job, COMMENT_CHECK_JOB)).flagged
    if not flagged:
        return session.outcome
    # Meets TD-3.
    call = ImplementerCall(
        session.role, flagged_comments_message(flagged), session.outcome
    )
    implementer = await implementer_job(context, kept, call)
    outcome = apply_implementer_job(context, kept, implementer)
    # An answer that changes no file leaves the work that passed the check step.
    if implementer.commit is None:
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
