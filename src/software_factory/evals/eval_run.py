"""Running a role eval case, and the eval run's summary it goes in."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.evals.judge import JUDGE_MODEL, judge_grader
from software_factory.evals.repo import case_repo
from software_factory.evals.role import run_role
from software_factory.evals.summary import (
    EvalRunSummary,
    RoleCaseRecord,
    RoleRunRecord,
)
from software_factory.loop.command import AGENT_LIST
from software_factory.loop.reviewers import ReviewContext
from software_factory.role_users import SFE_ROLE_USERS, RoleUsers
from software_factory.roles.doc_reviewer import doc_reviewer
from software_factory.roles.quality_reviewer import (
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from software_factory.evals.case import EvalCase, RoleRuns
    from software_factory.evals.repo import CaseRepo
    from software_factory.roles.run import Query

STARTED_AT = "FACTORY_EVAL_STARTED_AT"
# Meets TD-45.
FACTORY_COMMIT = "FACTORY_EVAL_COMMIT"
# `1` when the factory's checkout had changes not committed, and `0` when it didn't.
CHANGES_NOT_COMMITTED = "FACTORY_EVAL_CHANGES_NOT_COMMITTED"


class EvalRunError(Exception):
    """The eval run can't start. The message says why."""


@dataclass(frozen=True)
class EvalServices:
    role_query: Query
    judge_query: Query
    # What starts a skill run's session.
    session_query: Query
    # The eval run's folder of transcripts. Each role run and each skill run gets a
    # folder of its own in it.
    transcripts: Path
    role_users: RoleUsers = SFE_ROLE_USERS


def eval_run_summary(environment: Mapping[str, str]) -> EvalRunSummary:
    """An eval run's summary that holds no eval case, from what the host passed in."""
    missing = [
        name
        for name in (STARTED_AT, FACTORY_COMMIT, CHANGES_NOT_COMMITTED)
        if not environment.get(name)
    ]
    if missing:
        message = (
            f"{', '.join(missing)} isn't set. Run the role evals with"
            " evals/run-role-evals.sh, which sets it."
        )
        raise EvalRunError(message)
    return EvalRunSummary(
        started_at=environment[STARTED_AT],
        factory_commit=environment[FACTORY_COMMIT],
        factory_changes_not_committed=environment[CHANGES_NOT_COMMITTED] == "1",
        judge_model=JUDGE_MODEL,
        role_models={},
        skill_models={},
        eval_cases=[],
    )


def role_model(role: RoleRuns) -> str:
    """The model of the role that does the eval case's role runs."""
    definitions = (
        quality_reviewer(UNCOMMITTED_CHANGES),
        doc_reviewer(UNCOMMITTED_CHANGES),
    )
    [model] = [d.model for d in definitions if d.name == role.reviewer.name]
    return model


async def run_case(
    case: EvalCase, role: RoleRuns, services: EvalServices
) -> RoleCaseRecord:
    """Does the eval case's role runs, and judges each of their graders in each role run
    whose role's job doesn't abort (TR-42)."""
    async with case_repo(case) as repo:
        role_runs = [
            await run_once(
                role,
                repo,
                services.transcripts / role.role_name / case.folder.name / str(number),
                services,
            )
            for number in range(1, role.runs + 1)
        ]
    return RoleCaseRecord(
        name=case.name,
        role=role.reviewer.name,
        runs=role.runs,
        passed_runs=sum(r.passed for r in role_runs),
        role_runs=role_runs,
    )


async def run_once(
    role: RoleRuns, repo: CaseRepo, transcripts: Path, services: EvalServices
) -> RoleRunRecord:
    """One of the eval case's role runs, which keeps its transcripts in the folder
    `transcripts`."""
    await asyncio.to_thread(transcripts.mkdir, mode=0o700, parents=True, exist_ok=True)
    agent_list = transcripts / AGENT_LIST
    review_context = ReviewContext(
        RoleRunner(services.role_query, agent_list, transcripts),
        repo.path,
        repo.diff,
        factory_config().settings.turn_caps,
        services.role_users,
    )
    role_run = await run_role(role, review_context, agent_list)
    judged = []
    if role_run.error is None:
        judged = await asyncio.gather(
            *(
                judge_grader(services.judge_query, grader, role_run.result)
                for grader in role.graders
            )
        )
    graders = [j.record for j in judged]
    return RoleRunRecord(
        passed=role_run.error is None and all(g.held for g in graders),
        role_cost_usd=role_run.cost_usd,
        judge_cost_usd=sum((j.cost_usd for j in judged), 0.0),
        role_turns=role_run.turns,
        role_duration_ms=role_run.duration_ms,
        role_error=role_run.error,
        role_result=role_run.result,
        graders=graders,
    )
