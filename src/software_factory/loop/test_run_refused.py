import os
from pathlib import Path

import pytest

from software_factory.conftest import run_git
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    fake_github,
    push_settings,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery


@pytest.mark.parametrize(
    "case",
    [
        (
            "[turn_budgets]\nimplementer = 0\n",
            "turn_budgets.implementer: Input should be greater than or equal to 1",
        ),
        (
            '[turn_budgets]\nimplementer = "3"\n',
            "turn_budgets.implementer: Input should be a valid integer",
        ),
        (
            "[turn_budgets]\nimplementer = 2.0\n",
            "turn_budgets.implementer: Input should be a valid integer",
        ),
        ('[check_docs]\nignore = "evals/"\n', "check_docs.ignore: Input should be"),
        ("turn_cap = 2\n", "turn_cap: Extra inputs are not permitted"),
        ("[turn_budgets]\nimplementer = \n", "isn't valid TOML"),
    ],
)
def test_setting_that_isnt_valid_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, case: tuple[str, str]
) -> None:
    settings_file, reason = case
    push_settings(author, settings_file)
    github = fake_github()

    # FR-26.
    with pytest.raises(RunRefusedError, match=reason):
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))


def test_issue_that_cant_be_read_refuses_the_run(remote: Path, tmp_path: Path) -> None:
    github = fake_github()
    github.broken.add("ReadIssue")

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-122.
    assert "doesn't fit its schema" in str(refused.value)


def test_settings_file_that_isnt_utf_8_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    (author / "software-factory.toml").write_bytes(
        "[turn_budgets] # café\n".encode("latin-1")
    )
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Add the settings", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)
    github = fake_github()

    # FR-26.
    with pytest.raises(RunRefusedError, match="isn't UTF-8 text"):
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))


def test_remote_that_cant_be_cloned_refuses_the_run(tmp_path: Path) -> None:
    github = fake_github()
    missing = tmp_path / "missing.git"

    # FR-78.
    with pytest.raises(RunRefusedError, match="git clone"):
        start_run(services(github, ScriptedQuery([]), missing, tmp_path / "home"))


def test_failed_clone_with_an_error_that_isnt_utf_8_refuses_the_run(
    tmp_path: Path,
) -> None:
    github = fake_github()
    # Git's error names the path, so its error isn't UTF-8 either.
    missing = Path(os.fsdecode(bytes(tmp_path) + b"/caf\xe9.git"))

    # Bug: a failed clone whose error wasn't UTF-8 was reported as a settings file
    # that isn't UTF-8.
    with pytest.raises(RunRefusedError, match="git clone"):
        start_run(services(github, ScriptedQuery([]), missing, tmp_path / "home"))
