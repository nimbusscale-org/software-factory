import asyncio
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import run_git
from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.loop.admission import RunRefusedError
from software_factory.loop.conftest import (
    SeenReviewCopies,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.contract import (
    ContractError,
    TargetFolder,
    has_target,
    make,
)
from software_factory.loop.test_run_refused_doc_check import BROKEN_RULE, BROKEN_SPEC
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from pathlib import Path


def in_working_copy(path: Path) -> TargetFolder:
    return TargetFolder(path, "the working copy", FAKE_ROLE_USERS.implementer)


def refused_reason(remote: Path, tmp_path: Path) -> str:
    """Starts a run that should be refused, and hands back why it was."""
    github = fake_github()

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, ScriptedQuery([]), remote, tmp_path / "home"))

    return str(refused.value)


@pytest.mark.parametrize(
    "spec",
    [
        ("docs/functional-spec.md", "no functional spec at `docs/functional-spec.md`"),
        ("docs/technical-spec.md", "no technical spec at `docs/technical-spec.md`"),
    ],
)
def test_project_with_a_spec_missing_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, spec: tuple[str, str]
) -> None:
    path, reason = spec
    run_git("rm", "--quiet", path, cwd=author)
    run_git("commit", "--quiet", "--message", "Remove a spec", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)

    # FR-35.
    assert reason in refused_reason(remote, tmp_path)


def test_project_whose_setup_fails_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    makefile = "setup:\n\t@echo 'No package.json'; exit 1\n\ncheck:\n\t@true\n\ntest:\n"
    push_files(author, {"Makefile": makefile})

    reason = refused_reason(remote, tmp_path)

    # FR-36.
    assert "`make setup` failed in the working copy" in reason
    assert "No package.json" in reason


def test_missing_spec_and_failing_setup_each_give_a_reason(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    run_git("rm", "--quiet", "docs/technical-spec.md", cwd=author)
    makefile = "setup:\n\t@exit 1\n\ncheck:\n\t@true\n\ntest:\n"
    push_files(author, {"Makefile": makefile})

    reason = refused_reason(remote, tmp_path)

    # FR-428-1: a missing spec and a failing setup each give their reason.
    assert "no technical spec at `docs/technical-spec.md`" in reason
    assert "`make setup` failed in the working copy" in reason


def test_project_with_no_docs_folder_gets_no_doc_check_reason(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    run_git("rm", "--quiet", "-r", "docs", cwd=author)
    run_git("commit", "--quiet", "--message", "Remove the docs", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)

    reason = refused_reason(remote, tmp_path)

    # Bug: a project with no docs folder was also refused for the doc check script,
    # which can't run without the folder.
    assert "no functional spec at `docs/functional-spec.md`" in reason
    assert "doc check script failed" not in reason


def test_missing_spec_and_broken_doc_rule_each_give_a_reason(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    run_git("rm", "--quiet", "docs/technical-spec.md", cwd=author)
    push_files(author, {"docs/functional-spec.md": BROKEN_SPEC})

    reason = refused_reason(remote, tmp_path)

    # FR-428-1: the doc check runs without the spec check.
    assert "no technical spec at `docs/technical-spec.md`" in reason
    assert BROKEN_RULE in reason


def test_make_the_workflow_runs_under_doesnt_reach_the_project(
    remote: Path, author: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    makefile = "setup:\n\t@seq 1 40; exit 1\n\ncheck:\n\t@true\n\ntest:\n"
    push_files(author, {"Makefile": makefile})
    monkeypatch.setenv("MAKEFLAGS", "n")
    monkeypatch.setenv("MAKELEVEL", "1")

    reason = refused_reason(remote, tmp_path)

    # Bug: under a make started with -n, the project's failing setup passed.
    assert "`make setup` failed in the working copy" in reason
    assert "\n40\nmake: ***" in reason


@pytest.mark.parametrize(
    "case",
    [
        (
            "setup:\n\t@mkdir .venv; touch .venv/python\n\ncheck:\n\t@true\n\ntest:\n",
            "`make setup` added or changed files that git doesn't ignore: `.venv/`.",
        ),
        # Bug: a path with a space or a letter outside ASCII was named the way git
        # quotes it, as "caf\303\251 notes.txt".
        (
            "setup:\n\t@touch 'café notes.txt'\n\ncheck:\n\t@true\n\ntest:\n",
            "files that git doesn't ignore: `café notes.txt`.",
        ),
        (
            (
                "setup:\n\t@echo formatted >> docs/technical-spec.md\n\n"
                "check:\n\t@true\n\ntest:\n"
            ),
            (
                "`make setup` added or changed files that git doesn't ignore:"
                " `docs/technical-spec.md`."
            ),
        ),
    ],
)
def test_setup_that_leaves_files_git_doesnt_ignore_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, case: tuple[str, str]
) -> None:
    makefile, reason = case
    push_files(author, {"Makefile": makefile})

    # FR-801-2.
    assert reason in refused_reason(remote, tmp_path)


@pytest.mark.parametrize(
    "files",
    [
        {"Makefile": "setup:\n\t@true\n\ncheck:\n\t@true\n"},
        # A folder named for the target, with no rule for it, which make counts as
        # an up-to-date target.
        {
            "Makefile": "setup:\n\t@true\n\ncheck: test\n\t@true\n",
            "test/test_tiles.py": "def test_tiles() -> None:\n    pass\n",
        },
    ],
)
def test_project_with_no_test_target_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path, files: dict[str, str]
) -> None:
    push_files(author, files)

    # FR-65.
    assert "has no `test` target" in refused_reason(remote, tmp_path)


def test_makefile_remade_after_setup_that_git_doesnt_ignore_refuses_the_run(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    makefile = (
        "-include generated.mk\n\nsetup:\n\t@touch built\n\ntest:\n\n"
        "generated.mk: built\n\t@touch generated.mk\n"
    )
    push_files(author, {"Makefile": makefile, ".gitignore": "built\n"})

    reason = refused_reason(remote, tmp_path)

    # FR-801-3.
    assert "git doesn't ignore: `generated.mk`" in reason
    # FR-428-1: the left file doesn't hide the reason for the missing target.
    assert "has no `check` target" in reason


def test_missing_check_and_test_targets_each_give_a_reason(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_files(author, {"Makefile": "setup:\n\t@true\n"})

    reason = refused_reason(remote, tmp_path)

    # FR-428-1: looking for one target doesn't need the other.
    assert "has no `check` target" in reason
    assert "has no `test` target" in reason


@pytest.mark.parametrize(
    "case",
    [
        ("test:\n", True),
        # A catch-all rule, which make would otherwise use for the goal it's given.
        ("test:\n\t@true\n\n%:\n\t@touch ran\n", True),
        ("setup check test:\n\t@true\n", True),
        ("test:: lint\n\t@true\n\nlint:\n", True),
        ("include more.mk\n", True),
        ("check: test\n\t@true\n", False),
        ("test: FILE := all\n\ncheck:\n", False),
    ],
)
def test_test_target_is_found_in_any_of_makes_forms(
    tmp_path: Path, case: tuple[str, bool]
) -> None:
    makefile, found = case
    (tmp_path / "Makefile").write_text(makefile)
    (tmp_path / "more.mk").write_text("test:\n\t@touch ran\n")

    # FR-65.
    assert asyncio.run(has_target("test", in_working_copy(tmp_path))) is found
    assert not (tmp_path / "ran").exists()


def test_makefile_that_setup_completes_has_its_test_target_found(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    makefile = (
        "-include generated.mk\n\nsetup:\n\t@printf 'test:\\n' > generated.mk\n"
        "\ncheck:\n\t@true\n"
    )
    push_files(author, {"Makefile": makefile, ".gitignore": "generated.mk\n"})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # Bug: the test target was looked for before setup, in a makefile that setup
    # completes, and the run was refused.
    assert "CreatePullRequest" in github.operations


def test_setup_that_runs_past_its_time_limit_fails(tmp_path: Path) -> None:
    (tmp_path / "Makefile").write_text("setup:\n\t@echo Installing; sleep 30\n")

    with pytest.raises(ContractError) as failed:
        asyncio.run(make("setup", in_working_copy(tmp_path), time_limit_seconds=0.5))

    # FR-79.
    assert "ran past its time limit" in str(failed.value)
    assert "Installing" in str(failed.value)


def test_make_targets_get_no_github_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "github-token")
    monkeypatch.setenv("GITHUB_TOKEN", "github-token")
    (tmp_path / "Makefile").write_text("check:\n\t@env > environment\n")

    asyncio.run(make("check", in_working_copy(tmp_path)))

    # AD-7.
    assert "github-token" not in (tmp_path / "environment").read_text()


def test_review_copy_holds_the_environment_setup_builds(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    makefile = (
        "setup:\n\t@echo built > environment\n\ncheck:\n\t@test -f environment\n"
        "\ntest:\n"
    )
    push_files(author, {"Makefile": makefile, ".gitignore": "environment\n"})
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([], seen),
            doc_reviewer_turn(seen=seen),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    [quality_copy] = [c for c in seen.copies if c.name.startswith("quality-review")]
    # TR-526-1.
    assert (quality_copy / "environment").read_text() == "built\n"
