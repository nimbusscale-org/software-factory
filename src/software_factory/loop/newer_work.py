"""What changed in a run's work since the run last put it on its PR, for the
implementer."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.command import CommitId
from software_factory.git.run_branch import commits_between, files_between
from software_factory.git.working_copy import in_copy
from software_factory.loop.continued_acceptance import not_on_github
from software_factory.loop.job_list import from_json

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.git.run_branch import NewerCommit, OnGitHub
    from software_factory.loop.run_context import RunContext


@dataclass(frozen=True)
class NewerWork:
    # Each commit the run didn't make (TR-744-2), oldest first.
    commits: Sequence[NewerCommit]
    # Each file those commits changed that the run's work had changed too, other than
    # the acceptance test files. The implementer's session remembers these wrongly.
    changed_twice: Sequence[str]
    # Each acceptance test file that the acceptance branch or one of `commits` added or
    # changed.
    tests: Sequence[str]
    # Each one that either deleted.
    deleted_tests: Sequence[str]


async def newer_work(context: RunContext, on_github: OnGitHub) -> NewerWork:
    # Worked out again at each resume, and not from a job's record, since someone can
    # push to the PR while a continuation is stopped.
    copy, taken = context.working_copy, context.taken
    pushed = from_json(CommitId, context.jobs.last_push().get("commit"))
    tip = on_github.run_branch
    commits = await commits_between(copy, pushed, tip)
    others = {file for commit in commits for file in commit.files}
    fork = await in_copy(copy, "merge-base", on_github.default_branch, pushed)
    # A kept working copy can hold work that isn't on the PR.
    runs_own = await files_between(copy, fork, pushed)
    runs_own |= await files_between(copy, tip, "HEAD")
    tests = {
        *(await not_on_github(copy, taken, tip)),
        *others.intersection(taken.files),
    }
    deleted = {
        *taken.deleted,
        *others.intersection(taken.from_branch).difference(taken.files),
    }
    changed_twice = (others & runs_own) - tests - deleted
    return NewerWork(commits, sorted(changed_twice), sorted(tests), sorted(deleted))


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
            "Those commits changed these files, which your work had changed too. Read"
            " each one again, since it isn't as you left it.\n\n"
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
