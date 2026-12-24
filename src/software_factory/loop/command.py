"""The command that starts a run (FR-1), or resumes one.

It runs only in an SFE, which `tools/run-sfe.sh` starts with the command's arguments.
"""

import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.github.api import Repo, gh_graphql
from software_factory.github.pull_request import OpenedPullRequestError, PullRequest
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.admission_phase import CopiesLeftError
from software_factory.loop.run import (
    RunEndedError,
    RunRequest,
    Services,
    github_remote,
    run,
)
from software_factory.roles.agent_list import recorded_entries
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Callable

# Where tools/run-sfe.sh mounts the run folder.
RUN_FOLDER = Path("/home/sfe/run")
# The run's copies folder in the SFE (TD-381-1).
COPIES = Path("/home/sfe/copies")
AGENT_LIST = "agents.jsonl"
REVIEW_LIST = "reviews.jsonl"
PLANNING_LIST = "planning.jsonl"
FLAGGED_COMMENTS = "flagged-comments.jsonl"
MODEL_CALL_LIST = "model-calls.jsonl"
RUN_END = "run-end.json"
JOB_LIST = "jobs.jsonl"
PROGRESS = "progress.json"
FIX_REQUESTS = "fix-requests.jsonl"


def factory_home() -> Path:
    """The factory's folder in the user's data folder."""
    data_home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return Path(data_home) / "software-factory"


def parse_request(argv: list[str] | None = None) -> RunRequest:
    parser = argparse.ArgumentParser(
        description="Runs the implementation loop on one issue of a project."
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="resume the issue's run whose folder is mounted in the SFE",
    )
    parser.add_argument("repo", help="the project's repo, owner/name")
    parser.add_argument("issue", type=int, help="the issue's number")
    args = parser.parse_args(argv)
    repo_text: str = args.repo
    try:
        repo = Repo.parse(repo_text)
    except ValueError as error:
        parser.error(str(error))
    issue: int = args.issue
    resume: bool = args.resume
    return RunRequest(
        repo=repo, issue_number=issue, started_at=datetime.now(UTC), resume=resume
    )


def role_runner(request: RunRequest, agent_list: Path) -> RoleRunner:
    """The run's runner, which keeps `agent_list`, the run folder's list of roles."""
    runner = RoleRunner(query, agent_list=agent_list)
    if request.resume:
        # Meets FR-528-3 for the starts and resumes made before the run was resumed,
        # since the runner's starts are what the PR's comment lists.
        runner.starts.extend(recorded_entries(agent_list))
    return runner


def from_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        sys.exit(f"The run didn't start. {name} isn't set. Start runs in an SFE.")
    return value


def workflow_github_token(read: Callable[[str], str]) -> str:
    """The workflow's GitHub token, from the environment variable `read` reads."""
    # The GitHub CLI reads the same variable for the workflow's requests to GitHub.
    return read("GH_TOKEN")


def main() -> None:
    request = parse_request()
    token = workflow_github_token(from_environment)
    services = Services(
        graphql=gh_graphql,
        runner=role_runner(request, RUN_FOLDER / AGENT_LIST),
        copies=COPIES,
        remote=lambda repo: github_remote(repo, token),
        factory_version=from_environment("FACTORY_VERSION"),
        run_folder_name=from_environment("FACTORY_RUN_FOLDER"),
        comment_check_query=query,
        review_list=RUN_FOLDER / REVIEW_LIST,
        flagged_comments=RUN_FOLDER / FLAGGED_COMMENTS,
        model_call_list=RUN_FOLDER / MODEL_CALL_LIST,
        run_end=RUN_FOLDER / RUN_END,
        job_list=RUN_FOLDER / JOB_LIST,
        progress=RUN_FOLDER / PROGRESS,
        fix_requests=RUN_FOLDER / FIX_REQUESTS,
    )
    try:
        pull_request = asyncio.run(run(request, services))
    except (RunRefusedError, RunEndedError, OpenedPullRequestError) as error:
        sys.exit(outcome_message(error))
    except CopiesLeftError as error:
        if not isinstance(error.outcome, PullRequest):
            sys.exit(f"{outcome_message(error.outcome)}\n\n{error}")
        sys.stderr.write(f"{error}\n")
        pull_request = error.outcome
    sys.stdout.write(f"{outcome_message(pull_request)}\n")


def outcome_message(outcome: PullRequest | BaseException | None) -> str:
    """What the command says about how the run ended."""
    match outcome:
        case PullRequest():
            return f"The run {outcome.run_did}: {outcome.url}"
        case RunRefusedError():
            return f"The run didn't start. {outcome}"
        case RunEndedError(pull_request=str() as url):
            return (
                "The continuation ended before its change was on the run's PR:"
                f" {url}\n\n{outcome}"
            )
        case RunEndedError():
            return f"The run ended without a PR. {outcome}"
        case OpenedPullRequestError():
            return str(outcome)
        case _:
            return f"The workflow failed with an error it doesn't handle: {outcome!r}"
