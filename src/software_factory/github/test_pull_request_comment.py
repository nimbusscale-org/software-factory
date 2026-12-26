from dataclasses import replace

from software_factory.github.pull_request_comment import review_comment
from software_factory.github.review_findings import FixVerdict
from software_factory.github.test_pull_request import (
    IMPORTANT,
    NIT_GIVEN,
    NIT_LAST_ROUND,
    OLD_BUG,
    TO_CHECK,
    record,
)
from software_factory.roles.agent_list import AgentListEntry


def start(
    agent: str, *, resumed: bool, replies: int, turn_budget: int
) -> AgentListEntry:
    return AgentListEntry(
        agent=agent,
        resumed=resumed,
        session_id="session-1",
        ended="success",
        error=None,
        turns=replies,
        replies=replies,
        turn_budget=turn_budget,
        cost_usd=0.5,
        duration_ms=1000,
        result=None,
    )


def test_comment_lists_the_findings_the_implementer_didnt_get() -> None:
    comment = review_comment(record(IMPORTANT, NIT_GIVEN, OLD_BUG, NIT_LAST_ROUND))

    # FR-25.
    assert "**R1-3**, a pre-existing finding" in comment
    assert "`src/tiles.py:12`: A name could be clearer." in comment
    assert "R1-1" not in comment
    assert "R1-2" not in comment


def test_comment_lists_findings_to_check() -> None:
    comment = review_comment(record(IMPORTANT, TO_CHECK))

    # FR-30.
    assert "**R2-2**, from the quality reviewer, `src/tiles.py:12`: Check" in comment


def test_comment_names_the_reviewer_of_each_finding() -> None:
    comment = review_comment(record(IMPORTANT, OLD_BUG, NIT_LAST_ROUND, TO_CHECK))

    # FR-62.
    assert "**R1-3**, a pre-existing finding from the quality reviewer," in comment
    assert "**R2-1**, a nit from the quality reviewer," in comment
    assert "**R2-2**, from the quality reviewer," in comment


def test_comment_says_none_for_an_empty_list() -> None:
    comment = review_comment(record(IMPORTANT))

    # FR-25, FR-30, FR-448-1, FR-528-3, FR-806-1: with nothing to list, the comment
    # gives each list as None.
    assert comment.count("None.") == 5


def test_comment_lists_each_start_and_resume_past_its_turn_budget() -> None:
    starts = [
        start("implementer", resumed=False, replies=40, turn_budget=40),
        start("quality reviewer", resumed=False, replies=12, turn_budget=10),
        start("implementer", resumed=True, replies=41, turn_budget=40),
    ]

    comment = review_comment(replace(record(IMPORTANT), starts=starts))

    # FR-528-3: a start that took as many turns as its turn budget isn't listed.
    assert (
        "- The quality reviewer, started: 12 turns, past its turn budget of 10.\n"
        "- The implementer, resumed: 41 turns, past its turn budget of 40.\n"
    ) in comment
    assert comment.count("past its turn budget") == 2


def test_comment_lists_a_verdict_the_fix_validator_didnt_accept() -> None:
    verdict = FixVerdict(accepted=False, reason="It still skips the last player.")
    rejected = replace(
        IMPORTANT, finding=replace(IMPORTANT.finding, fix_verdict=verdict)
    )

    comment = review_comment(record(rejected))

    verdicts = comment.split("## The fix validator's verdicts\n", 1)[1]
    # FR-62.
    assert "- **R1-1**, from the quality reviewer," in verdicts
    # FR-448-1.
    assert "Not accepted: It still skips the last player." in verdicts
