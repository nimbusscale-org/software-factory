import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from software_factory.git.working_copy import run_branch_name
from software_factory.github.listed_calls import PROTECTED_FILES, protected_file_lines
from software_factory.loop.protected_files import ChangedProtectedFile
from software_factory.test_ask_before_merge import (
    OTHER_REPO,
    REPO,
    FakeGitHub,
    asked,
    before,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def github(tmp_path: Path) -> FakeGitHub:
    """GitHub with PR 4812, whose branch is checked out and which changes a protected
    file, and PR 77, which changes none."""
    github = FakeGitHub(tmp_path)
    github.add_pr(4812, ["ruff.toml"])
    github.add_pr(77, ["src/app.py"], branch="other")
    return github


@pytest.mark.parametrize(
    "command",
    [
        'echo "$(date)"',
        "git commit -m \"$(cat <<'EOF'\nDon't gh pr merge 4812 yet\nEOF\n)\"",
        "cat > notes.sh <<'EOF'\ngh pr merge 4812\nEOF\necho $HOME",
        "echo $HOME 'run `gh pr merge 4812`' # gh pr merge 4812",
        "gh pr merge --help",
        "gh pr merge 4812 --disable-auto",
        "echo gh pr merge 4812",
    ],
)
def test_prints_nothing_for_a_command_that_merges_nothing(
    github: FakeGitHub, command: str
) -> None:
    # Bug: the owner was asked about commands that change nothing.
    assert not before(github, command)


@pytest.mark.parametrize(
    "command",
    [
        "cd {checkout} && gh pr merge 77 --squash",
        "cd ~/checkout && gh pr merge 77 --squash",
        "git branch --merged | xargs git branch -d && gh pr merge 77 --squash",
        f"cd /tmp && gh pr merge 77 --repo {REPO}",
        "gh pr checks 77 --watch 2>&1 | tail -3; gh pr merge 77 -sd > log 2>&1",
        'gh pr merge 77 \\\n  --body "Closes $ISSUE" && cd /tmp && git push',
        "gh pr merge 77 --squash --body-file - <<'EOF'\nIt's done.\nEOF",
    ],
)
def test_prints_nothing_when_it_can_tell_that_no_protected_file_changes(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.setenv("HOME", str(github.checkout.parent))
    printed = before(github, command.format(checkout=github.checkout))

    # FR-812-4.
    assert not printed


@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge $PR --squash",
        'gh pr merge "$PR" --squash',
        "gh pr merge `cat pr.txt`",
        "gh pr merge 77 $FLAGS",
        "gh pr merge 77 --new-flag 4812",
        "git push && gh pr merge 77",
        "NOW=$(git push) gh pr merge 77",
        "echo $(case $X in a) gh pr merge 77;; esac)",
        "gh pr checkout 77 && gh pr merge",
        f"GH_REPO={OTHER_REPO} gh pr merge 77",
        f"export GH_REPO={OTHER_REPO}; gh pr merge 77",
        "echo 4812 | xargs gh pr merge",
        "bash -c 'gh pr merge 77'",
        f"bash -c 'gh pr -R {REPO} merge 77'",
        'echo "gh pr merge 77" | bash',
        f"gh repo set-default {OTHER_REPO} && gh pr merge 77",
        "/usr/bin/git push && gh pr merge 77",
        "git --git-dir /x/.git push && gh pr merge 77",
        "env -C /other gh pr merge 77",
        'echo "$(echo "a b" && gh pr merge 77)"',
        "gh pr merge 77 && echo 'no closing quote",
    ],
)
def test_asks_when_it_cannot_read_which_pr_a_command_merges(
    github: FakeGitHub, command: str
) -> None:
    printed = before(github, command)

    # FR-664-3.
    assert "can't tell" in asked(printed)


@pytest.mark.parametrize(
    "command",
    [
        f"gh pr -R {REPO} merge 4812",
        f"gh pr merge -dR{REPO} 4812",
        "if ! gh pr merge 4812; then echo failed; fi",
        "bash <<'EOF'\ngh pr merge 4812\nEOF",
        "cat <<'EOF' | bash\ngh pr merge 4812\nEOF",
        "cat <<'EOF' | sudo bash\ngh pr merge 4812\nEOF",
        "git push && gh pr merge 4812",
        "git push && gh pr merge",
        "gh pr merge $PR; gh pr merge 4812",
    ],
)
def test_names_the_pr_and_its_files_however_the_command_is_written(
    github: FakeGitHub, command: str
) -> None:
    reason = asked(before(github, command))

    # FR-664-2.
    assert "PR #4812" in reason
    assert "ruff.toml" in reason


def test_asks_about_a_run_pr_that_does_not_list_a_renamed_files_old_path(
    github: FakeGitHub,
) -> None:
    pull_request = github.add_pr(
        5, ["ruff.toml"], branch="factory/issue-123-20261129-140000"
    )
    pull_request["files"] = [
        {"filename": "ruff.toml", "previous_filename": "mypy.ini", "status": "renamed"}
    ]
    pull_request["body"] = "## Changes to protected files\n\n- `ruff.toml`: A rule.\n"

    # FR-664-1.
    assert "mypy.ini" in asked(before(github, "gh pr merge 5"))


def test_names_the_protected_files_found_when_github_does_not_list_every_file(
    github: FakeGitHub,
) -> None:
    pull_request = github.add_pr(5, ["ruff.toml"], branch="big")
    pull_request["changedFiles"] = 2

    reason = asked(before(github, "gh pr merge 5"))

    # FR-664-2, FR-664-3.
    assert "PR #5" in reason
    assert "ruff.toml" in reason


@pytest.mark.parametrize("call", ["files", "settings"])
def test_names_the_pr_when_github_does_not_give_its_files_or_the_settings(
    github: FakeGitHub, call: str
) -> None:
    github.failing = [call]

    # FR-664-2, FR-664-3.
    assert "PR #4812" in asked(before(github, "gh pr merge"))


def test_asks_about_a_run_pr_that_the_command_pushes_to_first(
    github: FakeGitHub,
) -> None:
    pull_request = github.add_pr(
        5, ["ruff.toml"], branch="factory/issue-123-20261129-140000"
    )
    pull_request["body"] = "## Changes to protected files\n\n- `ruff.toml`: A rule.\n"

    reason = asked(before(github, "git push && gh pr merge 5"))

    # FR-664-2, FR-664-3.
    assert "PR #5" in reason
    assert "ruff.toml" in reason


def test_asks_when_a_settings_file_is_too_big_for_github_to_give_its_text(
    github: FakeGitHub,
) -> None:
    gh = github.bin / "gh"
    # GitHub gives a file over 1 MB with no text, and `none` as its encoding.
    whole = '{"encoding": "base64", "content": content}'
    assert whole in gh.read_text()
    gh.write_text(
        gh.read_text().replace(whole, json.dumps({"encoding": "none", "content": ""}))
    )

    # FR-664-3.
    asked(before(github, "gh pr merge 77"))


def test_reads_the_branch_name_and_the_list_that_a_run_writes(
    github: FakeGitHub,
) -> None:
    branch = run_branch_name(123, datetime(2026, 11, 29, 14, tzinfo=UTC))
    pull_request = github.add_pr(5, ["ruff.toml", "mypy.ini"], branch=branch)
    lines = protected_file_lines(
        [
            ChangedProtectedFile("ruff.toml", "A rule.\n\n## Changes\nMore."),
            ChangedProtectedFile("mypy.ini", None),
        ]
    )
    pull_request["body"] = f"## {PROTECTED_FILES}\n\n" + "\n".join(lines)

    # TD-664-1, TD-664-2.
    assert not before(github, "gh pr merge 5")
