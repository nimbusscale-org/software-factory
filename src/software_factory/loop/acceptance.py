"""An issue's acceptance tests in a run: the check of its acceptance branch, taking its
acceptance test files into the run branch, and running them one file at a time."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, GitError, git
from software_factory.git.working_copy import changed_files, commit
from software_factory.github.pull_request import FailingFile
from software_factory.loop.contract import (
    TIME_LIMIT_SECONDS,
    left_no_files,
    listed,
    run_target,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.contract import TargetResult


@dataclass(frozen=True)
class AcceptanceTests:
    """An issue's acceptance test files, and the branch the run takes them from."""

    branch: str
    # The acceptance branch's last commit, as the run's clone of the project has it.
    tip: CommitId
    # Each file the acceptance branch adds since it left the default branch, as a
    # path from the root of the repo.
    files: tuple[str, ...]


class AcceptanceBranchError(Exception):
    """The run can't take the issue's acceptance branch. The message says why."""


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
    tip = await git(
        *("for-each-ref", "--format=%(objectname)", f"refs/remotes/origin/{branch}"),
        cwd=working_copy.path,
    )
    if not tip:
        return None
    try:
        fork = await git("merge-base", working_copy.start, tip, cwd=working_copy.path)
    except GitError as error:
        message = (
            f"The acceptance branch `{branch}` has no commit in common with the"
            " default branch."
        )
        raise AcceptanceBranchError(message) from error
    changes = await git(
        *("diff", "--name-status", "-z", "--no-renames", fork, tip),
        cwd=working_copy.path,
    )
    fields = changes.split("\0")
    added: list[str] = []
    clashes: list[str] = []
    for status, path in zip(fields[0::2], fields[1::2], strict=False):
        # Any change but an add is to a file the default branch had when the
        # acceptance branch left it.
        (added if status == "A" else clashes).append(path)
    on_default = await paths_at(working_copy, working_copy.start)
    clashes.extend(path for path in added if clashes_with(path, on_default))
    if clashes:
        message = (
            f"The acceptance branch `{branch}` adds, changes or deletes files that"
            f" are on the default branch: {listed(sorted(clashes))}. An acceptance"
            " test goes only in a new file."
        )
        raise AcceptanceBranchError(message)
    if not added:
        return None
    return AcceptanceTests(branch=branch, tip=CommitId(tip), files=tuple(added))


async def paths_at(working_copy: WorkingCopy, commit_id: CommitId) -> dict[str, str]:
    """Each path at `commit_id`, a folder's too, with its type, such as blob or tree."""
    listing = await git("ls-tree", "-r", "-t", "-z", commit_id, cwd=working_copy.path)
    paths = {}
    for entry in listing.split("\0"):
        if not entry:
            continue
        # Each entry is the mode, the type and the object, then a tab and the path.
        details, path = entry.split("\t", 1)
        paths[path] = details.split()[1]
    return paths


def clashes_with(path: str, on_default: dict[str, str]) -> bool:
    """Whether the default branch has `path`, or a file where a folder of it goes."""
    if path in on_default:
        return True
    parts = path.split("/")
    folders = ("/".join(parts[:end]) for end in range(1, len(parts)))
    return any(on_default.get(folder, "tree") != "tree" for folder in folders)


async def take(working_copy: WorkingCopy, tests: AcceptanceTests) -> None:
    """Commits the acceptance test files as the run's first commit (FR-67)."""
    # Literal, since git would otherwise read a path such as `test_[ab].py` as a
    # pattern.
    await git(
        *("--literal-pathspecs", "checkout", tests.tip, "--", *tests.files),
        cwd=working_copy.path,
    )
    await commit(working_copy, f"Add the acceptance tests from `{tests.branch}`")


async def run_test_file(working_copy: WorkingCopy, file: str) -> TargetResult:
    """Runs the tests in `file` with `make test FILE=<file>`. Exit code 0 is a pass."""
    return await run_target(("test", f"FILE={file}"), working_copy.path)


async def passing_before_work(
    working_copy: WorkingCopy, tests: AcceptanceTests
) -> list[str]:
    """Each acceptance test file whose tests pass before the implementer starts.

    Raises ContractError when a file's run leaves a file git doesn't ignore, since
    the run would commit it with its work. Before the work, only the project or the
    acceptance tests can have caused it.
    """
    passing = []
    for file in tests.files:
        result = await run_test_file(working_copy, file)
        await left_no_files(f"test FILE={file}", working_copy)
        if result.exit_code == 0:
            passing.append(file)
    return passing


async def failing_on_work(
    working_copy: WorkingCopy, tests: AcceptanceTests
) -> list[FailingFile]:
    """Each acceptance test file whose tests fail on the run's last commit, with how
    its run ended.

    A file whose run leaves files git doesn't ignore counts as failing, and the run
    puts them back. The implementer's work can be what makes a test leave them, so
    the implementer gets a round to fix it, and the files aren't committed with the
    work.
    """
    failing = []
    for file in tests.files:
        result = await run_test_file(working_copy, file)
        left = await changed_files(working_copy)
        if left:
            await put_back(working_copy)
        if result.exit_code != 0 or left:
            failing.append(FailingFile(file, how_it_failed(result, left)))
    return failing


async def put_back(working_copy: WorkingCopy) -> None:
    """Puts the working copy back as its last commit has it, apart from the files git
    ignores, such as what the project setup built.
    """
    await git(
        *("reset", "--hard", "--quiet", "--recurse-submodules", "HEAD"),
        cwd=working_copy.path,
    )
    # A second --force, since git otherwise leaves a git repo the test made, and the
    # next commit's `git add --all` would fail on it.
    await git("clean", "-d", "--force", "--force", "--quiet", cwd=working_copy.path)


def how_it_failed(result: TargetResult, left: Sequence[str]) -> str:
    if result.exit_code is None:
        ended = f"It ran past its time limit of {TIME_LIMIT_SECONDS / 60:g} minutes."
    elif result.exit_code != 0:
        ended = f"It failed with exit code {result.exit_code}."
    else:
        ended = "Its tests passed."
    if left:
        ended += (
            f" It added or changed files that git doesn't ignore: {listed(left)}. The"
            " run put them back, since it would otherwise commit them with the work."
        )
    return ended + result.output_end
