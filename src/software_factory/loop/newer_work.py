"""What changed in a run's work since the run last put it on its PR, for the
implementer."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.run_branch import changes_since
from software_factory.loop.continued_acceptance import not_on_github
from software_factory.loop.own_work import own_files
from software_factory.loop.pushes import last_pushed

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.run_branch import NewerCommit, OnGitHub
    from software_factory.loop.run_context import RunContext


@dataclass(frozen=True)
class NewerWork:
    # Each commit the run didn't make (TR-744-2), oldest first.
    commits: Sequence[NewerCommit]
    # Each file that someone else changed on the PR's branch and the run's work had
    # changed too, other than the acceptance test files (TR-756-1).
    changed_twice: Sequence[str]
    # Each acceptance test file that was added or changed on the acceptance branch or by
    # someone else on the PR's branch.
    tests: Sequence[str]
    # Each one that was deleted on either.
    deleted_tests: Sequence[str]


async def newer_work(context: RunContext, on_github: OnGitHub) -> NewerWork:
    # Not kept in the job list, since someone can push to the PR while a continuation is
    # stopped, and a record would then be out of date.
    copy, taken = context.working_copy, context.taken
    pushed = last_pushed(context.jobs)
    tip = on_github.run_branch
    newer = await changes_since(copy, pushed, on_github)
    others = newer.files
    tests = {
        *(await not_on_github(copy, taken, tip, pushed)),
        *others.intersection(taken.files),
    }
    deleted = {
        *taken.deleted,
        *others.intersection(taken.from_branch).difference(taken.files),
    }
    changed_twice = (others & await own_files(context)) - tests - deleted
    return NewerWork(
        newer.commits, sorted(changed_twice), sorted(tests), sorted(deleted)
    )


def newer_work_text(newer: NewerWork) -> str:
    """The part of the implementer's message that says what changed. Empty when nothing
    did."""
    parts = []
    if newer.commits:
        commits = "\n".join(f"- `{c.id}`: {c.subject}" for c in newer.commits)
        parts.append(
            "Since your work was last put on the PR, someone else put these commits on"
            " the PR's branch. Your copy holds them. Don't undo what they changed,"
            f" unless the fix request asks for it.\n\n{commits}"
        )
    if newer.changed_twice:
        parts.append(
            "Since your work was last put on the PR, someone else changed these files"
            " on the PR's branch, which your work had changed too. Read each one again,"
            " since it isn't as you left it.\n\n"
            f"{file_lines(newer.changed_twice)}"
        )
    if newer.tests:
        parts.append(
            "These acceptance test files were added or changed since your work was last"
            " put on the PR. Your copy holds them as they are now, so read each one"
            f" again.\n\n{file_lines(newer.tests)}"
        )
    if newer.deleted_tests:
        parts.append(
            "These acceptance test files were deleted since your work was last put on"
            f" the PR.\n\n{file_lines(newer.deleted_tests)}"
        )
    return "\n\n".join(parts)


def file_lines(files: Sequence[str]) -> str:
    return "\n".join(f"- `{file}`" for file in files)
