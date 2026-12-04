"""An issue's acceptance tests in a run: the check of its acceptance branch, putting
the planner's acceptance test files on it, taking its acceptance test files into the
run branch, putting back the implementer's changes to them, and running them one file
at a time."""

import asyncio
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId, GitError, git
from software_factory.git.working_copy import (
    bundle_from,
    commit,
    head,
    in_copy,
    reading_repo,
)
from software_factory.loop.contract import (
    left_no_files,
    listed,
    run_target,
    working_copy_folder,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from software_factory.git.working_copy import WorkingCopy
    from software_factory.loop.contract import TargetResult
    from software_factory.role_users import RoleUser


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
    """An issue's acceptance tests, once the run has committed them."""

    tests: AcceptanceTests
    # The run's first commit, which holds the acceptance test files (FR-67).
    first_commit: CommitId
    # Each acceptance test file the run has put back.
    changed: set[str] = field(default_factory=set)

    def changed_files(self) -> list[str]:
        """Each acceptance test file the run has put back, in the order of the files."""
        return [file for file in self.tests.files if file in self.changed]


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
    try:
        fork = await in_copy(working_copy, "merge-base", working_copy.start, tip)
    except GitError as error:
        message = (
            f"The acceptance branch `{branch}` has no commit in common with the"
            " default branch."
        )
        raise AcceptanceBranchError(message) from error
    changes = await in_copy(
        working_copy,
        *("diff", "--name-status", "-z", "--no-renames", fork, tip),
    )
    fields = changes.split("\0")
    added: list[str] = []
    clashes: list[str] = []
    for status, path in zip(fields[0::2], fields[1::2], strict=False):
        # Any change but an add is to a file the default branch had when the
        # acceptance branch left it.
        (added if status == "A" else clashes).append(path)
    on_default = await paths_at(
        working_copy.path, working_copy.user, working_copy.start
    )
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
    return AcceptanceTests(branch=branch, tip=tip, files=tuple(added))


async def branch_tip(working_copy: WorkingCopy, branch: str) -> CommitId | None:
    """The last commit of the remote's `branch` as the working copy has it, or None
    when the working copy has no such branch of the remote."""
    tip = await in_copy(
        working_copy,
        *("for-each-ref", "--format=%(objectname)", f"refs/remotes/origin/{branch}"),
    )
    return CommitId(tip) if tip else None


async def paths_at(repo: Path, user: RoleUser, commit_id: CommitId) -> dict[str, str]:
    """Each path at `commit_id`, a folder's too, with its type, such as blob or tree.

    `user` is the role's user that owns `repo`.
    """
    listing = await git("ls-tree", "-r", "-t", "-z", commit_id, cwd=repo, user=user)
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


PLANNER_TESTS_MESSAGE = "Add the planner's acceptance tests"


@dataclass(frozen=True)
class PlannerTestFiles:
    """The acceptance test files of a plan settled in the planning phase."""

    # Each file's text, by its path from the repo's root.
    texts: Mapping[str, str]
    # Each of `texts` whose owner can run it in the planner's copy.
    executable: frozenset[str]


async def add_planner_tests(
    working_copy: WorkingCopy,
    issue_number: int,
    tests: AcceptanceTests | None,
    files: PlannerTestFiles,
) -> AcceptanceTests | None:
    """Meets FR-149. Hands back the issue's acceptance tests with the planner's files
    added.

    `tests` is the issue's acceptance tests as the admission phase read them, or None
    when it has none. The files go in a commit on the acceptance branch's tip as the
    working copy has it, or on the commit the run branch started from when the working
    copy has no acceptance branch. The working copy gets the commit too, so the run can
    take the files (FR-67).
    """
    if not files.texts:
        return tests
    branch = acceptance_branch_name(issue_number)
    ref = f"refs/heads/{branch}"
    start = working_copy.start
    # A branch that adds no file has no acceptance tests, and still has a tip.
    tip = await branch_tip(working_copy, branch)
    if tip is None:
        parents = [start]
    elif await in_copy(working_copy, "merge-base", start, tip) == start:
        parents = [tip]
    else:
        # The branch left the default branch before the start commit. With the start
        # commit as a parent too, the branch then leaves the default branch at it, so
        # the default branch's changes since aren't counted as the branch's (FR-66).
        parents = [tip, start]
    # In a repo of the workflow's own, since the push needs the GitHub token (AD-7).
    async with reading_repo(working_copy) as repo:
        new_tip = await commit_files(repo, CommitParts(start, parents, tests, files))
        await git("update-ref", ref, new_tip, cwd=repo)
        # Not forced, so when someone changed the acceptance branch on GitHub after the
        # run read it, GitHub refuses the push, and their change stays.
        await git(
            *("push", "--quiet", "--", working_copy.remote.url, ref),
            cwd=repo,
            token=working_copy.remote.token,
        )
        known = (f"^{parent}" for parent in parents)
        async with bundle_from(repo, working_copy.user, (ref, *known)) as bundle:
            tracking = f"+{ref}:refs/remotes/origin/{branch}"
            await in_copy(working_copy, "fetch", "--quiet", str(bundle), tracking)
    owners = () if tests is None else tests.files
    return AcceptanceTests(branch=branch, tip=new_tip, files=(*owners, *files.texts))


@dataclass(frozen=True)
class CommitParts:
    """What the commit of the planner's acceptance test files is made from."""

    # The commit the run branch started from.
    start: CommitId
    parents: list[CommitId]
    # The owner's acceptance tests, or None when there are none.
    owners: AcceptanceTests | None
    planners: PlannerTestFiles


async def commit_files(repo: Path, parts: CommitParts) -> CommitId:
    """A commit in `repo`, a repo of the workflow's own, whose files are the start
    commit's, the owner's acceptance test files and the planner's."""
    await git("read-tree", parts.start, cwd=repo)
    owners = parts.owners
    if owners is not None:
        listing = await git(
            *("ls-tree", "-r", "-z", "--full-tree", owners.tip, "--", *owners.files),
            cwd=repo,
        )
        for line in filter(None, listing.split("\0")):
            # Each line is the mode, the type and the object, then a tab and the path.
            details, file = line.split("\t", 1)
            mode, _, blob = details.split()
            await add_to_index(repo, mode, blob, file)
    planners = parts.planners
    with tempfile.TemporaryDirectory(prefix="planner-tests-") as folder:
        for number, (file, text) in enumerate(planners.texts.items()):
            staged = Path(folder) / str(number)
            await asyncio.to_thread(staged.write_text, text, encoding="utf-8")
            blob = await git("hash-object", "-w", "--no-filters", str(staged), cwd=repo)
            # Git keeps only whether a file can run, as one of these two modes.
            mode = "100755" if file in planners.executable else "100644"
            await add_to_index(repo, mode, blob, file)
    tree = await git("write-tree", cwd=repo)
    parent_options = [option for p in parts.parents for option in ("-p", p)]
    tip = await git(
        *("commit-tree", "--no-gpg-sign", tree, *parent_options),
        *("-m", PLANNER_TESTS_MESSAGE),
        cwd=repo,
    )
    return CommitId(tip)


async def add_to_index(repo: Path, mode: str, blob: str, file: str) -> None:
    await git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{file}", cwd=repo)


async def take(working_copy: WorkingCopy, tests: AcceptanceTests) -> TakenTests:
    """Commits the acceptance test files as the run's first commit (FR-67)."""
    await check_out(working_copy, tests.tip, tests.files)
    await commit(working_copy, f"Add the acceptance tests from `{tests.branch}`")
    return TakenTests(tests, await head(working_copy))


async def put_back(working_copy: WorkingCopy, taken: TakenTests) -> list[str]:
    """Puts back each acceptance test file the working copy changed since the run's
    first commit, and hands back each one (FR-68). Adds each one to `taken.changed`.
    """
    files = taken.tests.files
    changes = await in_copy(
        working_copy,
        *("--literal-pathspecs", "diff", "--name-only", "-z", "--no-renames"),
        *(taken.first_commit, "--", *files),
    )
    changed = set(filter(None, changes.split("\0")))
    to_put_back = [file for file in files if file in changed]
    if to_put_back:
        await check_out(working_copy, taken.first_commit, to_put_back)
        taken.changed.update(to_put_back)
    return to_put_back


def put_back_text(taken: TakenTests | None) -> str:
    """Meets FR-103: the paragraph of a run's ending reason that names each acceptance
    test file the run put back. Empty when it put back none.
    """
    if taken is None or not taken.changed:
        return ""
    return (
        "\n\nThe implementer changed acceptance test files, and the run put each one"
        f" back as its first commit has it: {listed(taken.changed_files())}."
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
