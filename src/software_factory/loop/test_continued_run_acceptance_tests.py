"""Tests of the acceptance test files a continuation takes in from the acceptance
branch when it starts."""

import json
import re
from typing import TYPE_CHECKING

import pytest

from software_factory.conftest import make_author, run_git
from software_factory.loop.conftest import (
    ACCEPTANCE_BRANCH,
    IMPLEMENTER_SESSION,
    RUN_BRANCH,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    issue_comments,
    meet_the_contract,
    push_acceptance_branch,
    push_files,
    quality_reviewer_turn,
    start_run,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    accepted_answer,
    answer_turn,
    ask_for_a_fix,
    resume,
    run_services,
    working_copy,
)
from software_factory.loop.test_continued_run_fix_check_changes import (
    changed_files,
    fails,
    kept_by,
    seen_copies,
)
from software_factory.loop.test_continued_run_stopped import SECOND_FIX, SECOND_ID
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.test_implementer import refused

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.loop.shared_setups import SharedSetups

# Each acceptance test file is a Python script that the project's `test` target runs.
MAKEFILE = "setup:\n\t@true\n\ncheck:\n\t@true\n\ntest:\n\t@python3 '$(FILE)'\n"
# An acceptance test file that fails until the work adds TILES.md.
WANTS_TILES = '# Reads the tils.\nopen("TILES.md")\n'
COMMENT_FIXED = WANTS_TILES.replace("tils", "tiles")
WEAKER = '# Reads the tils.\nprint("TILES.md")\n'
# The same test after the acceptance test writer fixed it.
WRITERS_FIX = '# Reads the tils.\nopen("TILES.md").read()\n'

CHANGED = "tests/changed.py"
ADDED = "tests/added.py"
DELETED = "tests/deleted.py"
UNCHANGED = "tests/unchanged.py"


@pytest.fixture
def author(author: Path) -> Path:
    push_files(author, {"Makefile": MAKEFILE})
    return author


def commit_to(
    author: Path, branch: str, files: Mapping[str, str | None], message: str = "Fix it"
) -> str:
    """Pushes one commit to `branch`, which GitHub already has, and hands back its ID.
    A file whose text is None is deleted."""
    run_git("fetch", "--quiet", "origin", branch, cwd=author)
    run_git("switch", "--quiet", "--force-create", branch, "FETCH_HEAD", cwd=author)
    for name, text in files.items():
        if text is None:
            (author / name).unlink()
        else:
            (author / name).parent.mkdir(parents=True, exist_ok=True)
            (author / name).write_text(text)
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", message, cwd=author)
    run_git("push", "--quiet", "origin", branch, cwd=author)
    commit = run_git("rev-parse", "HEAD", cwd=author)
    run_git("switch", "--quiet", "main", cwd=author)
    return commit


def finish_with(
    github: FakeGitHub, remote: Path, tmp_path: Path, files: Mapping[str, str | None]
) -> None:
    """Runs a run whose implementer writes TILES.md and `files`, and that opens its PR.
    Then asks for a fix. It keeps a transcript of the implementer's session in the run
    folder."""
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n", **files}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    start_run(run_services(github, roles, remote, tmp_path))
    project_key = re.sub(r"[^A-Za-z0-9]", "-", str(working_copy(tmp_path)))
    transcript = tmp_path / "transcripts" / project_key
    transcript.mkdir(parents=True, exist_ok=True)
    reply = {"type": "assistant", "message": {"role": "assistant", "content": "On it."}}
    (transcript / f"{IMPLEMENTER_SESSION}.jsonl").write_text(json.dumps(reply) + "\n")
    ask_for_a_fix(tmp_path, FIRST_FIX)


def run_with_tests(
    folder: Path, tests: Sequence[str], files: Mapping[str, str | None]
) -> FakeGitHub:
    """Leaves what `finish_with` does, with each of `tests` on the acceptance branch
    before the run."""
    author = make_author(folder)
    meet_the_contract(author)
    push_files(author, {"Makefile": MAKEFILE})
    push_acceptance_branch(author, dict.fromkeys(tests, WANTS_TILES))
    github = fake_github()
    finish_with(github, folder / "remote.git", folder, files)
    return github


def run_with_a_test(_: SharedSetups, folder: Path) -> FakeGitHub:
    return run_with_tests(folder, [CHANGED], {})


def run_that_weakened_a_test(_: SharedSetups, folder: Path) -> FakeGitHub:
    return run_with_tests(folder, [CHANGED], {CHANGED: WEAKER})


def texts_into(texts: dict[str, str | None], *names: str) -> Callable[[Path], None]:
    """Keeps in `texts` what each of `names` holds in the copy it's called with, or
    None for a file that isn't there."""

    def looks(cwd: Path) -> None:
        for name in names:
            path = cwd / name
            texts[name] = path.read_text() if path.exists() else None

    return looks


def test_continuation_takes_in_only_what_changed_on_the_acceptance_branch(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_acceptance_branch(
        author, dict.fromkeys((CHANGED, DELETED, UNCHANGED), WANTS_TILES)
    )
    github = fake_github()
    finish_with(github, remote, tmp_path, {UNCHANGED: COMMENT_FIXED})
    commit_to(
        author,
        ACCEPTANCE_BRANCH,
        {CHANGED: WRITERS_FIX, ADDED: 'open("SCORES.md")\n', DELETED: None},
    )
    texts: dict[str, str | None] = {}
    looks = texts_into(texts, CHANGED, ADDED, DELETED, UNCHANGED)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}, looks),
            answer_turn({"SCORES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2.
    assert texts == {
        CHANGED: WRITERS_FIX,
        ADDED: 'open("SCORES.md")\n',
        DELETED: None,
        UNCHANGED: COMMENT_FIXED,
    }
    _, retry = roles.prompts_of(IMPLEMENTER.name)
    # FR-165: the check step runs the files as the continuation took them in.
    assert ADDED in retry
    assert DELETED not in retry
    options = roles.options_of(IMPLEMENTER.name)[0]
    # FR-597-1: the edit guard refuses an edit that the factory would put back.
    assert refused(options, "Write", ADDED)
    assert not refused(options, "Write", DELETED)


def test_run_that_started_with_no_acceptance_branch_takes_in_a_new_ones_files(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    github = fake_github()
    finish_with(github, remote, tmp_path, {})
    push_acceptance_branch(author, {ADDED: WANTS_TILES})
    texts: dict[str, str | None] = {}
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn(
                {"TILES.md": "7 tiles\n", ADDED: WEAKER}, texts_into(texts, ADDED)
            ),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2.
    assert texts == {ADDED: WANTS_TILES}
    [copy] = seen.copies
    # FR-597-1.
    assert (copy / ADDED).read_text() == WANTS_TILES
    assert changed_files(copy) == ["TILES.md"]


@pytest.mark.parametrize(
    "pushed",
    [
        # The default branch gets the file only after the run started.
        ({ADDED: "print()\n"}, {ADDED: WANTS_TILES}),
        ({}, {"README.md": "Another readme\n"}),
        ({}, {"README.md": None}),
    ],
    ids=["added", "changed", "deleted"],
)
def test_file_that_clashes_with_the_default_branch_ends_the_continuation(
    shared_setups: SharedSetups,
    tmp_path: Path,
    pushed: tuple[dict[str, str], dict[str, str | None]],
) -> None:
    on_default, on_acceptance = pushed
    github, author, remote = shared_setups.copy_of(run_with_a_test, tmp_path)
    if on_default:
        push_files(author, on_default)
    commit_to(author, ACCEPTANCE_BRANCH, on_acceptance)
    # With turns to play, so only the clash can end the continuation.
    roles = accepted_answer(answer_turn({"TILES.md": "7 tiles\n"}))

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-18.
    assert roles.calls == []
    [clash] = on_acceptance
    assert clash in issue_comments(github)[-1]


def test_newer_fix_request_keeps_a_comment_fix_to_a_file_already_taken_in(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(run_with_a_test, tmp_path)
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX})
    fixed = WRITERS_FIX.replace("tils", "tiles")
    answer = answer_turn({"TILES.md": "7 tiles\n", CHANGED: fixed})
    stopped = ScriptedQuery([answer, fails(FIX_VALIDATOR)])
    resume(run_services(github, stopped, remote, tmp_path))
    assert stopped.turns == []
    ask_for_a_fix(tmp_path, SECOND_FIX)
    texts: dict[str, str | None] = {}
    roles = accepted_answer(
        answer_turn({"RULES.md": "7 tiles\n"}, texts_into(texts, CHANGED)), SECOND_ID
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2: the acceptance branch hasn't changed since the run last took the file.
    assert texts == {CHANGED: fixed}


def test_copy_made_again_that_lacks_a_taken_in_file_takes_it_in_again(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(run_with_a_test, tmp_path)
    commit_to(author, ACCEPTANCE_BRANCH, {CHANGED: WRITERS_FIX})
    answer = answer_turn({"TILES.md": "7 tiles\n"})
    stopped = ScriptedQuery([answer, fails(FIX_VALIDATOR)])
    resume(run_services(github, stopped, remote, tmp_path))
    assert stopped.turns == []
    # It conflicts with the answer, so the next continuation makes its copy again.
    commit_to(author, RUN_BRANCH, {"TILES.md": "8 tiles\n"})
    ask_for_a_fix(tmp_path, SECOND_FIX)
    texts: dict[str, str | None] = {}
    looks = texts_into(texts, CHANGED, "TILES.md")
    roles = accepted_answer(answer_turn({"RULES.md": "7 tiles\n"}, looks), SECOND_ID)

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-2, TR-744-3: the first continuation's commit of the file went with its
    # copy.
    assert texts == {CHANGED: WRITERS_FIX, "TILES.md": "8 tiles\n"}
