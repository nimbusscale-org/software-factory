"""The review command (FR-47, FR-170).

It runs only in an SFE, which `tools/run-sfe.sh --review` starts with the command's
arguments.
"""

import argparse
import asyncio
import os
import sys

from claude_agent_sdk import query

from software_factory.github.api import Repo, gh_graphql
from software_factory.loop.command import (
    AGENT_LIST,
    REVIEW_LIST,
    RUN_FOLDER,
    workflow_github_token,
)
from software_factory.loop.reviewers import REVIEWERS
from software_factory.loop.run import github_remote
from software_factory.review.review import (
    ReviewEndedError,
    ReviewRequest,
    ReviewServices,
    review_pull_request,
)
from software_factory.roles.run import RoleRunner


def parse_request(argv: list[str] | None = None) -> ReviewRequest:
    parser = argparse.ArgumentParser(
        description="Reviews one PR of a project with the factory's reviewers."
    )
    parser.add_argument("repo", help="the project's repo, owner/name")
    parser.add_argument("pull_request", type=int, help="the PR's number")
    # The names the evals give the reviewers, so one name picks a reviewer in both.
    reviewers = {r.name.replace(" ", "-"): r.name for r in REVIEWERS}
    parser.add_argument(
        "--reviewer",
        choices=reviewers,
        help="run only this reviewer, in place of each reviewer",
    )
    args = parser.parse_args(argv)
    repo_text: str = args.repo
    try:
        repo = Repo.parse(repo_text)
    except ValueError as error:
        parser.error(str(error))
    number: int = args.pull_request
    reviewer: str | None = args.reviewer
    return ReviewRequest(
        repo=repo,
        pull_request_number=number,
        reviewer=None if reviewer is None else reviewers[reviewer],
    )


def from_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"The review didn't start. {name} isn't set. Start it in an SFE.")
    return value


def main() -> None:
    request = parse_request()
    token = workflow_github_token(from_environment)
    services = ReviewServices(
        graphql=gh_graphql,
        runner=RoleRunner(query, agent_list=RUN_FOLDER / AGENT_LIST),
        remote=lambda repo: github_remote(repo, token),
        factory_version=from_environment("FACTORY_VERSION"),
        run_folder_name=from_environment("FACTORY_RUN_FOLDER"),
        review_list=RUN_FOLDER / REVIEW_LIST,
    )
    try:
        review = asyncio.run(review_pull_request(request, services))
    except ReviewEndedError as error:
        sys.exit(f"The review didn't finish. {error}")
    sys.stdout.write(review.printed())
