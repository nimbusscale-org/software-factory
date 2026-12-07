"""The comment check in a run, and the implementer's answer to what it flags."""

import dataclasses
import json
from typing import TYPE_CHECKING

from software_factory.git.working_copy import reading_repo
from software_factory.loop.comment_check import FlaggedComment, check_comments
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import flagged_comments_message
from software_factory.loop.model_call_list import add_model_calls
from software_factory.loop.run_context import checked, implementer_job

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.loop.run_context import ImplementerSession, Kept, RunContext
    from software_factory.roles.implementer import ImplementerResult
    from software_factory.roles.run import RoleOutcome


async def answer_comment_check(
    context: RunContext, session: ImplementerSession, kept: Kept, work_start: CommitId
) -> RoleOutcome[ImplementerResult]:
    """Runs the comment check on the implementer's work from `work_start` to the end of
    its last job (FR-444-1), and gives the implementer what it flags (FR-444-4).

    Hands back the outcome of the implementer's last result, which passes the check
    step.
    """
    flagged = await comment_check(context, work_start, kept.work_end)
    if not flagged:
        return session.outcome
    outcome, made = await implementer_job(
        context, kept, session, flagged_comments_message(flagged)
    )
    # An answer that changes no file leaves the work that passed the check step.
    if made is None:
        return outcome
    return await checked(context, session.role, outcome, kept)


async def comment_check(
    context: RunContext, work_start: CommitId, work_end: CommitId
) -> list[FlaggedComment]:
    """The comments the comment check flags in the work from `work_start` to
    `work_end`, or the ones its finish in a resumed run's job list holds."""
    job = context.jobs.next_job("comment_check")
    if job.handed_back is not None:
        return from_json(list[FlaggedComment], job.handed_back.get("flagged"))
    async with reading_repo(context.working_copy) as repo:
        checked_comments = await check_comments(
            context.comment_check_query, repo, work_start, work_end
        )
    flagged = checked_comments.flagged
    keep_flagged(context.flagged_comments, flagged)
    if checked_comments.models is not None:
        add_model_calls(
            context.model_call_list, "comment_check", checked_comments.models
        )
    context.jobs.finished("comment_check", {"flagged": [as_json(f) for f in flagged]})
    return flagged


def keep_flagged(flagged_list: Path | None, flagged: Sequence[FlaggedComment]) -> None:
    """Adds each flagged comment to the end of the list, one JSON object a line.

    Meets FR-444-7. Does nothing when `flagged_list` is None, which keeps no list.
    """
    if flagged_list is None or not flagged:
        return
    with flagged_list.open("a", encoding="utf-8") as file:
        file.writelines(json.dumps(dataclasses.asdict(f)) + "\n" for f in flagged)
