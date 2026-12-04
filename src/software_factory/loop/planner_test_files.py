"""The workflow's check of the planner's acceptance test files (FR-137), and the
reading of the planner's work from its copy.

Every git command in the planner's copy runs as the planner's user, for the reason the
working copy's do (TD-33).
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from software_factory.git.command import git
from software_factory.loop.acceptance import clashes_with, paths_at
from software_factory.loop.contract import TargetFolder, run_target
from software_factory.loop.planner_copy import FACTORY_IDENTITY
from software_factory.role_users import run_as

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.loop.planner_copy import PlannerCopy


@dataclass(frozen=True)
class FailedTestFile:
    file: str
    # What the check found, as a sentence that follows the file's name.
    found: str


@dataclass(frozen=True)
class CheckedTestFiles:
    # The text of each file that failed no part of the check before it ran, by its
    # path from the repo's root.
    texts: dict[str, str]
    # Each file in `texts` whose owner can run it.
    executable: frozenset[str]
    failures: list[FailedTestFile]


ON_DEFAULT_BRANCH = (
    "is on the default branch, or where the default branch has a file in place of a"
    " folder. An acceptance test goes only in a new file."
)
ON_ACCEPTANCE_BRANCH = (
    "is on the issue's acceptance branch. List only the acceptance test files you"
    " added."
)
NOT_A_NEW_FILE = "isn't a new file in your copy. It's missing, or git ignores it."
NOT_A_REPO_PATH = "isn't a path from the repo's root, such as `tests/test_tiles.py`."
NOT_UTF8 = "isn't UTF-8 text."
PASSES = (
    "passes on the default branch, so it may not check the work. An acceptance test"
    " fails before the work is done."
)


async def check_test_files(copy: PlannerCopy, files: Sequence[str]) -> CheckedTestFiles:
    """Meets FR-137 for the planner's acceptance test files `files`, and reads the
    text of each one.

    Puts back the acceptance branch's files first, so neither the check nor the read
    sees the planner's changes to them.
    """
    await put_back_acceptance_files(copy)
    on_default = await paths_at(copy.path, copy.user, copy.start)
    new = await new_files(copy)
    failures = []
    texts = {}
    for file in dict.fromkeys(files):
        found = place_problem(file, on_default, new, copy.acceptance_test_files)
        if found is None:
            text = await read_file(copy, file)
            if text is None:
                found = NOT_UTF8
            else:
                texts[file] = text
        if found is not None:
            failures.append(FailedTestFile(file, found))
    executable = {file for file in texts if await owner_can_run(copy, file)}
    if texts:
        passing = await passing_on_default_branch(copy, list(texts))
        failures.extend(FailedTestFile(file, PASSES) for file in passing)
    return CheckedTestFiles(texts, frozenset(executable), failures)


def place_problem(
    file: str,
    on_default: dict[str, str],
    new: set[str],
    acceptance_files: Sequence[str],
) -> str | None:
    """What's wrong with where the file is, or None when nothing is."""
    if not is_repo_path(file):
        return NOT_A_REPO_PATH
    # Meets FR-66 for the planner's files.
    if clashes_with(file, on_default):
        return ON_DEFAULT_BRANCH
    if file in acceptance_files:
        return ON_ACCEPTANCE_BRANCH
    if file not in new:
        return NOT_A_NEW_FILE
    return None


def is_repo_path(file: str) -> bool:
    """Whether `file` is a path from the repo's root, in the form git gives it, and
    outside its git folder. The workflow reads the file, so a path such as `../x`
    could otherwise reach outside the planner's copy."""
    path = PurePosixPath(file)
    return (
        str(path) == file
        and not path.is_absolute()
        and ".." not in path.parts
        and path.parts[:1] not in {(), (".git",)}
    )


async def new_files(copy: PlannerCopy) -> set[str]:
    """Each file in the copy that git doesn't track and doesn't ignore."""
    status = await git(
        *("status", "--porcelain", "-z", "--untracked-files=all"),
        cwd=copy.path,
        user=copy.user,
    )
    entries = iter(status.split("\0"))
    files = set()
    for entry in entries:
        # Each entry is two letters for the file's state, a space, then the path. A
        # rename or a copy is followed by an entry of its own for the old path.
        if entry.startswith("??"):
            files.add(entry[3:])
        elif entry[:1] in {"R", "C"}:
            next(entries, None)
    return files


async def read_file(copy: PlannerCopy, file: str) -> str | None:
    """The file's text, or None when it isn't UTF-8.

    Read as the planner's user, so a link in the copy can only reach what the planner
    can read.
    """
    content = await run_as(copy.user, "cat", "--", str(copy.path / file))
    try:
        return content.decode()
    except UnicodeDecodeError:
        return None


async def owner_can_run(copy: PlannerCopy, file: str) -> bool:
    """Whether the file's owner can run it, the one mode bit git keeps.

    Read as the planner's user, for the reason `read_file` is.
    """
    mode = await run_as(
        copy.user, "stat", "--dereference", "--format=%a", "--", str(copy.path / file)
    )
    return bool(int(mode.decode(), 8) & 0o100)


async def passing_on_default_branch(
    copy: PlannerCopy, files: Sequence[str]
) -> list[str]:
    """Each of `files` that passes on the default branch, run with
    `make test FILE=<file>` (FR-126).

    The planner's other changes, such as its edits to the specs, are set aside while
    the files run, since a test of a doc the planner edited would pass in its copy and
    fail on the default branch. The copy then holds the planner's changes again. The
    files the runs left that git doesn't ignore are removed, and the ones it ignores
    stay, since the environment the project setup built is among them.
    """

    async def in_copy(*args: str) -> str:
        return await git(*args, cwd=copy.path, user=copy.user)

    # Each of `files` is new and untracked, so the stash holds them, in its third
    # parent.
    await in_copy(*FACTORY_IDENTITY, "stash", "push", "--include-untracked", "--quiet")
    await in_copy("--literal-pathspecs", "checkout", "stash@{0}^3", "--", *files)
    folder = TargetFolder(copy.path, "the planner's copy", copy.user)
    passing = []
    for file in files:
        result = await run_target(("test", f"FILE={file}"), folder)
        if result.exit_code == 0:
            passing.append(file)
    await in_copy("reset", "--hard", "--quiet")
    await in_copy("clean", "-d", "--force", "--quiet")
    await in_copy("stash", "pop", "--quiet")
    return passing


async def put_back_acceptance_files(copy: PlannerCopy) -> None:
    """Puts back each of the acceptance branch's files as the copy's base has it, so
    no change the planner made to one, however it made it, reaches the plan (FR-136),
    as FR-68 does for the implementer."""
    if copy.acceptance_test_files:
        await git(
            *("--literal-pathspecs", "checkout", copy.base, "--"),
            *copy.acceptance_test_files,
            cwd=copy.path,
            user=copy.user,
        )


async def spec_diff(copy: PlannerCopy) -> str:
    """The planner's edits to the files the copy tracks, as a diff from its base.

    The planner's new files, such as its acceptance test files, aren't in it.
    """
    return await diff_from_base(copy)


async def edits_patch(copy: PlannerCopy) -> str:
    """The planner's edits that `spec_diff` gives, as a patch `git apply` takes,
    binary files included."""
    # The prefixes and paths are set, since the copy's config could otherwise change
    # them, and `git apply` would then put the edits in other files.
    patch = await diff_from_base(
        copy,
        *("--binary", "--full-index", "--no-relative"),
        *("--src-prefix=a/", "--dst-prefix=b/"),
    )
    if not patch:
        return patch
    # `git` drops the newlines at the end of what git prints. A binary file's part of
    # the patch ends with a blank line, and `git apply` skips that file, with no
    # error, when its part is the last one and has lost the blank line. Two newlines
    # put it back, and a text file's part takes the blank line too.
    return f"{patch}\n\n"


async def diff_from_base(copy: PlannerCopy, *options: str) -> str:
    await put_back_acceptance_files(copy)
    # Without an outside diff tool or a text conversion the copy's config could name,
    # so the diff is git's own.
    return await git(
        *("diff", "--no-ext-diff", "--no-textconv", "--no-color", *options),
        copy.base,
        cwd=copy.path,
        user=copy.user,
    )
