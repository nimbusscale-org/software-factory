from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    RUN_BRANCH,
    SeenReviewCopies,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunEndedError, RunRefusedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage, RoleTurn

ACCEPTANCE_BRANCH = "acceptance/issue-7"
# Each test file is a shell script that the project's `test` target runs.
MAKEFILE_WITH_TEST = "setup:\n\t@true\n\ncheck:\n\t@true\n\ntest:\n\t@sh '$(FILE)'\n"
PASSED_BEFORE = "## Acceptance test files that passed before the implementer started"
CHANGED = (
    "## Acceptance test files the implementer changed, which the workflow put back"
)


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE_WITH_TEST})
    return author


def push_acceptance_branch(
    author: Path, files: Mapping[str, str], deleted: Sequence[str] = ()
) -> None:
    """Puts the issue's acceptance branch on GitHub, from the default branch."""
    run_git("switch", "--quiet", "--create", ACCEPTANCE_BRANCH, cwd=author)
    for name in deleted:
        run_git("rm", "--quiet", name, cwd=author)
    push_files_to(author, files, ACCEPTANCE_BRANCH)
    run_git("switch", "--quiet", "main", cwd=author)


def push_files_to(author: Path, files: Mapping[str, str], branch: str) -> None:
    for name, text in files.items():
        (author / name).parent.mkdir(parents=True, exist_ok=True)
        (author / name).write_text(text)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", f"Change {branch}", cwd=author)
    run_git("push", "--quiet", "origin", branch, cwd=author)


def thinks_wrong(turn: RoleTurn, wrong: JsonValue) -> RoleTurn:
    """The implementer's turn, with `wrong` as an acceptance test it thinks is wrong."""

    def play(cwd: Path) -> list[RawMessage]:
        messages = turn.play(cwd)
        for message in messages:
            result = message.get("structured_output")
            if isinstance(result, dict):
                result["wrong_acceptance_tests"] = [wrong]
        return messages

    return replace(turn, play=play)


def run_branch_commits(remote: Path) -> list[str]:
    return run_git("rev-list", "--reverse", f"main..{RUN_BRANCH}", cwd=remote).split()


def test_run_takes_the_acceptance_tests_and_runs_them_before_the_work(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    tests = {
        "tests/passes[a].sh": "exit 0\n",
        "tests/needs_tiles.sh": "test -f TILES.md\n",
    }
    push_acceptance_branch(author, tests)
    # The default branch moves on after the acceptance branch leaves it.
    push_files_to(author, {"NOTES.md": "Notes\n"}, "main")
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([], seen),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    first, *_ = run_branch_commits(remote)
    first_files = run_git("diff", "--name-only", "-z", "main", first, cwd=remote)
    # FR-67.
    assert sorted(filter(None, first_files.split("\0"))) == sorted(tests)
    # FR-67: the run branch still starts from the latest default branch.
    assert run_git("rev-parse", f"{first}~1", cwd=remote) == run_git(
        "rev-parse", "main", cwd=remote
    )
    # TR-3: the acceptance test files aren't the implementer's work.
    [quality_copy] = seen.copies
    assert run_git("diff", "HEAD", "--name-only", cwd=quality_copy) == "TILES.md"
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-72.
    assert f"{PASSED_BEFORE}\n\n- `tests/passes[a].sh`\n" in comment
    assert "needs_tiles" not in comment


def test_comment_says_none_when_no_acceptance_test_passed_before(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {"tests/needs_tiles.sh": "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-72.
    assert f"{PASSED_BEFORE}\n\nNone.\n" in comment
    # FR-73.
    assert f"{CHANGED}\n\nNone.\n" in comment


def test_run_with_no_acceptance_branch_lists_no_acceptance_test_files(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-72, FR-73: only a run with acceptance test files has the lists.
    assert "Acceptance test files" not in comment
    # FR-67: with no acceptance branch, the implementer's commit is the first.
    assert len(run_branch_commits(remote)) == 1


def test_implementers_changes_to_acceptance_test_files_are_put_back_and_listed(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    tests = {
        "tests/needs_tiles.sh": "test -f TILES.md\n",
        "tests/needs_more.sh": "grep -q More TILES.md\n",
        "tests/untouched.sh": "test -f TILES.md\n",
    }
    push_acceptance_branch(author, tests)
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", "tests/needs_tiles.sh": "exit 0\n"},
                "Add the tiles",
            ),
            quality_reviewer_turn([finding("important", "Too few tiles.")], seen),
            doc_reviewer_turn(),
            implementer_turn(
                {"TILES.md": "More tiles\n", "tests/needs_more.sh": None},
                "Add more tiles",
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    first, *work = run_branch_commits(remote)
    # FR-68: each file is as the run's first commit has it, in every commit after it.
    for commit in work:
        assert run_git("diff", "--name-only", first, commit, cwd=remote) == "TILES.md"
    # TR-3: the review diff holds none of the implementer's changes to them.
    [quality_copy] = seen.copies
    assert run_git("diff", "HEAD", "--name-only", cwd=quality_copy) == "TILES.md"
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-73: from each of the implementer's results, in the order of the files.
    assert (
        f"{CHANGED}\n\n- `tests/needs_more.sh`\n- `tests/needs_tiles.sh`\n"
    ) in comment
    assert "`tests/untouched.sh`" not in comment.split(CHANGED)[1]


def test_implementer_of_a_run_with_acceptance_tests_is_told_of_them(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {"tests/needs_tiles.sh": "test -f TILES.md\n"})
    wrong: JsonValue = {
        "file": "tests/needs_tiles.sh",
        "test": "needs_tiles",
        "reason": "FR-3 names no file of tiles.",
    }
    roles = ScriptedQuery(
        [
            thinks_wrong(
                implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"), wrong
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    [options] = roles.options_of(IMPLEMENTER.name)
    assert isinstance(options.system_prompt, dict)
    # FR-69: the prompt names the run's acceptance test files.
    assert "- `tests/needs_tiles.sh`\n" in str(options.system_prompt.get("append"))
    # FR-68: the edit guard is on.
    assert options.hooks is not None
    [opened] = github.pull_requests
    # FR-74.
    assert (
        "## Acceptance tests the implementer thinks are wrong\n\n"
        "- `needs_tiles`, in `tests/needs_tiles.sh`: FR-3 names no file of tiles.\n"
    ) in opened.body


def test_change_only_to_an_acceptance_test_file_is_no_work(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {"tests/needs_tiles.sh": "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [implementer_turn({"tests/needs_tiles.sh": "exit 0\n"}, "Pass the test")]
    )
    github = fake_github()

    with pytest.raises(RunEndedError) as ended:
        start_run(services(github, roles, remote, tmp_path / "home"))

    # TR-35, FR-14: once the file is put back, the result changed no file, and the
    # reason says the implementer changed the acceptance tests.
    assert (
        "without changing any file but acceptance tests.\n\nThe implementer changed"
        " acceptance test files, and the run put each one back as its first commit"
        " has it: `tests/needs_tiles.sh`."
    ) in str(ended.value)
    assert not github.pull_requests


def test_run_that_ends_without_a_pr_puts_back_the_acceptance_test_files(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {"tests/needs_tiles.sh": "test -f TILES.md\n"})
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Tiles\n", "tests/needs_tiles.sh": "exit 0\n"},
                "Add the tiles",
                stopped="`make check` failed to run.",
            )
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    first, left = run_branch_commits(remote)
    # FR-68: the changes no result holds leave the file as the first commit has it.
    assert run_git("diff", "--name-only", first, left, cwd=remote) == "TILES.md"
    [comment] = github.comments[github.issue(ISSUE_NUMBER).id]
    # FR-14: the comment names each acceptance test file the run put back.
    assert "the run put each one back as its first commit has it:" in comment
    assert "`tests/needs_tiles.sh`" in comment


def test_acceptance_branch_that_changes_a_file_on_the_default_branch_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(
        author,
        {"README.md": "Changed\n", "tests/tiles.sh": "exit 1\n"},
        deleted=["docs/technical-spec.md"],
    )
    github = fake_github()

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-66.
    assert (
        "adds, changes or deletes files that are on the default branch:"
        " `README.md`, `docs/technical-spec.md`."
    ) in str(refused.value)
    assert "tests/tiles.sh" not in str(refused.value)
    # FR-77.
    assert github.operations == ["ReadIssue"]


@pytest.mark.parametrize(
    "on_default",
    [
        {"tests/tiles.sh": "exit 0\n"},
        # A file where the acceptance branch has a folder.
        {"tests": "Not a folder\n"},
    ],
)
def test_acceptance_branch_that_adds_a_file_the_default_branch_has_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, on_default: Mapping[str, str]
) -> None:
    push_acceptance_branch(author, {"tests/tiles.sh": "exit 1\n"})
    push_files_to(author, on_default, "main")
    github = fake_github()

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-66.
    assert "on the default branch: `tests/tiles.sh`." in str(refused.value)
    # FR-77.
    assert github.operations == ["ReadIssue"]


def test_acceptance_test_that_leaves_a_file_ends_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(author, {"tests/tiles.sh": "touch left.txt\n"})
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-13, FR-14: `make test` follows the project contract's rule on files.
    assert not github.pull_requests
    assert board_status(github) == "Needs attention"
    [comment] = github.comments[github.issue(ISSUE_NUMBER).id]
    assert (
        "`make test FILE=tests/tiles.sh` added or changed files that git doesn't"
        " ignore: `left.txt`."
    ) in comment
