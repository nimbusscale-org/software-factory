import json
from dataclasses import replace
from typing import TYPE_CHECKING

from software_factory.conftest import run_git
from software_factory.loop.conftest import (
    IMPLEMENTER_SESSION,
    ISSUE_BODY,
    RUN_BRANCH,
    SeenReviewCopies,
    board_status,
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    push_settings,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.roles.fake_agent_sdk import RawMessage


def accepting_fix_validator_turn(finding_ids: Sequence[str]) -> RoleTurn:
    """The fix validator accepts the implementer's answer to each finding in
    `finding_ids`."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Accepted each answer.",
            "verdicts": [
                {
                    "finding_id": finding_id,
                    "accepted": True,
                    "reason": "The answer solves the finding's problem.",
                }
                for finding_id in finding_ids
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def commit_messages(remote: Path) -> list[str]:
    log = run_git("log", "--format=%s", f"main..{RUN_BRANCH}", cwd=remote)
    return log.splitlines()[::-1]


def changed_files(review_copy: Path) -> list[str]:
    return run_git("diff", "HEAD", "--name-only", cwd=review_copy).splitlines()


def commit_count(review_copy: Path) -> int:
    return int(run_git("rev-list", "--count", "HEAD", cwd=review_copy))


def earlier_work_files(review_copy: Path) -> list[str]:
    return run_git("diff", "HEAD~1", "HEAD", "--name-only", cwd=review_copy).split()


def test_run_with_an_important_finding_each_round(remote: Path, tmp_path: Path) -> None:
    seen = SeenReviewCopies(tmp_path)
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [
                    finding("important", "The deal skips the last player."),
                    finding("nit", "A name could be clearer."),
                    finding("pre_existing", "The shuffle isn't seeded."),
                ],
                seen,
            ),
            doc_reviewer_turn(),
            implementer_turn(
                {"RULES.md": "Rules\n"},
                "Deal to every player",
                declined=[("R1-2", "The name matches the rules' term.")],
            ),
            quality_reviewer_turn(
                [finding("important", "The rules skip a turn.")], seen
            ),
            doc_reviewer_turn(),
            implementer_turn({"RULES.md": "Better rules\n"}, "Keep every turn"),
            accepting_fix_validator_turn(["R2-1"]),
        ]
    )
    github = fake_github()

    pull_request = start_run(
        services(github, roles, remote, tmp_path / "home"), rounds=2
    )

    # FR-15.
    assert not roles.turns
    [opened] = github.pull_requests
    assert pull_request.number == opened.number
    assert (opened.head, opened.title) == (RUN_BRANCH, "Add the tiles")
    assert commit_messages(remote) == [
        "Add the tiles",
        "Deal to every player",
        "Keep every turn",
    ]
    # TR-3, and then TR-4.
    assert [changed_files(copy) for copy in seen.copies] == [
        ["TILES.md"],
        ["RULES.md"],
    ]
    # TD-28: the first round's review copy has one commit, and a later round's shows
    # the run's earlier work between its two.
    first_copy, second_copy = seen.copies
    assert commit_count(first_copy) == 1
    assert commit_count(second_copy) == 2
    assert earlier_work_files(second_copy) == ["TILES.md"]
    # TD-3.
    assert [options.resume for options in roles.options_of(IMPLEMENTER.name)] == [
        None,
        IMPLEMENTER_SESSION,
        IMPLEMENTER_SESSION,
    ]
    # TR-6.
    for reviewer in (QUALITY_REVIEWER, DOC_REVIEWER):
        assert [options.resume for options in roles.options_of(reviewer)] == [
            None,
            None,
        ]
    implementer_prompts = roles.prompts_of(IMPLEMENTER.name)
    reviewer_prompts = roles.prompts_of(QUALITY_REVIEWER)
    # TR-22.
    assert implementer_prompts[0] == ISSUE_BODY
    # FR-23.
    assert "R1-1" in implementer_prompts[1]
    assert "R1-2" in implementer_prompts[1]
    assert "R1-3" not in implementer_prompts[1]
    assert "R2-1, an important finding" in implementer_prompts[2]
    # TR-21 and TR-10.
    assert ISSUE_BODY.strip() in reviewer_prompts[0]
    assert "<earlier_findings>\nNone.\n</earlier_findings>" in reviewer_prompts[0]
    assert "R1-1, an important finding\n" in reviewer_prompts[1]
    assert "R1-2, a nit, declined by the implementer" in reviewer_prompts[1]
    assert "matches the rules' term" not in reviewer_prompts[1]
    # TR-20.
    assert (
        "R1-3, a pre-existing finding, not given to the implementer"
        in reviewer_prompts[1]
    )
    # FR-33.
    assert "factory version `0123456789ab`" in opened.body
    # FR-16.
    assert "Closes #7" in opened.body
    # TD-5, FR-18.
    assert "**R1-2**" in opened.body
    assert "The name matches the rules' term." in opened.body
    # FR-25.
    [comment] = github.comments[opened.id]
    assert "**R1-3**, a pre-existing finding" in comment
    assert "**R1-2**" not in comment
    # FR-104.
    assert board_status(github) == "In review"
    # TR-8.
    assert not any((tmp_path / "home" / "working-copies").rglob("*.md"))


def test_run_folder_keeps_each_review_with_its_finding_ids(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [
                    finding("important", "The deal skips the last player."),
                    finding("pre_existing", "The shuffle isn't seeded."),
                ]
            ),
            doc_reviewer_turn(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            quality_reviewer_turn(
                [finding("to_check", "The scores service may refuse.")]
            ),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()
    review_list = tmp_path / "reviews.jsonl"
    run_services = services(github, roles, remote, tmp_path / "home")

    start_run(replace(run_services, review_list=review_list), rounds=2)

    assert not roles.turns
    reviews = [json.loads(line) for line in review_list.read_text().splitlines()]
    # FR-63.
    assert [
        (review["round_number"], review["reviewer"], review["finding_ids"])
        for review in reviews
    ] == [
        (1, "quality reviewer", {"R1-1": "/findings/0", "R1-2": "/findings/1"}),
        (1, "doc reviewer", {}),
        (2, "quality reviewer", {"R2-1": "/findings/0"}),
        (2, "doc reviewer", {}),
    ]
    first_findings = reviews[0]["result"]["findings"]
    assert first_findings[1]["problem"] == "The shuffle isn't seeded."
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    # FR-62.
    assert "**R1-2**, a pre-existing finding from the quality reviewer," in comment
    assert "**R2-1**, from the quality reviewer," in comment


def test_round_with_no_important_finding_is_the_last(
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

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-107.
    assert not roles.turns
    assert commit_messages(remote) == ["Add the tiles"]
    # FR-25.
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    assert "**R1-1**, a nit" in comment


def test_answer_that_changes_nothing_ends_the_rounds(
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
                {},
                "Nothing to commit",
                declined=[("R1-1", "Every player gets tiles.")],
            ),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # TR-5.
    assert not roles.turns
    assert commit_messages(remote) == ["Add the tiles"]
    # FR-440-1: the answer that ends the rounds is still checked.
    [check] = roles.prompts_of(FIX_VALIDATOR)
    assert "Every player gets tiles." in check
    # FR-18.
    [opened] = github.pull_requests
    assert "Every player gets tiles." in opened.body


def test_runs_the_rounds_and_turn_caps_the_project_sets(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(
        author,
        "rounds = 1\n\n[turn_caps]\nimplementer = 7\nquality_reviewer = 9\n"
        "doc_reviewer = 5\n",
    )
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            doc_reviewer_turn(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            accepting_fix_validator_turn(["R1-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-6.
    assert [options.max_turns for options in roles.options_of(IMPLEMENTER.name)] == [
        7,
        7,
    ]
    assert [options.max_turns for options in roles.options_of(QUALITY_REVIEWER)] == [9]
    assert [options.max_turns for options in roles.options_of(DOC_REVIEWER)] == [5]


def test_rounds_the_command_sets_win_over_the_project(
    remote: Path, author: Path, tmp_path: Path
) -> None:
    push_settings(author, "rounds = 1\n")
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn(
                [finding("important", "The deal skips the last player.")]
            ),
            doc_reviewer_turn(),
            implementer_turn({"TILES.md": "Dealt tiles\n"}, "Deal to every player"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"), rounds=2)

    # FR-32.
    assert not roles.turns


def test_project_with_no_settings_gets_2_rounds(remote: Path, tmp_path: Path) -> None:
    important = [finding("important", "The deal skips the last player.")]
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            *(
                turn
                for answer in range(2)
                for turn in (
                    quality_reviewer_turn(important),
                    doc_reviewer_turn(),
                    implementer_turn({"TILES.md": f"Tiles {answer}\n"}, "Fix it"),
                )
            ),
            accepting_fix_validator_turn(["R2-1"]),
        ]
    )

    start_run(services(fake_github(), roles, remote, tmp_path / "home"))

    # FR-32.
    assert not roles.turns
    assert len(commit_messages(remote)) == 3
