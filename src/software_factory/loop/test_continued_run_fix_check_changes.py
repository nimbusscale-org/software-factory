"""Tests of the changes the fix validator gets with a fix request, and of its check in a
continuation that stopped partway."""

from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    RUN_BRANCH,
    SeenReviewCopies,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_files,
    push_files_to,
    quality_reviewer_turn,
    start_run,
)
from software_factory.loop.test_continued_run import (
    FIRST_FIX,
    FIRST_ID,
    answer_turn,
    ask_for_a_fix,
    finished_run,
    handed_back,
    job_lines,
    resume,
    run_services,
)
from software_factory.loop.test_continued_run_stopped import SECOND_FIX, SECOND_ID
from software_factory.loop.test_run_fix_checks import fix_validator_turn
from software_factory.loop.test_run_protected_files import (
    PROJECT,
    RUFF_REASON,
    RULES_REASON,
    decision_reviewer_turn,
    gives_reasons,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.loop.shared_setups import SharedSetups
    from software_factory.roles.fake_agent_sdk import RawMessage

STILL_SIX = "The scores page still counts 6 tiles for each player."
CHANGED_NO_FILE = "The answer changed no file."


def kept_by(seen: SeenReviewCopies, turn: RoleTurn) -> RoleTurn:
    """The fix validator's turn, which keeps its validation copy in `seen` first."""

    def play(cwd: Path) -> list[RawMessage]:
        seen.keep(cwd, "validation")
        return turn.play(cwd)

    return replace(turn, play=play)


def seen_copies(tmp_path: Path) -> SeenReviewCopies:
    seen = SeenReviewCopies(tmp_path / "seen")
    seen.folder.mkdir()
    return seen


def changed_files(copy: Path) -> list[str]:
    return run_git("diff", "HEAD", "--name-only", cwd=copy).split()


def fails(role: str) -> RoleTurn:
    """The role's session ends with an error."""
    return RoleTurn(
        role, lambda _: [result_message(is_error=True, result="API Error: 500")]
    )


def test_each_check_gets_every_change_since_the_prs_last_commit(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, author, remote = shared_setups.copy_of(finished_run, tmp_path)
    run_git("fetch", "--quiet", "origin", RUN_BRANCH, cwd=author)
    run_git("switch", "--quiet", "--create", RUN_BRANCH, "FETCH_HEAD", cwd=author)
    push_files_to(author, {"OWNER.md": "The owner's commit\n"}, RUN_BRANCH)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            kept_by(seen, fix_validator_turn({FIRST_ID: STILL_SIX})),
            answer_turn({"RULES.md": "7 tiles\n"}),
            kept_by(seen, fix_validator_turn({FIRST_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # TR-744-4: the second check gets the first answer's changes too, and neither gets
    # the owner's commit, which is on the PR.
    assert [changed_files(copy) for copy in seen.copies] == [
        ["TILES.md"],
        ["RULES.md", "TILES.md"],
    ]
    for copy in seen.copies:
        # TD-439-3.
        assert run_git("rev-list", "--count", "HEAD", cwd=copy) == "1"
        assert run_git("show", "HEAD:TILES.md", cwd=copy) == "Tiles"
        assert run_git("show", "HEAD:OWNER.md", cwd=copy) == "The owner's commit"


def test_second_check_is_told_when_nothing_the_answers_changed_is_left(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            # Undoes the first answer.
            answer_turn({"TILES.md": "Tiles\n"}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    first, second = roles.prompts_of(FIX_VALIDATOR)
    # TR-467-1: it goes by every change that isn't on the PR (TR-744-4), not by the
    # last answer's own.
    assert CHANGED_NO_FILE not in first
    assert CHANGED_NO_FILE in second


def test_second_check_isnt_told_of_no_change_while_the_first_answers_is_left(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    roles = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            answer_turn({}),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # TR-467-1, TR-744-4.
    assert [CHANGED_NO_FILE in p for p in roles.prompts_of(FIX_VALIDATOR)] == [
        False,
        False,
    ]


def test_fix_validator_gets_the_reason_for_each_protected_file_the_changes_touch(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, PROJECT)
    github = fake_github()
    whole_run = ScriptedQuery(
        [
            gives_reasons(
                implementer_turn(
                    {"TILES.md": "Tiles\n", "lint/rules.toml": 'select = ["E"]\n'},
                    "Add the tiles",
                ),
                {"lint/rules.toml": RULES_REASON},
            ),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
            decision_reviewer_turn(),
        ]
    )
    start_run(run_services(github, whole_run, remote, tmp_path))
    ask_for_a_fix(tmp_path, FIRST_FIX)
    # The implementer's result covers the whole of the run's work.
    reasons = {"lint/rules.toml": RULES_REASON, "ruff.toml": RUFF_REASON}
    roles = ScriptedQuery(
        [
            gives_reasons(answer_turn({"ruff.toml": "line-length = 120\n"}), reasons),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            gives_reasons(answer_turn({"TILES.md": "7 tiles\n"}), reasons),
            fix_validator_turn({FIRST_ID: None}),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    prompts = roles.prompts_of(FIX_VALIDATOR)
    # TR-744-4: the second check gets the file too, though only the first answer
    # changed it. The file that only the PR's work changed is in neither.
    assert ["ruff.toml" in prompt for prompt in prompts] == [True, True]
    assert [RUFF_REASON in prompt for prompt in prompts] == [True, True]
    assert ["lint/rules.toml" in prompt for prompt in prompts] == [False, False]
    assert [RULES_REASON in prompt for prompt in prompts] == [False, False]
    # FR-744-16.
    assert {call.role for call in roles.calls} == {IMPLEMENTER.name, FIX_VALIDATOR}


def test_continuation_that_stopped_in_its_second_check_carries_on_only_that_check(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    stopped = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            answer_turn({"RULES.md": "7 tiles\n"}),
            fails(FIX_VALIDATOR),
        ]
    )
    resume(run_services(github, stopped, remote, tmp_path))
    assert stopped.turns == []
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery([kept_by(seen, fix_validator_turn({FIRST_ID: None}))])

    resume(run_services(github, roles, remote, tmp_path))

    # FR-381-2.
    assert [call.role for call in roles.calls] == [FIX_VALIDATOR]
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # TR-744-4.
    assert FIRST_FIX in prompt
    [copy] = seen.copies
    assert changed_files(copy) == ["RULES.md", "TILES.md"]
    # TR-439-1.
    assert STILL_SIX in prompt
    assert len(handed_back(tmp_path, "fix_validator", FIRST_ID)) == 2


def test_check_of_a_newer_fix_request_covers_the_stopped_one_it_takes_in(
    shared_setups: SharedSetups, tmp_path: Path
) -> None:
    github, _, remote = shared_setups.copy_of(finished_run, tmp_path)
    ask_for_a_fix(tmp_path, FIRST_FIX)
    stopped = ScriptedQuery(
        [
            answer_turn({"TILES.md": "7 tiles\n"}),
            fix_validator_turn({FIRST_ID: STILL_SIX}),
            fails(IMPLEMENTER.name),
        ]
    )
    resume(run_services(github, stopped, remote, tmp_path))
    assert stopped.turns == []
    before = [
        line for line in job_lines(tmp_path) if line.get("fix_request") == FIRST_ID
    ]
    ask_for_a_fix(tmp_path, SECOND_FIX)
    seen = seen_copies(tmp_path)
    roles = ScriptedQuery(
        [
            answer_turn({"RULES.md": "7 tiles\n"}),
            kept_by(seen, fix_validator_turn({SECOND_ID: None})),
        ]
    )

    resume(run_services(github, roles, remote, tmp_path))

    # FR-744-12: neither the stopped answer nor its check is carried on.
    assert [call.role for call in roles.calls] == [IMPLEMENTER.name, FIX_VALIDATOR]
    after = [
        line for line in job_lines(tmp_path) if line.get("fix_request") == FIRST_ID
    ]
    assert after == before
    [prompt] = roles.prompts_of(FIX_VALIDATOR)
    # FR-744-22.
    assert SECOND_ID in prompt
    assert prompt.index(FIRST_FIX) < prompt.index(SECOND_FIX)
    assert "latest" in prompt.lower()
    # TR-439-1: this is the first check of the newer fix request.
    assert STILL_SIX not in prompt
    [copy] = seen.copies
    # TR-744-4: the changes the stopped continuation left aren't on the PR either.
    assert changed_files(copy) == ["RULES.md", "TILES.md"]
