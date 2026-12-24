"""What a run's implementation phase works with, and how it keeps and checks each of
the implementer's results."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

from software_factory.git.command import CommitId
from software_factory.git.working_copy import commit, head, in_copy
from software_factory.loop.acceptance import put_back
from software_factory.loop.check_step import (
    CheckedResult,
    CheckFailure,
    CheckStepError,
    ComparedWith,
    check_step,
    ending_reason,
    retry_message,
    with_protected_files_checked_again,
)
from software_factory.loop.continued_acceptance import changed_by_others
from software_factory.loop.job_list import as_json, from_json
from software_factory.loop.messages import TaskIssue
from software_factory.loop.newer_work import newer_work, newer_work_text
from software_factory.loop.own_work import own_files
from software_factory.loop.progress import CHECK_STEP, counted
from software_factory.roles.implementer import (
    ImplementerResult,
    declined_by_id,
    implementer,
)
from software_factory.roles.run import RoleOutcome

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.config import Settings
    from software_factory.git.run_branch import OnGitHub
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.github.issue import Issue
    from software_factory.loop.acceptance import TakenTests
    from software_factory.loop.job_list import JobList, NextJob
    from software_factory.loop.kept import Kept
    from software_factory.loop.progress import EndJob, Progress
    from software_factory.role_users import RoleUsers
    from software_factory.roles.definition import RoleDefinition
    from software_factory.roles.run import Query, RoleRunner
    from software_factory.roles.workflow_tool import WorkflowTool

# How many times a result that fails the check step goes back to the implementer
# (FR-163).
CHECK_STEP_TRIES = 2


@dataclass(frozen=True)
class RunContext:
    issue: Issue
    working_copy: WorkingCopy
    settings: Settings
    runner: RoleRunner
    role_users: RoleUsers
    run_folder_name: str
    # The run folder's list of reviews (FR-63).
    review_list: Path | None
    taken: TakenTests
    # Given to the fact checker.
    issue_tool: WorkflowTool
    # The folder of the standards plugin, which holds the doc check script.
    standards_plugin: Path
    comment_check_query: Query
    # The run folder's list of the comments the comment check flagged (FR-444-7).
    flagged_comments: Path | None
    # The run folder's list of what the model calls of each job done by code used and
    # cost (FR-591-1).
    model_call_list: Path | None
    jobs: JobList
    # The run's copies folder (TD-381-1).
    copies: Path
    progress: Progress
    # None unless a continuation goes.
    on_github: OnGitHub | None = None


def implementer_work_start(context: RunContext) -> CommitId:
    """The commit the implementer's work starts from. It comes after the acceptance
    test files, since they aren't the implementer's work."""
    return context.taken.first_commit or context.working_copy.start


async def compared_with(context: RunContext) -> ComparedWith:
    on_github = context.on_github
    if on_github is None:
        start = context.working_copy.start
        return ComparedWith(start, (start,), implementer_work_start(context))
    # Other people's commits, and newer ones of the default branch, can come between the
    # run's own, so no one commit comes just before the run's work.
    held = on_github.default_held
    own = (await own_files(context)).difference(context.taken.files)
    # A spec item on GitHub is either someone else's, or passed the check before the run
    # put it there.
    return ComparedWith(held, (held, on_github.run_branch), held, own)


def implementer_role(context: RunContext) -> RoleDefinition[ImplementerResult]:
    """The implementer, with the acceptance test files the run has now."""
    return replace(
        implementer(context.taken.files),
        turn_budget=context.settings.turn_budgets.implementer,
    )


def task_issue(context: RunContext) -> TaskIssue:
    """The number and body of the run's issue, which TR-21, TR-22, TR-601-1 and
    TR-439-1 give the roles."""
    return TaskIssue(context.issue.body, context.issue.number)


@dataclass(frozen=True)
class ImplementerSession:
    role: RoleDefinition[ImplementerResult]
    # The outcome of its last result.
    outcome: RoleOutcome[ImplementerResult]


# What a job of the implementer answers, as the progress comment names it (FR-745-9).
type JobAnswers = Literal[
    "the issue's work",
    "a failed check step",
    "the comment check",
    "the round's findings",
    "the fix validator's and decision reviewer's findings",
    "a fix request",
]


@dataclass(frozen=True)
class ImplementerPrompt:
    text: str
    answers: JobAnswers
    # Whether the check step runs in full on the answer even when it changed no file.
    check_in_full: bool = False


def session_to_carry_on(runner: RoleRunner, job: NextJob) -> str | None:
    """The session that a role's job of a resumed run carries on (TD-381-3): the one
    its start names, when the run folder holds a transcript of it. None when the job
    starts a new session."""
    if job.start is None or job.start.session_id is None:
        return None
    session_id = job.start.session_id
    return session_id if runner.has_transcript(session_id) else None


async def implementer_job(
    context: RunContext,
    kept: Kept,
    session: ImplementerSession | RoleDefinition[ImplementerResult],
    prompt: ImplementerPrompt,
) -> tuple[RoleOutcome[ImplementerResult], CommitId | None]:
    """One job of the implementer, with `prompt`: it resumes the session, or starts the
    role in a new one. Keeps the job's result (`keep_result`), and hands back its
    outcome and the commit that `keep_result` does.

    In a continuation, the prompt also gets what changed since the run last put its work
    on the PR, unless the implementer was told of it already (TR-744-2).

    A job whose finish a resumed run's job list holds hands back its record in place
    of running (TD-381-6).
    """
    job = context.jobs.next_job("implementer")
    if job.handed_back is not None:
        return await replayed_implementer_job(context, kept, job.handed_back)
    text, on_github = prompt.text, context.on_github
    if on_github is not None and kept.told_of != on_github.run_branch:
        if newer := newer_work_text(await newer_work(context, on_github)):
            text = f"{text}\n{newer}\n"
        kept.told_of = on_github.run_branch
    with context.progress.job(f"Implementer, {prompt.answers}") as end:
        outcome = await run_implementer(context, session, text, job)
        return outcome, await keep_result(context, outcome, kept, end)


async def run_implementer(
    context: RunContext,
    session: ImplementerSession | RoleDefinition[ImplementerResult],
    prompt: str,
    job: NextJob,
) -> RoleOutcome[ImplementerResult]:
    copy = context.working_copy
    runner = context.runner
    if isinstance(session, ImplementerSession):
        role, last = session.role, session.outcome
        if session_to_carry_on(runner, job) is not None:
            context.jobs.carried_on("implementer")
            return await runner.carry_on(
                role, prompt, copy.path, last.user, last.session_id
            )
        # Meets TD-3.
        return await runner.resume(last, role, prompt, copy.path)
    if (carried := session_to_carry_on(runner, job)) is not None:
        context.jobs.carried_on("implementer")
        return await runner.carry_on(session, prompt, copy.path, copy.user, carried)
    return await runner.start(session, prompt, copy.path, copy.user)


async def replayed_implementer_job(
    context: RunContext, kept: Kept, handed_back: dict[str, JsonValue]
) -> tuple[RoleOutcome[ImplementerResult], CommitId | None]:
    """What a job of the implementer whose finish the job list holds hands back, kept
    as `keep_result` keeps it."""
    result = from_json(ImplementerResult, handed_back.get("result"))
    kept.declined.update(declined_by_id(result))
    put_back_files = set(from_json(list[str], handed_back.get("put_back")))
    since_value = handed_back.get("run_branch")
    since = None if since_value is None else from_json(CommitId, since_value)
    kept.told_of = since
    if put_back_files and context.on_github is not None:
        # Meets FR-744-19 for a file someone changed on the run branch after the job.
        put_back_files -= await changed_by_others(
            context.working_copy, since, context.on_github
        )
    context.taken.changed |= put_back_files
    commit_value = handed_back.get("commit")
    made = None if commit_value is None else from_json(CommitId, commit_value)
    kept.work_end = made or from_json(CommitId, handed_back.get("started_from"))
    outcome = RoleOutcome(
        result=result,
        session_id=from_json(str, handed_back.get("session_id")),
        user=context.working_copy.user,
    )
    return outcome, made


async def checked(
    context: RunContext,
    session: ImplementerSession,
    kept: Kept,
    *,
    in_full: bool = True,
) -> RoleOutcome[ImplementerResult]:
    """Runs the check step on the implementer's committed result, the last one of
    `session`, and hands back the outcome whose result passes it. Meets FR-163 and
    FR-164.

    `in_full` is False for a result whose work already passed the check step, since its
    job changed no file. Only the parts that read the result then run on it.

    Raises CheckStepError when the result still fails after the last try.
    """
    copy = context.working_copy
    implementer_role, outcome = session.role, session.outcome

    async def checked_result(
        outcome: RoleOutcome[ImplementerResult],
    ) -> CheckedResult:
        return CheckedResult(
            outcome.result,
            context.issue.number,
            await compared_with(context),
            context.settings.protected_files.paths,
        )

    async def check(*, in_full: bool) -> list[CheckFailure]:
        job = context.jobs.next_job("check_step")
        if job.handed_back is not None:
            return from_json(list[CheckFailure], job.handed_back.get("failures"))
        with context.progress.job(CHECK_STEP) as end:
            result = await checked_result(outcome)
            failures = (
                await check_step(
                    copy, context.taken.files, context.standards_plugin, result
                )
                if in_full
                else await with_protected_files_checked_again(copy, [], result)
            )
            end(check_step_end(failures))
        context.jobs.finished(
            "check_step", {"failures": [as_json(failure) for failure in failures]}
        )
        return failures

    failures = await check(in_full=in_full)
    for _ in range(CHECK_STEP_TRIES):
        if not failures:
            return outcome
        outcome, _ = await implementer_job(
            context,
            kept,
            ImplementerSession(implementer_role, outcome),
            ImplementerPrompt(retry_message(failures), "a failed check step"),
        )
        # A try that changes no file is checked again too (FR-162), since a check can
        # fail by chance, such as a flaky test.
        failures = await check(in_full=True)
    if failures:
        raise CheckStepError(ending_reason(failures, CHECK_STEP_TRIES))
    return outcome


async def checked_answer(
    context: RunContext,
    session: ImplementerSession,
    kept: Kept,
    prompt: ImplementerPrompt,
) -> RoleOutcome[ImplementerResult]:
    """Resumes the implementer with `prompt`, which gives it something to answer, and
    hands back its outcome once the answer passes the check step."""
    outcome, made = await implementer_job(context, kept, session, prompt)
    return await checked(
        context,
        ImplementerSession(session.role, outcome),
        kept,
        in_full=made is not None or prompt.check_in_full,
    )


def check_step_end(failures: Sequence[CheckFailure]) -> str:
    """How a check step with `failures` ended, for the progress comment (FR-745-2)."""
    return f"{counted(len(failures), 'check')} failed." if failures else "Passed."


async def keep_result(
    context: RunContext,
    outcome: RoleOutcome[ImplementerResult],
    kept: Kept,
    end_job: EndJob,
) -> CommitId | None:
    """Keeps what the run needs from one of the implementer's results, commits its
    changes, ends the implementer's job with `end_job`, and adds the job's finish to the
    job list. Hands back the working copy's last commit, or None when its files are the
    same as at `kept.work_end`. So a job that changed no file hands back a commit when
    someone else's commits were merged after the last job.

    Puts back the acceptance test files that FR-597-1 puts back first, so the commit
    leaves them as the run last took them in.
    """
    copy, taken, result = context.working_copy, context.taken, outcome.result
    kept.declined.update(declined_by_id(result))
    # Not the working copy's last commit, which can be the commit of this job's changes
    # that TD-9 gives a run that stopped during the job.
    started_from = kept.work_end
    put_back_files = await put_back(copy, taken)
    await commit(copy, result.commit_message)
    end = await head(copy)
    made = None if await same_files(copy, started_from, end) else end
    kept.work_end = made or started_from
    end_job("Done.")
    context.jobs.finished(
        "implementer",
        {
            "result": as_json(result),
            "session_id": outcome.session_id,
            "started_from": started_from,
            # None when the files are the same as at `started_from`. A merge of someone
            # else's commits after that commit makes them differ too.
            "commit": made,
            # Each acceptance test file the run put back after the job (FR-597-1).
            "put_back": list(put_back_files),
            # The last commit on GitHub whose changes to those files the run had when it
            # put them back.
            "run_branch": taken.run_branch,
        },
    )
    return made


async def same_files(copy: WorkingCopy, first: CommitId, second: CommitId) -> bool:
    """Whether the two commits in the working copy hold the same files."""
    if first == second:
        return True
    trees = await in_copy(copy, "rev-parse", f"{first}^{{tree}}", f"{second}^{{tree}}")
    first_tree, second_tree = trees.split()
    return first_tree == second_tree
