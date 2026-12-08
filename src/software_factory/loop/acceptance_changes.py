"""Which of the acceptance test files the working copy changed since the run's first
commit the run puts back (FR-597-1)."""

from typing import TYPE_CHECKING

from software_factory.comment_lines import changes_only_comment_lines
from software_factory.git.working_copy import in_copy

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.command import CommitId
    from software_factory.git.working_copy import WorkingCopy

# More context than any file has lines, so the diff holds every line of both versions.
WHOLE_FILE = "--unified=1000000000"


async def files_to_put_back(
    working_copy: WorkingCopy, first_commit: CommitId, files: Sequence[str]
) -> list[str]:
    """Each of `files` the working copy changed since `first_commit`, other than by
    changing only lines the check can tell are comment lines, in the order of
    `files`."""
    changes = await in_copy(
        working_copy,
        *("--literal-pathspecs", "diff", "--raw", "-z", "--no-renames"),
        *(first_commit, "--", *files),
    )
    fields = changes.split("\0")
    to_put_back: set[str] = set()
    for details, file in zip(fields[0::2], fields[1::2], strict=False):
        # The old mode, the new mode, the two objects and the status, such as M for a
        # change to the file's content, or D for a file deleted.
        old_mode, new_mode, _, _, status = details.removeprefix(":").split()
        if (
            status != "M"
            or old_mode != new_mode
            or not await changed_only_comment_lines(working_copy, first_commit, file)
        ):
            to_put_back.add(file)
    return [file for file in files if file in to_put_back]


async def changed_only_comment_lines(
    working_copy: WorkingCopy, first_commit: CommitId, file: str
) -> bool:
    try:
        patch = await in_copy(
            working_copy,
            *("--literal-pathspecs", "diff", "--no-color", "--no-ext-diff"),
            *("--no-textconv", WHOLE_FILE, first_commit, "--", file),
        )
    except UnicodeDecodeError:
        return False
    versions = both_versions(patch)
    if versions is None:
        return False
    return changes_only_comment_lines(file, *versions)


def both_versions(patch: str) -> tuple[str, str] | None:
    """The file before and after the change, from git's diff of it with every line as
    context, or None when the diff isn't one the check can read, such as a binary
    file's."""
    lines = patch.split("\n")
    hunks = [number for number, line in enumerate(lines) if line.startswith("@@")]
    if len(hunks) != 1:
        return None
    old: list[str] = []
    new: list[str] = []
    # Whether each version's last line ends with a newline.
    old_ends, new_ends = True, True
    last = ""
    for line in lines[hunks[0] + 1 :]:
        # Git's diff.suppressBlankEmpty setting leaves out the space of an empty line
        # both versions have.
        kind, text = (line[:1] or " "), line[1:]
        if kind == "\\":
            # "\ No newline at end of file", about the line before it.
            old_ends = old_ends and last == "+"
            new_ends = new_ends and last == "-"
            continue
        if kind not in " -+":
            return None
        if kind in " -":
            old.append(text)
        if kind in " +":
            new.append(text)
        last = kind
    return joined(old, ends=old_ends), joined(new, ends=new_ends)


def joined(lines: list[str], *, ends: bool) -> str:
    text = "\n".join(lines)
    return f"{text}\n" if lines and ends else text
