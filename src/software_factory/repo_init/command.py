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
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import GitError, git
from software_factory.git.working_copy import Remote
from software_factory.github.api import (
    GitHubError,
    GraphQL,
    Repo,
    RestPatch,
    gh_graphql,
    gh_rest_patch,
)
from software_factory.loop.settings import (
    SETTINGS_FILE,
    SettingsError,
    project_settings,
)
from software_factory.repo_init.checks_workflow import (
    CHECKS_WORKFLOW_FILE,
    checks_workflow_warnings,
)
from software_factory.repo_init.deploy_workflow import DOCKERFILE, deploy_warnings
from software_factory.repo_init.files import InitError, file_changes, write
from software_factory.repo_init.github import (
    RepoToSetUp,
    base_branch,
    find_open_init_pull_request,
    github_changes,
    init_branch_name,
    open_pull_request,
    read_repo,
)
from software_factory.repo_init.lefthook import LEFTHOOK_FILE, lefthook_warnings
from software_factory.repo_init.merge_queue import (
    merge_queue_changes,
    private_repo_warnings,
)

if TYPE_CHECKING:
    from software_factory.github.pull_request import PullRequest

TEMPLATES = Path("plugins/standards/skills/standards/templates")


@dataclass(frozen=True)
class InitRequest:
    repo: Repo
    remote: Remote
    # The folder that holds the spec templates.
    templates: Path
    check: bool
    started_at: datetime


@dataclass(frozen=True)
class InitResult:
    # What differed, a line each.
    lines: list[str]
    # The init script's PR, when one is open.
    pull_request: PullRequest | None
    # What the owner needs to know that the init script can't set up, a line each.
    # Unlike `lines`, these don't fail the check mode, since running the init script
    # doesn't clear them.
    warnings: list[str]


async def init_repo(
    graphql: GraphQL, request: InitRequest, rest: RestPatch
) -> InitResult:
    """Sets up the repo. Changes nothing when `request.check` (FR-57).

    It finds every difference before it changes anything, so in the check mode, or when
    it refuses the repo while finding them, it leaves the repo as it is.
    """
    found = await read_repo(graphql, request.repo)
    changes = await github_changes(graphql, found)
    warnings = [*repo_warnings(found), *private_repo_warnings(found)]
    open_one = find_open_init_pull_request(found)
    pull_request: PullRequest | None = open_one
    # A new branch for each of the init script's PRs, so nothing is ever overwritten and
    # it never force pushes, which isn't good practice.
    branch = (
        init_branch_name(request.started_at)
        if open_one is None
        else open_one.head_ref_name
    )
    with tempfile.TemporaryDirectory(prefix="init-") as folder:
        clone = Path(folder) / "repo"
        await clone_on_init_branch(
            request.remote, clone, branch, pr_is_open=bool(open_one)
        )
        deployed = project_settings(
            await file_to_go_by(found, clone, SETTINGS_FILE)
        ).deployed
        files = file_changes(
            clone, request.templates, base_branch(found), deployed=deployed
        )
        if deployed:
            dockerfile = await file_on_default_branch(found, clone, DOCKERFILE)
            warnings.extend(
                deploy_warnings(
                    found.name_with_owner,
                    is_private=found.is_private,
                    has_dockerfile=dockerfile is not None,
                )
            )
        workflow = await file_on_default_branch(found, clone, CHECKS_WORKFLOW_FILE)
        # The default branch's copy when it has one, so the warning is about the copy
        # the ruleset goes by.
        warned = await file_to_go_by(found, clone, CHECKS_WORKFLOW_FILE)
        warnings.extend(checks_workflow_warnings(warned))
        lefthook = await file_to_go_by(found, clone, LEFTHOOK_FILE)
        warnings.extend(lefthook_warnings(lefthook))
        changes.extend(await merge_queue_changes(graphql, rest, found, workflow))
        lines = [line for change in changes for line in change.lines]
        lines.extend(change.line for change in files)
        if request.check:
            return InitResult(lines, pull_request, warnings)
        for change in changes:
            await change.apply()
        if files:
            write(clone, files)
            message = "Set up the repo for the software factory\n\n" + "\n".join(
                f"- {change.line}" for change in files
            )
            await git("add", "--all", cwd=clone)
            await git("commit", "--quiet", "--message", message, cwd=clone)
            # Never with --force, as the choice of branch above says.
            await git(
                *("push", "--quiet", "origin", branch),
                cwd=clone,
                token=request.remote.token,
            )
            if pull_request is None:
                body = message.partition("\n\n")[2] + "\n"
                pull_request = await open_pull_request(graphql, found, branch, body)
    return InitResult(lines, pull_request, warnings)


def repo_warnings(found: RepoToSetUp) -> list[str]:
    """Meets FR-60."""
    if not found.is_private:
        return []
    warning = (
        f"{found.name_with_owner} is private. On GitHub Free, a private repo's GitHub"
        " Actions workflows can't read the organization's secrets, so its add-to-board"
        " workflow can't add new issues to the board."
    )
    return [warning]


async def clone_on_init_branch(
    remote: Remote, clone: Path, branch: str, *, pr_is_open: bool
) -> None:
    """Clones the repo on `branch`.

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
    await git("switch", "--quiet", *create, branch, cwd=clone)


async def file_on_default_branch(
    found: RepoToSetUp, clone: Path, file: str
) -> str | None:
    """The file's text on the default branch, or None when it has no such file."""
    ref = f"origin/{base_branch(found)}"
    if not await git("ls-tree", "--name-only", ref, "--", file, cwd=clone):
        return None
    try:
        return await git("show", f"{ref}:{file}", cwd=clone)
    except UnicodeDecodeError as error:
        return error.object.decode(errors="replace")


async def file_to_go_by(found: RepoToSetUp, clone: Path, file: str) -> str | None:
    """The file's text on the default branch, else on the clone's branch, or None when
    neither has it.

    The clone's branch can be an open PR's, which can lack the default branch's newest
    commits.
    """
    text = await file_on_default_branch(found, clone, file)
    return file_in_clone(clone, file) if text is None else text


def file_in_clone(clone: Path, file: str) -> str | None:
    """The file's text on the clone's branch, or None when it has no such file."""
    path = clone / file
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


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
        request = InitRequest(
            repo, remote, TEMPLATES, check=check, started_at=datetime.now(UTC)
        )
        result = asyncio.run(init_repo(gh_graphql, request, gh_rest_patch))
    except (InitError, SettingsError, GitHubError, GitError) as error:
        sys.exit(str(error))
    sys.stdout.writelines(f"{line}\n" for line in result.lines)
    sys.stdout.writelines(f"Warning: {line}\n" for line in result.warnings)
    if result.pull_request is not None:
        sys.stdout.write(
            f"The init script's files are in its PR, {result.pull_request.url}. They"
            " take effect once it's merged.\n"
        )
    elif not result.lines:
        sys.stdout.write(f"{repo} is set up for the factory.\n")
    if check and result.lines:
        sys.exit(1)
