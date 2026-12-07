"""Doing an eval case's role runs, and the eval run's summary they go in."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.config import factory_config
from software_factory.evals.case import (
    IMPLEMENTER_NAME,
    PLAN_REVIEWER_NAME,
    PLANNER_NAME,
)
from software_factory.evals.judge import JUDGE_MODEL, judge_grader
from software_factory.evals.planning_role import (
    PlanningRoleContext,
    run_planning_role,
)
from software_factory.evals.repo import case_repo, implementer_working_copy
from software_factory.evals.role import run_implementer, run_role
from software_factory.evals.summary import EvalRunSummary, RoleRunRecord
from software_factory.evals.web_tools import query_without_web_tools
from software_factory.loop.command import AGENT_LIST
from software_factory.loop.reviewers import ReviewContext
from software_factory.role_users import SFE_ROLE_USERS, RoleUsers
from software_factory.roles.doc_reviewer import doc_reviewer
from software_factory.roles.fact_checker import fact_checker
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.fix_validator import fix_validator
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.plan_reviewer import plan_reviewer
from software_factory.roles.planner import planner
from software_factory.roles.quality_reviewer import (
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from software_factory.evals.case import EvalCase, RoleRuns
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
            f"{', '.join(missing)} isn't set. Run the evals with evals/run-evals.sh,"
            " which sets it."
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
    no_issues, no_pull_requests = fake_issue_tool(()), fake_pull_request_tool(())
    definitions = (
        quality_reviewer(UNCOMMITTED_CHANGES),
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False),
        fact_checker((), no_issues),
        fix_validator(()),
        IMPLEMENTER,
        planner(no_issues, no_pull_requests),
        plan_reviewer(no_issues, no_pull_requests),
    )
    [model] = [d.model for d in definitions if d.name == role.name]
    return model


async def run_role_run(
    case: EvalCase, role: RoleRuns, number: int, services: EvalServices
) -> RoleRunRecord:
    """The eval case's role run `number`, in a repo of its own. Its graders are judged
    when the role's job doesn't abort (TR-42)."""
    transcripts = services.transcripts / role.role_name / case.folder.name / str(number)
    await asyncio.to_thread(transcripts.mkdir, mode=0o700, parents=True, exist_ok=True)
    agent_list = transcripts / AGENT_LIST
    runner = RoleRunner(
        query_without_web_tools(services.role_query), agent_list, transcripts
    )
    if role.role_name == IMPLEMENTER_NAME:
        async with implementer_working_copy(
            case, services.role_users.implementer
        ) as copy:
            role_run = await run_implementer(role, runner, copy, agent_list)
    elif role.role_name in (PLANNER_NAME, PLAN_REVIEWER_NAME):
        context = PlanningRoleContext(runner, agent_list, services.role_users)
        role_run = await run_planning_role(case, role, context)
    else:
        async with case_repo(case) as repo:
            review_context = ReviewContext(
                runner,
                repo.path,
                repo.diff,
                factory_config().settings.turn_budgets,
                services.role_users,
                has_parent_issue=False,
            )
            role_run = await run_role(role, review_context, agent_list)
    judged = []
    if role_run.error is None:
        judged = await asyncio.gather(
            *(
                judge_grader(
                    services.judge_query, grader, role_run.result, role_run.diff
                )
                for grader in role.graders
            )
        )
    graders = [j.record for j in judged]
    return RoleRunRecord(
        number=number,
        passed=role_run.error is None and all(g.held for g in graders),
        role_cost_usd=role_run.cost_usd,
        judge_cost_usd=sum((j.cost_usd for j in judged), 0.0),
        role_turns=role_run.turns,
        role_duration_ms=role_run.duration_ms,
        role_error=role_run.error,
        role_result=role_run.result,
        role_diff=role_run.diff,
        graders=graders,
    )
