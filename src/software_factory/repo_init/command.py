"""The init script, which sets up a project's repo for the factory.

Run it from the factory repo's root with `uv run init-repo <owner/name>`. With
`--check`, it lists what it would set up and changes nothing. It uses the GitHub CLI's
login, which needs the `project` scope.
"""

import argparse
import asyncio
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import GitError, git
from software_factory.git.working_copy import Remote
from software_factory.github.api import GitHubError, GraphQL, Repo, gh_graphql
from software_factory.repo_init.files import InitError, file_changes, write
from software_factory.repo_init.github import (
    INIT_BRANCH,
    github_changes,
    open_pull_request,
    read_repo,
)

if TYPE_CHECKING:
    from software_factory.github.pull_request import PullRequest

TEMPLATES = Path("plugin/skills/standards/templates")


@dataclass(frozen=True)
class InitRequest:
    repo: Repo
    remote: Remote
    # The folder that holds the spec templates.
    templates: Path
    check: bool


@dataclass(frozen=True)
class InitResult:
    # What differed, a line each.
    lines: list[str]
    # The init script's PR, when one is open.
    pull_request: PullRequest | None


async def init_repo(graphql: GraphQL, request: InitRequest) -> InitResult:
    """Sets up the repo. Changes nothing when `request.check` (FR-57).

    It finds every difference before it changes anything.
    """
    found = await read_repo(graphql, request.repo)
    changes = await github_changes(graphql, found)
    pull_request = next(iter(found.pull_requests.nodes), None)
    with tempfile.TemporaryDirectory(prefix="init-") as folder:
        clone = Path(folder) / "repo"
        await clone_on_init_branch(request.remote, clone, pr_is_open=bool(pull_request))
        files = file_changes(clone, request.templates)
        lines = [line for change in changes for line in change.lines]
        lines.extend(change.line for change in files)
        if request.check:
            return InitResult(lines, pull_request)
        for change in changes:
            await change.apply()
        if files:
            write(clone, files)
            message = "Set up the repo for the software factory\n\n" + "\n".join(
                f"- {change.line}" for change in files
            )
            await git("add", "--all", cwd=clone)
            await git("commit", "--quiet", "--message", message, cwd=clone)
            # No open PR means any init branch left on GitHub is from a closed one.
            force = () if pull_request else ("--force",)
            await git(
                *("push", "--quiet", *force, "origin", INIT_BRANCH),
                cwd=clone,
                token=request.remote.token,
            )
            if pull_request is None:
                body = message.partition("\n\n")[2] + "\n"
                pull_request = await open_pull_request(graphql, found, body)
    return InitResult(lines, pull_request)


async def clone_on_init_branch(
    remote: Remote, clone: Path, *, pr_is_open: bool
) -> None:
    """Clones the repo on the init branch.

    While the init script's PR is open, the branch is the PR's, so the files it holds
    count as set up, and a second run doesn't add them again (FR-56). Otherwise it's a
    new branch from the default branch.
    """
    await git(
        *("clone", "--quiet", "--", remote.url, str(clone)),
        cwd=clone.parent,
        token=remote.token,
    )
    create = () if pr_is_open else ("--create",)
    await git("switch", "--quiet", *create, INIT_BRANCH, cwd=clone)


async def github_remote(repo: Repo) -> Remote:
    """The repo on GitHub, with the GitHub CLI's token."""
    executable = shutil.which("gh")
    if executable is None:
        message = "The GitHub CLI, gh, isn't installed, or isn't on the PATH."
        raise GitHubError(message)
    process = await asyncio.create_subprocess_exec(
        *(executable, "auth", "token"),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        message = f"The GitHub CLI has no token: {stderr.decode().strip()}"
        raise GitHubError(message)
    return Remote(url=f"https://github.com/{repo}.git", token=stdout.decode().strip())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sets up a project's repo for the software factory."
    )
    parser.add_argument("repo", help="the project's repo, owner/name")
    parser.add_argument(
        "--check", action="store_true", help="list what differs, change nothing"
    )
    args = parser.parse_args()
    repo_text: str = args.repo
    check: bool = args.check
    try:
        repo = Repo.parse(repo_text)
    except ValueError as error:
        parser.error(str(error))
    try:
        remote = asyncio.run(github_remote(repo))
        request = InitRequest(repo, remote, TEMPLATES, check=check)
        result = asyncio.run(init_repo(gh_graphql, request))
    except (InitError, GitHubError, GitError) as error:
        sys.exit(str(error))
    sys.stdout.writelines(f"{line}\n" for line in result.lines)
    if result.pull_request is not None:
        # Its files count as set up (FR-56), but they reach the default branch, and
        # take effect, only once the PR merges.
        sys.stdout.write(
            f"The init script's files are in its PR, {result.pull_request.url}. They"
            " take effect once it's merged.\n"
        )
    elif not result.lines:
        sys.stdout.write(f"{repo} is set up for the factory.\n")
    if check and result.lines:
        sys.exit(1)
