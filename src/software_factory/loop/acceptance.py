"""An issue's acceptance tests in a run: the check of its acceptance branch, taking its
acceptance test files into the run branch, putting back the implementer's changes to
them, and running them one file at a time."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.comment_lines import only_comment_lines_differ
from software_factory.git.command import CommitId, GitError
from software_factory.git.working_copy import commit, head, in_copy
from software_factory.loop.contract import (
    left_no_files,
    listed,
    run_target,
    working_copy_folder,
)
from software_factory.loop.job_list import as_json, from_json
from software_factory.role_users import run_as

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.contract import TargetResult
    from software_factory.loop.job_list import JobList


@dataclass(frozen=True)
class AcceptanceTests:
    """An issue's acceptance test files, and the branch the run takes them from."""

    branch: str
    # The acceptance branch's last commit, as the run's clone of the project has it.
    tip: CommitId
    # Each file the acceptance branch adds since it left the default branch, as a
    # path from the root of the repo.
    files: tuple[str, ...]


@dataclass
class TakenTests:
    """The acceptance test files in the run's work. A run whose issue has none holds
    none. A continuation changes it in place, so every part of the run sees the same
    files."""

    # The run's first commit, when it holds the files the run started with (FR-67).
    first_commit: CommitId | None = None
    # Each file, as a path from the root of the repo, with a commit that has the version
    # the file goes back to (FR-597-1).
    versions: dict[str, CommitId] = field(default_factory=dict)
    # Each file the run has from the acceptance branch, with the run's commit that has
    # it as the run last took it from there. It keeps a file that someone else's commit
    # on the run branch deleted, which `versions` doesn't.
    from_branch: dict[str, CommitId] = field(default_factory=dict)
    # Each file a continuation deleted because the acceptance branch had deleted it.
    deleted: set[str] = field(default_factory=set)
    # Each file that counts as one the run put back (FR-597-1, FR-744-19).
    changed: set[str] = field(default_factory=set)
    # The run branch's last commit on GitHub that `versions` takes in, or None while the
    # run has no PR.
    run_branch: CommitId | None = None

    @property
    def files(self) -> tuple[str, ...]:
        return tuple(self.versions)

    def changed_files(self) -> list[str]:
        """Each acceptance test file the run has put back, in the order of the files."""
        return [file for file in self.files if file in self.changed]

    def become(self, other: TakenTests) -> None:
        """Takes on everything `other` holds."""
        vars(self).update(vars(other))


class AcceptanceBranchError(Exception):
    """The issue's acceptance branch fails a check of the admission phase. The message
    says why."""


def acceptance_branch_name(issue_number: int) -> str:
    return f"acceptance/issue-{issue_number}"


async def acceptance_tests(
    working_copy: WorkingCopy, issue_number: int
) -> AcceptanceTests | None:
    """The issue's acceptance test files, or None when it has none.

    Raises AcceptanceBranchError when the acceptance branch touches a file that's on
    the default branch (FR-66), or shares no commit with it.
    """
    branch = acceptance_branch_name(issue_number)
    tip = await branch_tip(working_copy, branch)
    if tip is None:
        return None
    fork = await fork_of(working_copy, branch, tip, working_copy.start)
    added, others = await branch_changes(working_copy, fork, tip)
    on_default = await paths_at(working_copy, working_copy.start)
    clashes = [*others, *(path for path in added if clashes_with(path, on_default))]
    if clashes:
        raise AcceptanceBranchError(clash_reason(branch, listed(sorted(clashes))))
    if not added:
        return None
    return AcceptanceTests(branch=branch, tip=tip, files=tuple(added))


async def branch_tip(working_copy: WorkingCopy, branch: str) -> CommitId | None:
    """The branch's last commit on GitHub, as the working copy has it, or None when
    there's no such branch."""
    tip = await in_copy(
        working_copy,
        *("for-each-ref", "--format=%(objectname)", f"refs/remotes/origin/{branch}"),
    )
    return CommitId(tip) if tip else None


async def fork_of(
    working_copy: WorkingCopy, branch: str, tip: CommitId, default_branch: CommitId
) -> CommitId:
    """The newest commit of the default branch, whose last commit is `default_branch`,
    that the acceptance branch holds. Raises AcceptanceBranchError when there's none."""
    try:
        return CommitId(await in_copy(working_copy, "merge-base", default_branch, tip))
    except GitError as error:
        message = (
            f"The acceptance branch `{branch}` has no commit in common with the"
            " default branch."
        )
        raise AcceptanceBranchError(message) from error


async def branch_changes(
    working_copy: WorkingCopy, fork: CommitId, tip: CommitId
) -> tuple[list[str], list[str]]:
    """Each file the acceptance branch adds after `fork`, and each file of the default
    branch, as it stood at `fork`, that it changes or deletes."""
    changes = await in_copy(
        working_copy,
        *("diff", "--name-status", "-z", "--no-renames", fork, tip),
    )
    fields = changes.split("\0")
    added: list[str] = []
    others: list[str] = []
    for status, path in zip(fields[0::2], fields[1::2], strict=False):
        (added if status == "A" else others).append(path)
    return added, others


def clash_reason(branch: str, files: str) -> str:
    return (
        f"The acceptance branch `{branch}` adds, changes or deletes files that are on"
        f" the default branch: {files}. An acceptance test goes only in a new file."
    )


async def paths_at(working_copy: WorkingCopy, commit_id: CommitId) -> dict[str, str]:
    """Each path at `commit_id`, a folder's too, with its mode, its type, such as blob
    or tree, and its object."""
    listing = await in_copy(working_copy, "ls-tree", "-r", "-t", "-z", commit_id)
    paths = {}
    for entry in listing.split("\0"):
        if not entry:
            continue
        details, path = entry.split("\t", 1)
        paths[path] = details
    return paths


def clashes_with(path: str, on_default: dict[str, str]) -> bool:
    """Whether the default branch has `path`, or a file where a folder of it goes."""
    if path in on_default:
        return True
    parts = path.split("/")
    folders = ("/".join(parts[:end]) for end in range(1, len(parts)))
    return any(
        folder in on_default and " tree " not in on_default[folder]
        for folder in folders
    )


async def take(working_copy: WorkingCopy, tests: AcceptanceTests) -> CommitId:
    """Commits the acceptance test files as the run's first commit (FR-67)."""
    await check_out(working_copy, tests.tip, tests.files)
    await commit(working_copy, f"Add the acceptance tests from `{tests.branch}`")
    return await head(working_copy)


async def take_once(
    working_copy: WorkingCopy, tests: AcceptanceTests, jobs: JobList
) -> TakenTests:
    """`take`, as a job of the run. In a resumed run whose job list holds its finish, it
    hands back what its record holds, and commits nothing (TD-381-6)."""
    job = jobs.next_job("acceptance_commit")
    if job.handed_back is not None:
        # The files as they stood when the PR opened, when it did, so a continuation
        # that ends as it starts still names each one put back (FR-597-4).
        opened = jobs.finish_held("pull_request")
        return from_json(TakenTests, (opened or job.handed_back).get("taken"))
    first_commit = await take(working_copy, tests)
    versions = dict.fromkeys(tests.files, first_commit)
    taken = TakenTests(first_commit, versions, from_branch=dict(versions))
    finished(jobs, tests.tip, first_commit, taken)
    return taken


def finished(
    jobs: JobList, tip: CommitId | None, commit_id: CommitId, taken: TakenTests
) -> None:
    """Adds the finish of taking files from the acceptance branch at `tip`, or None when
    there's no such branch. `commit_id` is the run's commit that holds them."""
    jobs.finished(
        "acceptance_commit",
        {"acceptance_tip": tip, "commit": commit_id, "taken": as_json(taken)},
    )


async def put_back(working_copy: WorkingCopy, taken: TakenTests) -> list[str]:
    """Puts back each acceptance test file whose version in the working copy differs
    from the one in `taken.versions`, other than one that `only_comments_changed` lets
    stand, and hands back each one (FR-597-1). Adds each one to `taken.changed`.
    """
    to_put_back = []
    for file, version in taken.versions.items():
        # The old mode, the new mode, the two objects and the status, then the path.
        # Empty when the file didn't change.
        change = await in_copy(
            working_copy,
            *("--literal-pathspecs", "diff", "--raw", "-z", "--no-renames"),
            *(version, "--", file),
        )
        if change and not await only_comments_changed(
            working_copy, version, change.split("\0")[0], file
        ):
            await check_out(working_copy, version, [file])
            to_put_back.append(file)
    taken.changed.update(to_put_back)
    return to_put_back


async def only_comments_changed(
    working_copy: WorkingCopy, version: CommitId, entry: str, file: str
) -> bool:
    """Whether the file that the `git diff --raw` entry is for kept its mode, and each
    line it added, removed or changed since the commit `version` is one the check can
    tell is a comment line. False for a file that isn't UTF-8 text."""
    old_mode, new_mode, *_, status = entry.lstrip(":").split()
    if status != "M" or old_mode != new_mode:
        return False
    user, path = working_copy.user, working_copy.path
    # Every byte, so a blank line added or removed at the end of the file counts as a
    # change.
    before = await run_as(
        user, "git", "-C", str(path), "cat-file", "blob", f"{version}:{file}"
    )
    after = await run_as(user, "cat", "--", str(path / file))
    try:
        return only_comment_lines_differ(file, before.decode(), after.decode())
    except UnicodeDecodeError:
        return False


def put_back_text(taken: TakenTests) -> str:
    """Meets FR-597-4: the paragraph of a run's ending reason that names each
    acceptance test file the run put back. Empty when it put back none.
    """
    changed = taken.changed_files()
    if not changed:
        return ""
    return (
        "\n\nThe implementer changed acceptance test files, and the run put each one"
        f" back as it last took the file in: {listed(changed)}."
    )


async def check_out(
    working_copy: WorkingCopy, commit_id: CommitId, files: Sequence[str]
) -> None:
    """Writes each of `files` as `commit_id` has it."""
    # Literal, since git would otherwise read a path such as `test_[ab].py` as a
    # pattern.
    await in_copy(
        working_copy,
        *("--literal-pathspecs", "checkout", commit_id, "--", *files),
    )


async def run_test_file(working_copy: WorkingCopy, file: str) -> TargetResult:
    """Runs the tests in `file` with `make test FILE=<file>`. Exit code 0 is a pass."""
    return await run_target(("test", f"FILE={file}"), working_copy_folder(working_copy))


async def check_failing_before_work(
    working_copy: WorkingCopy, tests: AcceptanceTests
) -> None:
    """Raises AcceptanceBranchError when one of the acceptance test files passes before
    the work (FR-126).

    Raises ContractError when a file's run leaves a file git doesn't ignore, since
    the run would commit it with its work. Before the work, only the project or the
    acceptance tests can have caused it.
    """
    # Committed while they run, since a file that isn't committed would count as one
    # their run left. Then the working copy goes back to the default branch, so the
    # run's first commit is made when the implementation phase starts (FR-67).
    await take(working_copy, tests)
    passing = []
    for file in tests.files:
        result = await run_test_file(working_copy, file)
        await left_no_files(f"test FILE={file}", working_copy)
        if result.exit_code == 0:
            passing.append(file)
    await in_copy(working_copy, "reset", "--hard", "--quiet", working_copy.start)
    if passing:
        message = (
            f"Acceptance test files on the acceptance branch `{tests.branch}` pass on"
            f" the default branch, so they may not check the work: {listed(passing)}."
            " An acceptance test fails before the work is done."
        )
        raise AcceptanceBranchError(message)
