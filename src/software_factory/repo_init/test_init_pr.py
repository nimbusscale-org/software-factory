from datetime import timedelta
from typing import TYPE_CHECKING

from software_factory.conftest import commit_file, run_git
from software_factory.github.fake_github import FakePullRequest
from software_factory.repo_init import command
from software_factory.repo_init.conftest import (
    INIT_BRANCH,
    READS,
    STARTED_AT,
    file_on,
    init,
    refs,
    tip,
    use_github_for_the_check_command,
)
from software_factory.repo_init.fake_init_github import FakeInitGitHub
from software_factory.repo_init.files import (
    WORKFLOW_FILE,
)

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_running_again_while_the_pr_is_open_changes_nothing(remote: Path) -> None:
    github = FakeInitGitHub()
    first = init(github, remote)
    github.operations.clear()
    before = refs(remote)

    again = init(github, remote)
    check = init(github, remote, check=True)

    # FR-56.
    assert again.lines == []
    assert again.pull_request is not None
    assert first.pull_request is not None
    assert again.pull_request.url == first.pull_request.url
    assert refs(remote) == before
    assert len(github.pull_requests) == 1
    assert set(github.operations) <= READS
    # FR-57.
    assert check.lines == []


def test_command_says_the_setup_waits_on_the_open_pr(
    remote: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    github = FakeInitGitHub()
    init(github, remote)

    use_github_for_the_check_command(github, remote, monkeypatch)

    command.main()

    # Bug: while the init script's PR was open, the script said the repo was set up,
    # though nothing had reached its default branch.
    out = capsys.readouterr().out
    assert "take effect once it's merged" in out
    assert "is set up for the factory" not in out


def test_a_new_init_pr_gets_a_new_branch_and_leaves_the_old_one(
    remote: Path,
) -> None:
    github = FakeInitGitHub()
    init(github, remote)
    # Closed without merging, so the repo still isn't set up.
    github.closed.update(p.number for p in github.pull_requests)
    old_tip = tip(remote, INIT_BRANCH)
    github.pull_requests.append(
        FakePullRequest(number=200, base="main", head="feature", title="", body="")
    )

    result = init(github, remote, started_at=STARTED_AT + timedelta(days=1))

    # FR-58.
    new_branch = "factory/init-20261129-174613"
    assert result.pull_request is not None
    opened = next(
        p for p in github.pull_requests if p.number == result.pull_request.number
    )
    assert (opened.head, opened.base) == (new_branch, "main")
    assert tip(remote, INIT_BRANCH) == old_tip
    assert file_on(remote, new_branch, WORKFLOW_FILE) is not None


def test_while_the_pr_is_open_init_adds_to_its_branch(
    remote: Path, author: Path
) -> None:
    github = FakeInitGitHub()
    first = init(github, remote)
    run_git("fetch", "--quiet", "origin", INIT_BRANCH, cwd=author)
    run_git("switch", "--quiet", INIT_BRANCH, cwd=author)
    commit_file(author, WORKFLOW_FILE, "name: Add to board\n")
    run_git("push", "--quiet", "origin", INIT_BRANCH, cwd=author)
    pushed = tip(remote, INIT_BRANCH)
    before = run_git("for-each-ref", "--format=%(refname)", cwd=remote)

    again = init(github, remote, started_at=STARTED_AT + timedelta(days=1))

    # FR-58.
    assert again.pull_request is not None
    assert first.pull_request is not None
    assert again.pull_request.url == first.pull_request.url
    assert len(github.pull_requests) == 1
    assert run_git("for-each-ref", "--format=%(refname)", cwd=remote) == before
    assert run_git("rev-parse", f"{INIT_BRANCH}^", cwd=remote) == pushed
    assert "actions/add-to-project@" in (
        file_on(remote, INIT_BRANCH, WORKFLOW_FILE) or ""
    )
