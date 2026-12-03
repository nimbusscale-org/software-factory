import os
import shutil
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.git.working_copy import Remote
from software_factory.github.pull_request import OpenedPullRequestError
from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    RUN_BRANCH,
    RUN_FOLDER,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
    stopped_quality_reviewer_turn,
)
from software_factory.loop.run import RunEndedError
from software_factory.roles.fake_agent_sdk import (
    RawMessage,
    RoleTurn,
    ScriptedQuery,
    Timing,
    result_message,
    saved_response,
)
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub


def issue_comments(github: FakeGitHub) -> list[str]:
    return github.comments.get(github.issue(ISSUE_NUMBER).id, [])


def assert_ended_without_pr(github: FakeGitHub, reason: str) -> None:
    # FR-13, FR-14.
    assert not github.pull_requests
    assert board_status(github) == "Needs attention"
    [comment] = issue_comments(github)
    assert reason in comment


def test_role_with_no_result_ends_the_run(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            RoleTurn(
                IMPLEMENTER.name,
                lambda _: saved_response("success_without_structured_output"),
            )
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError, match="without handing back a result"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert_ended_without_pr(github, "The implementer ended without handing back")
    # TR-8.
    assert not any((tmp_path / "home" / "working-copies").rglob("*.*"))


def test_result_that_doesnt_fit_its_schema_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    def reviewer_with_no_findings_field(_: Path) -> list[RawMessage]:
        return [result_message(structured_output={"status": "done", "reason": "."})]

    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            RoleTurn(QUALITY_REVIEWER, reviewer_with_no_findings_field),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    # TR-30, FR-80.
    with pytest.raises(RunEndedError, match="doesn't fit its result schema"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert_ended_without_pr(github, "The quality reviewer's result doesn't fit")


STOPPED_REASON = "`make check` printed: make: uv: No such file or directory."


def test_implementer_that_stops_ends_the_run(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn(
                {"TILES.md": "Half the tiles\n"}, "Stop", stopped=STOPPED_REASON
            )
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError, match="uv: No such file"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # TR-31, FR-80, FR-13, FR-14.
    assert_ended_without_pr(github, "The implementer stopped, since it couldn't do a")
    assert_ended_without_pr(github, STOPPED_REASON)
    # FR-34.
    assert run_git("show", f"{RUN_BRANCH}:TILES.md", cwd=remote) == "Half the tiles"


def test_implementer_that_stops_in_a_rounds_answer_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            doc_reviewer_turn(),
            implementer_turn(
                {"TILES.md": "More tiles\n"}, "Stop", stopped=STOPPED_REASON
            ),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError, match="uv: No such file"):
        start_run(services(github, roles, remote, tmp_path / "home"), rounds=2)

    # TR-31, FR-80, FR-13, FR-14.
    assert not roles.turns
    assert_ended_without_pr(github, STOPPED_REASON)
    # FR-34.
    assert run_git("show", f"{RUN_BRANCH}:TILES.md", cwd=remote) == "More tiles"


def test_quality_reviewer_that_stops_ends_the_run(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            stopped_quality_reviewer_turn(
                "Bash(python -c ...) was refused by the permission rules."
            ),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError, match="refused by the permission rules"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # TR-31, FR-80, FR-13, FR-14.
    assert_ended_without_pr(github, "The quality reviewer stopped, since it couldn't")
    assert_ended_without_pr(github, "was refused by the permission rules.")


def test_failed_git_command_ends_the_run(remote: Path, tmp_path: Path) -> None:
    def implementer_that_loses_the_remote(cwd: Path) -> list[RawMessage]:
        shutil.rmtree(remote)
        return implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles").play(cwd)

    roles = ScriptedQuery(
        [
            RoleTurn(IMPLEMENTER.name, implementer_that_loses_the_remote),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError, match="git push"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert_ended_without_pr(github, "git push")
    # FR-100.
    assert_ended_without_pr(github, "The run branch couldn't be put on GitHub: git")


def test_setup_that_fails_in_the_review_copy_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    broken_setup = "setup:\n\t@echo 'No package.json'; exit 1\n"
    roles = ScriptedQuery(
        [
            implementer_turn({"Makefile": broken_setup}, "Break it"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(timing=Timing(hangs=True)),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # TR-34, FR-80.
    assert_ended_without_pr(github, "`make setup` failed in the review copy")
    assert roles.prompts_of(QUALITY_REVIEWER) == []


def test_run_that_ends_without_a_pr_leaves_its_work_on_github(
    remote: Path, tmp_path: Path
) -> None:
    def reviewer_with_no_findings_field(_: Path) -> list[RawMessage]:
        return [result_message(structured_output={"status": "done", "reason": "."})]

    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            RoleTurn(QUALITY_REVIEWER, reviewer_with_no_findings_field),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-34, FR-86.
    assert run_git("log", "--format=%s", "-1", RUN_BRANCH, cwd=remote) == (
        "Add the tiles"
    )
    assert_ended_without_pr(github, f"The run's work is on the branch `{RUN_BRANCH}`.")


def test_comment_on_a_run_that_ends_without_a_pr_names_the_run_folder(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            RoleTurn(
                IMPLEMENTER.name,
                lambda _: saved_response("success_without_structured_output"),
            )
        ]
    )
    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-43.
    assert_ended_without_pr(github, f"the run folder `{RUN_FOLDER}`.")


def test_run_that_ends_partway_through_a_turn_keeps_its_changes(
    remote: Path, tmp_path: Path
) -> None:
    def implementer_that_stops(cwd: Path) -> list[RawMessage]:
        (cwd / "TILES.md").write_text("Half the tiles\n")
        return saved_response("success_without_structured_output")

    github = fake_github()

    with pytest.raises(RunEndedError):
        start_run(
            services(
                github,
                ScriptedQuery([RoleTurn(IMPLEMENTER.name, implementer_that_stops)]),
                remote,
                tmp_path,
            )
        )

    # FR-34, FR-86.
    tiles = run_git("show", f"{RUN_BRANCH}:TILES.md", cwd=remote)
    assert tiles == "Half the tiles"
    assert_ended_without_pr(github, f"The run's work is on the branch `{RUN_BRANCH}`.")


def test_no_role_can_read_the_github_token(remote: Path, tmp_path: Path) -> None:
    login = "login-for-github"
    found: list[str] = []

    def files_with_token(cwd: Path) -> list[str]:
        return [
            str(path)
            for path in cwd.rglob("*")
            if path.is_file() and login.encode() in path.read_bytes()
        ]

    def implementer(cwd: Path) -> list[RawMessage]:
        found.extend(files_with_token(cwd))
        # A role's environment is the workflow's, with ROLE_ENVIRONMENT on top.
        if login in str(os.environ):
            found.append("the workflow's environment")
        return implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles").play(cwd)

    def reviewer(cwd: Path) -> list[RawMessage]:
        found.extend(files_with_token(cwd))
        if login in str(os.environ):
            found.append("the workflow's environment")
        return quality_reviewer_turn([]).play(cwd)

    roles = ScriptedQuery(
        [
            RoleTurn(IMPLEMENTER.name, implementer),
            RoleTurn(QUALITY_REVIEWER, reviewer),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    with_login = replace(
        services(github, roles, remote, tmp_path / "home"),
        remote=lambda _: Remote(str(remote), login),
    )
    start_run(with_login)

    # AD-7.
    assert len(github.pull_requests) == 1
    assert found == []


def test_work_that_changes_nothing_ends_the_run(remote: Path, tmp_path: Path) -> None:
    roles = ScriptedQuery([implementer_turn({}, "Nothing")])
    github = fake_github()

    # TR-35, FR-80.
    with pytest.raises(RunEndedError, match="without changing any file"):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert_ended_without_pr(github, "without changing any file")


class RoleCrashError(Exception):
    pass


def test_error_the_workflow_doesnt_handle_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    def crash(_: Path) -> list[RawMessage]:
        raise RoleCrashError

    github = fake_github()

    with pytest.raises(RoleCrashError):
        start_run(
            services(
                github,
                ScriptedQuery([RoleTurn(IMPLEMENTER.name, crash)]),
                remote,
                tmp_path / "home",
            )
        )

    # FR-13, FR-14: an error the workflow doesn't handle still ends the run this way.
    assert_ended_without_pr(github, "an error it doesn't handle: RoleCrashError()")


def test_reply_that_doesnt_fit_after_the_pr_opens_leaves_the_board(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([finding("nit", "A name could be clearer.")]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()
    github.broken.add("AddComment")

    with pytest.raises(OpenedPullRequestError):
        start_run(services(github, roles, remote, tmp_path / "home"))

    assert len(github.pull_requests) == 1
    assert board_status(github) == "In development"


def test_github_failing_as_the_run_ends_still_ends_the_run(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    github.board.has_status_field = False

    with pytest.raises(RunEndedError) as ended:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    message = str(ended.value)
    assert message.startswith("The board 'example-board' has no Status field.")
    assert "The issue couldn't be moved to Needs attention: The board" in message
    [comment] = issue_comments(github)
    assert "has no Status field" in comment
