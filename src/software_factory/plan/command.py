"""The plan command (FR-406-1)."""

import argparse
import asyncio
import os
import sys

from claude_agent_sdk import query

from software_factory.github.api import Repo, gh_graphql
from software_factory.loop.command import (
    AGENT_LIST,
    PLANNING_LIST,
    RUN_FOLDER,
    factory_home,
    workflow_github_token,
)
from software_factory.loop.planning import PlanningAborted
from software_factory.loop.run import github_remote
from software_factory.plan.plan import (
    NOT_READY,
    PlanEndedError,
    PlanRequest,
    PlanServices,
    plan_pull_request,
)
from software_factory.roles.run import RoleRunner


def parse_request(argv: list[str] | None = None) -> PlanRequest:
    parser = argparse.ArgumentParser(
        description="Has the factory's planner finish the draft blueprint a PR changes."
    )
    parser.add_argument("repo", help="the project's repo, owner/name")
    parser.add_argument("pull_request", type=int, help="the PR's number")
    args = parser.parse_args(argv)
    repo_text: str = args.repo
    try:
        repo = Repo.parse(repo_text)
    except ValueError as error:
        parser.error(str(error))
    number: int = args.pull_request
    return PlanRequest(repo=repo, pull_request_number=number)


def from_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(
            f"The plan command didn't start. {name} isn't set. Start it in an SFE."
        )
    return value


def main() -> None:
    request = parse_request()
    token = workflow_github_token(from_environment)
    services = PlanServices(
        graphql=gh_graphql,
        runner=RoleRunner(query, agent_list=RUN_FOLDER / AGENT_LIST),
        remote=lambda repo: github_remote(repo, token),
        home=factory_home(),
        planning_list=RUN_FOLDER / PLANNING_LIST,
    )
    try:
        plan = asyncio.run(plan_pull_request(request, services))
    except PlanEndedError as error:
        # Meets FR-406-25.
        sys.exit(f"{NOT_READY} {error}")
    if isinstance(plan.outcome, PlanningAborted):
        sys.exit(plan.printed())
    sys.stdout.write(plan.printed())
