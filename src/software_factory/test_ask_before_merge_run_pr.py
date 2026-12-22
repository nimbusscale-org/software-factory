from typing import TYPE_CHECKING

import pytest

from software_factory.test_ask_before_merge import FakeGitHub, asked, before

if TYPE_CHECKING:
    from pathlib import Path

RUN_BRANCH = "factory/issue-123-20261129-140000"


@pytest.fixture
def github(tmp_path: Path) -> FakeGitHub:
    return FakeGitHub(tmp_path)


def run_description(*lines: str) -> str:
    """A run's PR description that lists protected files in `lines`."""
    listed = "\n".join(lines)
    return (
        "Closes #123\n\nAdds a rule.\n\n"
        "## Decisions on open points\n\n"
        "- On this text:\n\n  > Keep `mypy.ini` strict.\n\n"
        "  It left unclear: Which rules.\n\n  The implementer chose: All of them.\n\n"
        f"## Changes to protected files\n\n{listed}\n\n"
        "Made by factory version `abc1234`.\n"
    )


def test_prints_nothing_for_a_run_pr_that_lists_each_protected_file(
    github: FakeGitHub,
) -> None:
    pull_request = github.add_pr(
        4812, ["src/app.py", "ruff.toml", "mypy.ini"], branch=RUN_BRANCH
    )
    pull_request["body"] = run_description(
        "- `ruff.toml`: The issue asks for a rule.\n\n  It's one line.",
        "- `mypy.ini`: The implementer's last result gives no reason.",
    )

    # FR-664-1.
    assert not before(github, "gh pr merge 4812")


@pytest.mark.parametrize(
    ("branch", "lines"),
    [
        (RUN_BRANCH, ["- `ruff.toml`: The issue asks for a rule."]),
        (RUN_BRANCH, ["- `ruff.toml`: It has to match `mypy.ini`."]),
        ("work", ["- `ruff.toml`: A rule.", "- `mypy.ini`: A setting."]),
        (
            "factory/issue-123-lint",
            ["- `ruff.toml`: A rule.", "- `mypy.ini`: A setting."],
        ),
    ],
    ids=["one-missing", "only-in-a-reason", "not-a-run", "not-a-run-branch-name"],
)
def test_asks_about_a_pr_that_is_not_a_run_pr_with_each_file_listed(
    github: FakeGitHub, branch: str, lines: list[str]
) -> None:
    pull_request = github.add_pr(4812, ["ruff.toml", "mypy.ini"], branch=branch)
    pull_request["body"] = run_description(*lines)

    reason = asked(before(github, "gh pr merge 4812"))

    # FR-664-1, FR-664-2.
    assert "ruff.toml" in reason
    assert "mypy.ini" in reason
