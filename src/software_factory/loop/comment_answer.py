"""The comment check in a run, and the implementer's answer to what it flags."""

import dataclasses
import json
from typing import TYPE_CHECKING

from software_factory.git.working_copy import reading_repo
from software_factory.loop.comment_check import FlaggedComment, check_comments
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import flagged_comments_message
from software_factory.loop.model_call_list import ModelCalls, add_model_calls
from software_factory.loop.progress import COMMENT_CHECK, counted
from software_factory.loop.run_context import (
    ImplementerPrompt,
    ImplementerSession,
    checked,
    implementer_job,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.loop.run_context import Kept, RunContext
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
        context,
        kept,
        session,
        ImplementerPrompt(flagged_comments_message(flagged), "the comment check"),
    )
    return await checked(
        context,
        ImplementerSession(session.role, outcome),
        kept,
        changed_files=made is not None,
    )


async def comment_check(
    context: RunContext, work_start: CommitId, work_end: CommitId
) -> list[FlaggedComment]:
    """The comments the comment check flags in the work from `work_start` to
    `work_end`, or the ones its finish in a resumed run's job list holds."""
    job = context.jobs.next_job("comment_check")
    if job.handed_back is not None:
        return from_json(list[FlaggedComment], job.handed_back.get("flagged"))
    calls = ModelCalls(context.comment_check_query)
    with context.progress.job(COMMENT_CHECK) as end:
        try:
            async with reading_repo(context.working_copy) as repo:
                flagged = await check_comments(calls, repo, work_start, work_end)
        finally:
            # A check that fails has still been billed for each call that sent a
            # result.
            add_model_calls(context.model_call_list, "comment_check", calls)
        keep_flagged(context.flagged_comments, flagged)
        count = f"{counted(len(flagged), 'comment')} flagged."
        end(count if flagged else "Nothing flagged.")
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
