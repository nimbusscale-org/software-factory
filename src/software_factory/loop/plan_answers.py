"""The workflow's check of the planner's answers to the findings it gets (FR-406-12),
and the findings the planner declined or didn't get (FR-406-22, FR-406-34)."""

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from software_factory.roles.planner import PLANNER
from software_factory.roles.role_result import RoleFailedError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from software_factory.github.review_findings import Mark
    from software_factory.loop.plan_messages import GivenFinding
    from software_factory.roles.planner import FindingAnswer


@dataclass(frozen=True)
class DeclinedFinding:
    """Meets FR-406-22."""

    reviewer: str
    finding_id: str
    # The finding as the planner got it.
    text: str
    reason: str


@dataclass(frozen=True)
class NotGivenFinding:
    """Meets FR-406-34."""

    reviewer: str
    text: str


# Meets FR-406-12.
REASON_MARKS: frozenset[Mark] = frozenset({"important", "to_check"})


def declined_findings(
    given: Sequence[GivenFinding],
    answers: Sequence[FindingAnswer],
    *,
    each_answered: bool = True,
) -> list[DeclinedFinding]:
    """Each finding in `given` that the planner's `answers` decline, with its reason.

    Raises RoleFailedError when the answers answer a finding more than once, answer a
    finding not in `given`, or decline an important finding or a finding to check
    with no reason (FR-406-12). When `each_answered` is True, it also raises when they
    leave out a finding in `given`.
    """
    counts = Counter(answer.finding_id for answer in answers)
    given_ids = {n.finding_id for n in given}
    by_id = {answer.finding_id: answer for answer in answers}
    problems = []
    left_out = [n.finding_id for n in given if n.finding_id not in counts]
    if each_answered and left_out:
        problems.append(f"it left out {', '.join(left_out)}")
    twice = [finding_id for finding_id, count in counts.items() if count > 1]
    if twice:
        problems.append(f"it answered {', '.join(twice)} more than once")
    not_got = [finding_id for finding_id in counts if finding_id not in given_ids]
    if not_got:
        problems.append(
            f"it answered {', '.join(not_got)}, which the message it answered didn't"
            " give it"
        )
    no_reason = [
        n.finding_id
        for n in given
        if n.mark in REASON_MARKS
        and n.finding_id in by_id
        and not by_id[n.finding_id].taken
        and not by_id[n.finding_id].reason.strip()
    ]
    if no_reason:
        problems.append(f"it declined {', '.join(no_reason)} with no reason")
    if problems:
        message = (
            f"The {PLANNER}'s answer doesn't take or decline each finding it got once,"
            " with a reason for each important finding and each finding to check it"
            f" declines: {'; '.join(problems)}."
        )
        raise RoleFailedError(message)
    return [
        DeclinedFinding(n.reviewer, n.finding_id, n.text, by_id[n.finding_id].reason)
        for n in given
        if n.finding_id in by_id and not by_id[n.finding_id].taken
    ]
