"""The working copy, which belongs to the implementer's user (TD-32).

Every git command in the working copy runs as the implementer's user, since git runs
the commands that the repo's config and hooks name, and the implementer can change
them (TD-33). The workflow reads the working copy's commits through a repo of its own.
"""

import asyncio
import re
import shutil
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, GitError, git
from software_factory.role_users import remove_as, run_as, share_folder

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping, Sequence
    from datetime import datetime

    from software_factory.role_users import RoleUser


@dataclass(frozen=True)
class Remote:
    """The project's repo on GitHub."""

    url: str
    # None when the remote needs no token. Out of the repr, so an error that prints
    # the remote doesn't print it.
    token: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class WorkingCopy:
    path: Path
    remote: Remote
    run_branch: str
    # The commit on the project's default branch that the run branch started from.
    start: CommitId
    # The implementer's user, which owns the working copy.
    user: RoleUser


def run_branch_name(issue_number: int, started_at: datetime) -> str:
    """Meets TD-664-2, and FR-87, since each run starts at a time of its own."""
    # Meets CS-164-2.
    return f"factory/issue-{issue_number}-{started_at.astimezone(UTC):%Y%m%d-%H%M%S}"


@asynccontextmanager
async def working_copy(
    remote: Remote, run_branch: str, path: Path, user: RoleUser
) -> AsyncIterator[WorkingCopy]:
    """`clone_working_copy`'s working copy, removed when the block ends."""
    try:
        yield await clone_working_copy(remote, run_branch, path, user)
    finally:
        await remove_as(user, path)


async def clone_working_copy(
    remote: Remote, run_branch: str, path: Path, user: RoleUser
) -> WorkingCopy:
    """Clones the remote at `path`, on a new run branch.

    The working copy belongs to `user` and its group, and gives other users no access.
    """
    await clone_at(path, remote, user)
    start = CommitId(await git("rev-parse", "HEAD^{commit}", cwd=path, user=user))
    await git("switch", "--quiet", "--create", run_branch, cwd=path, user=user)
    return WorkingCopy(
        path=path, remote=remote, run_branch=run_branch, start=start, user=user
    )


async def clone_at(path: Path, remote: Remote, user: RoleUser) -> None:
    """Clones the remote at `path`, on its default branch, as `user`, with access for no
    one but `user` and its group."""
    await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
    # The role's user makes the working copy in this folder, and other users can't
    # reach it.
    await asyncio.to_thread(share_folder, path.parent, user, 0o770)
    await run_as(user, "mkdir", "--mode=750", "--", str(path))
    async with bundle_of(remote, user) as bundle:
        await git("clone", "--quiet", "--", str(bundle), str(path), cwd=path, user=user)
    await git("remote", "set-url", "origin", remote.url, cwd=path, user=user)


@asynccontextmanager
async def bundle_of(remote: Remote, user: RoleUser) -> AsyncIterator[Path]:
    """A bundle of every branch of the remote, which the role's user can read."""
    async with (
        bare_clone(remote) as clone,
        bundle_from(clone, user, ("--all",)) as bundle,
    ):
        yield bundle


@asynccontextmanager
async def bare_clone(remote: Remote) -> AsyncIterator[Path]:
    """A bare clone of every branch of the remote, in a folder of the workflow's own.

    The workflow clones the remote, since the clone needs the GitHub token (AD-7). It
    clones every branch, so a run sees the issue's acceptance branch (FR-67).
    """
    with tempfile.TemporaryDirectory(prefix="clone-") as clone_folder:
        clone = Path(clone_folder) / "repo.git"
        await git(
            *("clone", "--quiet", "--bare", "--", remote.url, str(clone)),
            cwd=Path(clone_folder),
            token=remote.token,
        )
        yield clone


@asynccontextmanager
async def bundle_from(
    clone: Path, user: RoleUser, refs: Sequence[str]
) -> AsyncIterator[Path]:
    """A bundle of `refs` in the bare clone at `clone`, which the role's user can read.

    `refs` are as `git bundle create` takes them, such as `--all`. Git refuses to clone
    a repo another user owns, so a role's user clones the bundle instead of the clone.
    """
    with tempfile.TemporaryDirectory(prefix="bundle-") as bundle_folder:
        bundle = Path(bundle_folder) / "repo.bundle"
        await git("bundle", "create", "--quiet", str(bundle), *refs, cwd=clone)
        await asyncio.to_thread(share_folder, Path(bundle_folder), user, 0o750)
        await asyncio.to_thread(share_folder, bundle, user, 0o640)
        yield bundle


def remove(path: Path) -> None:
    """Removes the folder at `path`, which belongs to the workflow's user."""
    # A clone that failed can leave no folder.
    if path.exists():
        shutil.rmtree(path)


async def in_copy(working_copy: WorkingCopy, *args: str) -> str:
    """Runs git with `args` in the working copy, as its user."""
    return await git(*args, cwd=working_copy.path, user=working_copy.user)


async def file_at(
    repo: Path, commit: CommitId, name: str, user: RoleUser | None = None
) -> str | None:
    """The file at `name` as it stood at `commit`, or None when there's none.

    `user` is the role's user that owns `repo`, or None for a repo of the workflow's
    own.
    """
    if not await git("ls-tree", "--name-only", commit, "--", name, cwd=repo, user=user):
        return None
    return await git("show", f"{commit}:{name}", cwd=repo, user=user)


async def start_has_file(working_copy: WorkingCopy, name: str) -> bool:
    """Whether there's a file at `name` where the run branch started."""
    entry = await in_copy(working_copy, "ls-tree", working_copy.start, "--", name)
    # Each line is the mode, the type, the object and the path. A folder is a tree.
    return entry.split(maxsplit=2)[1:2] == ["blob"]


async def start_has_folder(working_copy: WorkingCopy, name: str) -> bool:
    """Whether there's a folder at `name` where the run branch started."""
    entry = await in_copy(working_copy, "ls-tree", working_copy.start, "--", name)
    return entry.split(maxsplit=2)[1:2] == ["tree"]


async def changed_files(working_copy: WorkingCopy) -> list[str]:
    """Each file git doesn't ignore that was added or changed since the last commit.

    A new folder is one entry, such as `.venv/`.
    """
    # With -z, a path is as it is, not quoted the way git quotes a name that has a
    # space or a letter outside ASCII.
    status = await in_copy(working_copy, "status", "--porcelain", "-z")
    entries = iter(status.split("\0"))
    files = []
    for entry in entries:
        if not entry:
            continue
        # Each entry is two letters for the file's state, a space, then the path. A
        # rename or a copy is followed by an entry of its own for the old path.
        files.append(entry[3:])
        if entry[0] in "RC":
            next(entries, None)
    return files


async def commit(working_copy: WorkingCopy, message: str) -> CommitId | None:
    """Commits every change in the working copy. Hands back None when there's none."""
    return await commit_as(working_copy.path, working_copy.user, message)


async def commit_as(path: Path, user: RoleUser, message: str) -> CommitId | None:
    """Commits every change in the role's copy at `path`, as the role's user `user`,
    with the workflow's git identity. Hands back None when there's no change."""
    await git("add", "--all", cwd=path, user=user)
    # Not git status, which also lists changes inside a submodule that add doesn't
    # stage, so commit would then fail with nothing to commit.
    if not await git("diff", "--cached", "--name-only", cwd=path, user=user):
        return None
    author = await identity("GIT_AUTHOR_IDENT")
    await git(
        *await as_committer(),
        *("commit", "--quiet", f"--author={author.name} <{author.email}>"),
        *("--message", message),
        cwd=path,
        user=user,
    )
    return CommitId(await git("rev-parse", "HEAD", cwd=path, user=user))


async def commit_versions(
    working_copy: WorkingCopy,
    files: Mapping[str, CommitId],
    deleted: Sequence[str],
    message: str,
) -> None:
    """Writes each of `files` as the commit it names has it, deletes each of `deleted`,
    and commits that. Leaves each other change in the working copy as it is, staged or
    not, and a merge that isn't finished. Makes no commit when it changes nothing."""
    # A new commit is made by hand from an index of its own, since `git commit` refuses
    # to commit only some files during a merge.
    index = working_copy.path / ".git" / "software-factory-index"
    author = await identity("GIT_AUTHOR_IDENT")

    async def with_index(*args: str) -> str:
        printed = await run_as(
            working_copy.user,
            *("env", f"GIT_INDEX_FILE={index}", f"GIT_AUTHOR_NAME={author.name}"),
            *(f"GIT_AUTHOR_EMAIL={author.email}", "git", "-C", str(working_copy.path)),
            *("--literal-pathspecs", *args),
        )
        return printed.decode().strip()

    try:
        await with_index("read-tree", "HEAD")
        if deleted:
            # Before the files are written, since one can go where a folder was, or the
            # other way round.
            await in_copy(
                working_copy,
                *("--literal-pathspecs", "rm", "--quiet", "--force"),
                *("--ignore-unmatch", "--", *deleted),
            )
            await with_index(
                *("rm", "--quiet", "--cached", "--ignore-unmatch", "--", *deleted)
            )
        for file, source in files.items():
            await in_copy(
                working_copy, "--literal-pathspecs", "checkout", source, "--", file
            )
            await with_index("checkout", source, "--", file)
        tree = await with_index("write-tree")
        if tree == await in_copy(working_copy, "rev-parse", "HEAD^{tree}"):
            return
        made = await with_index(
            *await as_committer(), "commit-tree", tree, "-p", "HEAD", "-m", message
        )
        await in_copy(working_copy, "update-ref", "HEAD", made)
    finally:
        await run_as(working_copy.user, "rm", "-f", "--", str(index))


async def as_committer() -> tuple[str, ...]:
    """Git's options for the workflow's git identity, for git run in an environment that
    doesn't set it."""
    committer = await identity("GIT_COMMITTER_IDENT")
    return (
        *("-c", f"user.name={committer.name}"),
        *("-c", f"user.email={committer.email}"),
    )


@dataclass(frozen=True)
class Identity:
    name: str
    email: str


# What `git var` prints for an identity: the name, the email in angle brackets, then
# the time and its time zone.
IDENTITY = re.compile(r"(?P<name>.*) <(?P<email>[^>]*)> \d+ [+-]\d{4}")


async def identity(variable: str) -> Identity:
    """The workflow's git identity that `variable` names, such as GIT_AUTHOR_IDENT."""
    printed = await git("var", variable, cwd=Path(tempfile.gettempdir()))
    found = IDENTITY.fullmatch(printed)
    if found is None:
        message = f"git var {variable} printed an identity git can't have: {printed}"
        raise GitError(message)
    return Identity(name=found["name"], email=found["email"])


async def head(working_copy: WorkingCopy) -> CommitId:
    return CommitId(await in_copy(working_copy, "rev-parse", "HEAD"))


@asynccontextmanager
async def reading_repo(working_copy: WorkingCopy) -> AsyncIterator[Path]:
    """A repo of the workflow's own, which reads the working copy's commits through
    git's alternates file, and none of its config (AD-7). It has a work tree, so it can
    write a commit's files into a review copy.
    """
    with tempfile.TemporaryDirectory(prefix="reading-") as folder:
        repo = Path(folder)
        await git("init", "--quiet", cwd=repo)
        alternates = repo / ".git" / "objects" / "info" / "alternates"
        objects = working_copy.path / ".git" / "objects"
        await asyncio.to_thread(alternates.write_text, f"{objects}\n")
        yield repo


async def push(working_copy: WorkingCopy) -> CommitId:
    """Pushes the run branch to the remote from a repo of the workflow's own, and hands
    back the commit it pushed."""
    branch = f"refs/heads/{working_copy.run_branch}"
    tip = await in_copy(working_copy, "rev-parse", "--verify", f"{branch}^{{commit}}")
    async with reading_repo(working_copy) as repo:
        await git("update-ref", branch, tip, cwd=repo)
        await git(
            *("push", "--quiet", "--", working_copy.remote.url, branch),
            cwd=repo,
            token=working_copy.remote.token,
        )
    return CommitId(tip)
