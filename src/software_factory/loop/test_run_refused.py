import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    board_status,
    fake_github,
    push_settings,
    services,
    start_run,
)
from software_factory.loop.run import RunRefusedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from software_factory.github.fake_github import FakeGitHub


def assert_refused_on_github(github: FakeGitHub, reason: str) -> None:
    # FR-123.
    assert board_status(github) == "Needs attention"
    # FR-124.
    [comment] = github.comments.get(github.issue(ISSUE_NUMBER).id, [])
    assert reason in comment


@pytest.mark.parametrize(
    "case",
    [
        ("rounds = 0\n", "rounds: Input should be greater than or equal to 1"),
        ('rounds = "3"\n', "rounds: Input should be a valid integer"),
        ("rounds = 2.0\n", "rounds: Input should be a valid integer"),
        ("[turn_caps]\nimplementer = -1\n", "turn_caps.implementer: Input should"),
        ('[check_docs]\nignore = "evals/"\n', "check_docs.ignore: Input should be"),
        ("round = 2\n", "round: Extra inputs are not permitted"),
        ("rounds = \n", "isn't valid TOML"),
    ],
)
def test_setting_that_isnt_valid_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, case: tuple[str, str]
) -> None:
    settings_file, reason = case
    push_settings(author, settings_file)
    github = fake_github()

    # FR-26.
    with pytest.raises(RunRefusedError, match=reason) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    assert_refused_on_github(github, str(refused.value))


def test_fewer_than_1_round_from_the_command_refuses_the_run(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()

    # FR-26.
    with pytest.raises(RunRefusedError, match="at least 1 round"):
        start_run(
            services(github, ScriptedQuery([]), remote, tmp_path / "home"), rounds=0
        )

    # FR-123, FR-124: a setting the run was started with leaves the issue alone.
    assert github.operations == []


def test_issue_that_cant_be_read_refuses_the_run(remote: Path, tmp_path: Path) -> None:
    github = fake_github()
    github.broken.add("ReadIssue")

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-122.
    assert "doesn't fit its schema" in str(refused.value)
    # FR-125.
    assert "The issue couldn't be read, so it has no comment" in str(refused.value)
    assert github.operations == ["ReadIssue"]


def test_plan_that_cant_be_read_refuses_the_run(remote: Path, tmp_path: Path) -> None:
    github = fake_github()
    github.broken.add("ReadPlanComments")

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-78, FR-122: the issue's plan state is read in the admission phase.
    assert "doesn't fit its schema" in str(refused.value)
    assert_refused_on_github(github, str(refused.value))


def test_github_failing_as_the_run_is_refused_still_gives_the_reason(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(author, "rounds = 0\n")
    github = fake_github()
    github.broken.add("AddComment")

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    message = str(refused.value)
    # FR-122.
    assert message.startswith("The project's software-factory.toml has a setting")
    # FR-125.
    assert "GitHub failed, so the issue may have no comment that says why" in message
    assert board_status(github) is None


def test_settings_file_that_isnt_utf_8_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    (author / "software-factory.toml").write_bytes(
        "rounds = 2 # café\n".encode("latin-1")
    )
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Add the settings", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = fake_github()

    # FR-26.
    with pytest.raises(RunRefusedError, match="isn't UTF-8 text") as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    assert_refused_on_github(github, str(refused.value))


def test_remote_that_cant_be_cloned_refuses_the_run(tmp_path: Path) -> None:
    github = fake_github()
    missing = tmp_path / "missing.git"

    # FR-78.
    with pytest.raises(RunRefusedError, match="git clone") as refused:
        start_run(services(github, ScriptedQuery([]), missing, tmp_path / "home"))

    assert_refused_on_github(github, str(refused.value))


def test_failed_clone_with_an_error_that_isnt_utf_8_refuses_the_run(
    tmp_path: Path,
) -> None:
    github = fake_github()
    # Git's error names the path, so its error isn't UTF-8 either.
    missing = Path(os.fsdecode(bytes(tmp_path) + b"/caf\xe9.git"))

    # Bug: a failed clone whose error wasn't UTF-8 was reported as a settings file
    # that isn't UTF-8.
    with pytest.raises(RunRefusedError, match="git clone") as refused:
        start_run(services(github, ScriptedQuery([]), missing, tmp_path / "home"))

    assert_refused_on_github(github, str(refused.value))
