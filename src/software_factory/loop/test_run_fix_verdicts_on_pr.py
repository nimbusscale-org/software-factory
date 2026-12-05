"""Tests that the comment on a run's PR lists the fix validator's last verdict on each
important finding it checked."""

from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    finding,
    implementer_turn,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import (
    RoleTurn,
    ScriptedQuery,
    result_message,
)
from software_factory.roles.fix_validator import FIX_VALIDATOR

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.github.fake_github import FakeGitHub
    from software_factory.roles.fake_agent_sdk import RawMessage

VERDICTS = "The fix validator's verdicts"
TO_CHECK = "Findings to check"

SKIPS_PLAYER = "The deal skips the last player."
WRONG_COUNT = "The deal hands out 6 tiles, not 7."
UNSEEDED = "The shuffle isn't seeded."
SKIPS_DECLINE = "The issue says a game has at most 4 players, so none is skipped."
COUNT_DECLINE = "The issue asks for 6 tiles a player."
DECLINE_WRONG = "A game can have 5 players, so the last one is skipped."
COUNT_HOLDS = "The issue's Design says each player gets 6 tiles."
FIX_SOLVES = "The deal now reaches every player, with 4 players and with 5."
FIX_STILL_SKIPS = "The fix skips the first player when there are 5 players."


def fix_validator_turn(verdicts: Mapping[str, tuple[bool, str]]) -> RoleTurn:
    """The fix validator hands back, for each finding in `verdicts`, whether it
    accepts the implementer's answer, and its reason."""

    def turn(_: Path) -> list[RawMessage]:
        result: dict[str, JsonValue] = {
            "status": "done",
            "reason": "Checked each answer.",
            "verdicts": [
                {"finding_id": finding_id, "accepted": accepted, "reason": reason}
                for finding_id, (accepted, reason) in verdicts.items()
            ],
        }
        return [result_message(structured_output=result)]

    return RoleTurn(FIX_VALIDATOR, turn)


def declined_round() -> list[RoleTurn]:
    """The implementer's work, then a round whose review finds 2 important findings,
    R1-1 and R1-2, and a nit, R1-3. The implementer declines both important findings
    and changes no file, so the fix validator checks them after this round."""
    return [
        implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
        quality_reviewer_turn(
            [
                finding("important", SKIPS_PLAYER),
                finding("important", WRONG_COUNT),
                finding("nit", UNSEEDED),
            ]
        ),
        doc_reviewer_turn(),
        implementer_turn(
            {},
            "Answer the findings",
            declined=[("R1-1", SKIPS_DECLINE), ("R1-2", COUNT_DECLINE)],
        ),
    ]


def pr_comment(github: FakeGitHub) -> str:
    [opened] = github.pull_requests
    [comment] = github.comments[opened.id]
    return comment


def section(comment: str, heading: str) -> str:
    """The text under `## heading`, up to the next `##` heading."""
    marker = f"## {heading}\n"
    assert marker in comment
    after = comment.split(marker, 1)[1]
    return after.split("\n## ", 1)[0]


def entry(listed: str, finding_id: str) -> str | None:
    """The list item in `listed` for the finding with `finding_id`, or None."""
    for item in ("\n" + listed).split("\n- ")[1:]:
        if item.startswith(f"**{finding_id}**"):
            return item
    return None


def test_comment_lists_the_last_verdict_on_each_finding_and_its_reason(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *declined_round(),
            fix_validator_turn(
                {"R1-1": (False, DECLINE_WRONG), "R1-2": (True, COUNT_HOLDS)}
            ),
            implementer_turn({"TILES.md": "Tiles for 5\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": (True, FIX_SOLVES)}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    verdicts = section(pr_comment(github), VERDICTS)
    given_back = entry(verdicts, "R1-1")
    accepted_first = entry(verdicts, "R1-2")
    # FR-448-1: the second check's verdict on the finding it gave back, with its
    # reason.
    assert given_back is not None
    assert f"Accepted: {FIX_SOLVES}" in given_back
    # FR-448-1: the first check's verdict on the finding it accepted, with its
    # reason.
    assert accepted_first is not None
    assert f"Accepted: {COUNT_HOLDS}" in accepted_first
    # FR-448-1: only the important findings the fix validator checked, not the nit.
    assert entry(verdicts, "R1-3") is None


def test_finding_still_not_accepted_is_listed_only_with_the_findings_to_check(
    remote: Path, tmp_path: Path
) -> None:
    roles = ScriptedQuery(
        [
            *declined_round(),
            fix_validator_turn(
                {"R1-1": (False, DECLINE_WRONG), "R1-2": (True, COUNT_HOLDS)}
            ),
            implementer_turn({"TILES.md": "Tiles for 5\n"}, "Deal to every player"),
            fix_validator_turn({"R1-1": (False, FIX_STILL_SKIPS)}),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    comment = pr_comment(github)
    verdicts = section(comment, VERDICTS)
    accepted_first = entry(verdicts, "R1-2")
    # FR-448-1: the finding FR-440-6 made a finding to check isn't in the list.
    assert entry(verdicts, "R1-1") is None
    assert FIX_STILL_SKIPS not in verdicts
    # FR-440-6, FR-30: it's listed with the findings to check.
    assert entry(section(comment, TO_CHECK), "R1-1") is not None
    # FR-448-1: the finding the fix validator accepted is still in the list.
    assert accepted_first is not None
    assert f"Accepted: {COUNT_HOLDS}" in accepted_first
