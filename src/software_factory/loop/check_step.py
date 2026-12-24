"""The check step that FR-162 calls for, and what it tells the implementer and the
owner when it fails. Also the doc check the admission phase runs."""

import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.git.review_copy import review_diff
from software_factory.git.working_copy import changed_files, in_copy, start_has_folder
from software_factory.loop.contract import (
    LISTED_FILES,
    OUTPUT_LINES,
    TIME_LIMIT_SECONDS,
    ContractError,
    TargetResult,
    end_of,
    listed,
    longest_run,
    run_target,
    start_in_folder,
    wait_for,
    working_copy_folder,
)
from software_factory.loop.new_item_ids import misnumbered_items
from software_factory.loop.protected_files import (
    changed_protected_files,
    no_reason_failure,
)

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from pathlib import Path

    from software_factory.git.command import CommitId
    from software_factory.git.working_copy import WorkingCopy
    from software_factory.roles.implementer import ImplementerResult

DOC_CHECK_SCRIPT = ("skills", "standards", "check_docs.py")
# The docs folder the doc check script checks.
DOCS = "docs"
TEST_CHECK_SCRIPT = ("skills", "standards", "check_tests.py")
# The test check's exit code when it flags a test (FR-169). Any other exit code but 0
# fails the step on the script's stderr, with any tests it flagged.
FLAGGED = 1
# The start of each line the doc check prints for a broken rule. Only these lines fail
# the check step (FR-166).
RULE = "RULE "


class CheckStepError(Exception):
    """The implementer's result still fails the check step after its last try. The
    message says what failed, with its output (FR-164)."""


@dataclass(frozen=True)
class CheckFailure:
    # What failed, as a heading names it, such as "`make check`".
    check: str
    # Sentences on how it failed, such as its exit code, then the end of its output.
    how_it_failed: str


@dataclass(frozen=True)
class ComparedWith:
    """What the check step compares the run's work with."""

    # The commit of the default branch that the doc check compares with.
    default_branch: CommitId
    # The commits whose spec items the check of new items' IDs doesn't count as new.
    items_from: Sequence[CommitId]
    # The commit that the check of reasons for protected files compares with.
    protected_files_from: CommitId
    # The only paths that check counts, or None when it counts each one that differs.
    own_files: Collection[str] | None = None


@dataclass(frozen=True)
class CheckedResult:
    """One of the implementer's committed results, and what the check step checks it
    against."""

    result: ImplementerResult
    # The run's issue.
    issue_number: int
    compared: ComparedWith
    # The project's protected files, as its settings set them.
    protected_paths: Sequence[str]


async def check_step(
    working_copy: WorkingCopy,
    acceptance_test_files: Sequence[str],
    standards_plugin: Path,
    checked: CheckedResult,
) -> list[CheckFailure]:
    """Each part of the check step that fails on the implementer's committed result
    (FR-162).

    It runs every part, so the implementer gets every failure at once.
    """
    failures = []
    how = await target_failure(working_copy, ("check",))
    if how is not None:
        failures.append(CheckFailure("`make check`", how))
    for file in acceptance_test_files:
        how = await target_failure(working_copy, ("test", f"FILE={file}"))
        if how is not None:
            failures.append(CheckFailure(f"The acceptance test file `{file}`", how))
    base = checked.compared.default_branch
    how = await doc_check_failure(working_copy, standards_plugin, base)
    if how is not None:
        failures.append(CheckFailure("The doc check", how))
    how = await failed_test_check(working_copy, standards_plugin)
    if how is not None:
        failures.append(CheckFailure("The test check", how))
    how = await new_item_ids_failure(working_copy, checked)
    if how is not None:
        failures.append(CheckFailure("The check of new spec items' IDs", how))
    failure = await protected_files_failure(working_copy, checked)
    if failure is not None:
        failures.append(failure)
    return failures


PROTECTED_FILES_CHECK = "The check of reasons for protected files"


async def protected_files_failure(
    working_copy: WorkingCopy, checked: CheckedResult
) -> CheckFailure | None:
    """How the check of FR-647-2 failed on the last commit, or None when it passed."""
    compared = checked.compared
    work = await review_diff(working_copy, compared.protected_files_from)
    changed = [
        change
        for change in await changed_protected_files(
            working_copy, work, checked.protected_paths, checked.result
        )
        if compared.own_files is None or change.file in compared.own_files
    ]
    how = no_reason_failure(changed, work.start)
    return None if how is None else CheckFailure(PROTECTED_FILES_CHECK, how)


async def with_protected_files_checked_again(
    working_copy: WorkingCopy,
    failures: Sequence[CheckFailure],
    checked: CheckedResult,
) -> list[CheckFailure]:
    """`failures`, from the check step on the work as it stands, with the check of
    FR-647-2 run again on `checked`'s result."""
    kept = [f for f in failures if f.check != PROTECTED_FILES_CHECK]
    failure = await protected_files_failure(working_copy, checked)
    return kept if failure is None else [*kept, failure]


async def target_failure(
    working_copy: WorkingCopy, arguments: Sequence[str]
) -> str | None:
    """How `make <arguments>` failed on the last commit, or None when it passed.

    A run that leaves files git doesn't ignore fails (FR-108 for an acceptance test
    file), and the files are put back (FR-109 for one), since the run would otherwise
    commit them with the work. The next part of the check step would also find them,
    and fail for them.
    """
    result = await run_target(arguments, working_copy_folder(working_copy))
    left = await changed_files(working_copy)
    if left:
        await remove_left_files(working_copy)
    if result.exit_code != 0 or left:
        return how_it_failed(result, left)
    return None


async def remove_left_files(working_copy: WorkingCopy) -> None:
    """Puts the working copy back as its last commit has it, apart from the files git
    ignores, such as what the project setup built.
    """
    await in_copy(
        working_copy,
        *("reset", "--hard", "--quiet", "--recurse-submodules", "HEAD"),
    )
    # A second --force, since git otherwise leaves a git repo the make target made,
    # and the next commit's `git add --all` would fail on it.
    await in_copy(working_copy, "clean", "-d", "--force", "--force", "--quiet")


def how_it_failed(result: TargetResult, left: Sequence[str]) -> str:
    if result.exit_code is None:
        ended = f"It ran past its time limit of {TIME_LIMIT_SECONDS / 60:g} minutes."
    elif result.exit_code != 0:
        ended = f"It failed with exit code {result.exit_code}."
    else:
        ended = "It passed."
    if left:
        ended += (
            f" It added or changed files that git doesn't ignore: {listed(left)}. The"
            " run put them back, since it would otherwise commit them with the work."
        )
    return ended + result.output_end


async def doc_check_failure(
    working_copy: WorkingCopy, standards_plugin: Path, default_branch: CommitId
) -> str | None:
    """How the doc check failed on the last commit, or None when it passed.

    A RULE line fails it, and so does a run of the script that fails.
    """
    ran = await run_doc_check(working_copy, standards_plugin, default_branch)
    if ran.exit_code != 0:
        return script_failure(ran)
    rules = rule_lines(ran)
    if not rules:
        return None
    return broken_rules(rules, OUTPUT_LINES)


async def check_default_branch_docs(
    working_copy: WorkingCopy, standards_plugin: Path
) -> None:
    """Meets FR-360-1. Call it before the run changes the working copy, since it
    checks the docs in the copy as they stand.

    Raises ContractError when the doc check fails on the commit the run starts from.
    Checks nothing when that commit has no docs folder, since the script can't run
    without it.
    """
    if not await start_has_folder(working_copy, DOCS):
        return
    ran = await run_doc_check(working_copy, standards_plugin, working_copy.start)
    if ran.exit_code != 0:
        # The project's docs may be fine, so the reason doesn't ask the owner to fix
        # them.
        message = (
            "The doc check script failed on the project's default branch, so the"
            " factory couldn't check its docs, and refuses the run."
            f" {script_failure(ran)}"
        )
        raise ContractError(message)
    rules = rule_lines(ran)
    if not rules:
        return
    message = (
        "The doc check failed on the project's default branch, so the factory refuses"
        " runs on the project until it's fixed there. Fix the default branch, then"
        # Meets FR-360-2.
        f" start the run again. {broken_rules(rules, LISTED_FILES)}"
    )
    raise ContractError(message)


async def run_doc_check(
    working_copy: WorkingCopy, standards_plugin: Path, default_branch: CommitId
) -> ScriptRun:
    """Runs the doc check script against `default_branch`, a commit of the branch the
    run's PR merges into."""
    script = standards_plugin.joinpath(*DOC_CHECK_SCRIPT)
    command = ("python3", str(script), DOCS, default_branch)
    return await run_script(command, working_copy)


def script_failure(ran: ScriptRun) -> str:
    return how_it_failed(TargetResult(ran.exit_code, ran.errors_end), [])


def rule_lines(ran: ScriptRun) -> list[str]:
    return [line for line in ran.lines if line.startswith(RULE)]


def broken_rules(rules: Sequence[str], most_lines: int) -> str:
    """The RULE lines as a reason's text, showing at most `most_lines` of them."""
    intro = "It printed these RULE lines, each a broken rule:"
    return intro + fenced(rules, "RULE lines", most_lines)


async def failed_test_check(
    working_copy: WorkingCopy, standards_plugin: Path
) -> str | None:
    """How the test check failed on the last commit, or None when it passed.

    A test it flags fails it (FR-169), and so does a run of the script that fails.
    """
    script = standards_plugin.joinpath(*TEST_CHECK_SCRIPT)
    ran = await run_script(("python3", str(script)), working_copy)
    if ran.exit_code == 0:
        return None
    flagged = ""
    if ran.lines:
        flagged = (
            "It printed these tests, each with its file and line. None of them has a"
            " comment in its body that names the rule it checks, a spec ID or a bug,"
            " as `tests.md` in the factory standards says:"
        ) + fenced(ran.lines, "tests")
    if ran.exit_code == FLAGGED and flagged:
        return flagged
    # The flagged tests go with the failure, so the implementer can fix both in one try.
    failed = how_it_failed(TargetResult(ran.exit_code, ran.errors_end), [])
    return f"{failed}\n\n{flagged}" if flagged else failed


async def new_item_ids_failure(
    working_copy: WorkingCopy, checked: CheckedResult
) -> str | None:
    """How the check of new spec items' IDs failed on the last commit, or None when it
    passed (FR-468-1)."""
    misnumbered = await misnumbered_items(
        working_copy, checked.issue_number, checked.compared.items_from
    )
    if not misnumbered:
        return None
    lines = [
        f"{item.spec}: {item.item_id} should have an ID in the form {item.form}"
        for item in misnumbered
    ]
    return (
        "The run's work adds these spec items, and their IDs don't have the issue form"
        f" for this run's issue, #{checked.issue_number}: the item's prefix, the"
        " issue's number and a count, as `changing-items.md` in the factory standards"
        " says. Each line names a spec, an item's ID, and the form its ID should have:"
    ) + fenced(lines, "items")


@dataclass(frozen=True)
class ScriptRun:
    # None when it ran past its time limit.
    exit_code: int | None
    lines: list[str]
    # The end of what it wrote to stderr, as a code block that follows a reason.
    errors_end: str


async def run_script(command: Sequence[str], working_copy: WorkingCopy) -> ScriptRun:
    """Runs one of the standards plugin's scripts in the working copy, as its user."""
    folder = working_copy_folder(working_copy)
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = await start_in_folder(
            command, folder, (output, errors), TIME_LIMIT_SECONDS
        )
        code = await wait_for(process, TIME_LIMIT_SECONDS)
        output.seek(0)
        lines = output.read().decode(errors="replace").splitlines()
        return ScriptRun(code, lines, end_of(errors))


def fenced(lines: Sequence[str], what: str, most_lines: int = OUTPUT_LINES) -> str:
    """The first `most_lines` lines of a script's output, as a code block that follows
    a reason. `what` names the lines, for the count of the ones left out."""
    shown = "\n".join(lines[:most_lines])
    more = len(lines) - most_lines
    if more > 0:
        shown += f"\n... and {more} more {what}"
    # A fence longer than any run of backticks in the lines, so none of them ends the
    # block.
    fence = "`" * max(3, longest_run(shown, "`") + 1)
    return f"\n\n{fence}\n{shown}\n{fence}"


def failures_text(failures: Sequence[CheckFailure]) -> str:
    """Each failure, under a heading that names it."""
    return "\n\n".join(f"### {f.check}\n\n{f.how_it_failed}" for f in failures)


def retry_message(failures: Sequence[CheckFailure]) -> str:
    """The message that gives the implementer the check step's failures (FR-163).

    Its sentence on acceptance test files restates FR-597-1.
    """
    return (
        "The workflow ran its checks on your result, and these failed, so no review of"
        " it has started. Fix each one, then hand back your result. This message has no"
        " findings, so your result declines none. You can change only the comment lines"
        " of an acceptance test file. Run one with `make test FILE=<path>`.\n\n"
        f"{failures_text(failures)}\n"
    )


def ending_reason(failures: Sequence[CheckFailure], tries: int) -> str:
    """The reason a run ends with when its check step still fails (FR-164)."""
    return (
        "The implementer's result failed the workflow's checks, and still failed them"
        f" after {tries} tries to fix it.\n\n"
        f"{failures_text(failures)}"
    )
