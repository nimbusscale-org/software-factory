"""The lists in the comment the plan command posts on the PR (FR-406-18)."""

from typing import TYPE_CHECKING

from software_factory.github.finding_lists import NONE, indent
from software_factory.github.pull_request import quote

if TYPE_CHECKING:
    from software_factory.loop.plan_answers import DeclinedFinding, NotGivenFinding
    from software_factory.loop.planning import PlanningEnd
    from software_factory.roles.planner import BlueprintDecision


def planning_lists(end: PlanningEnd) -> str:
    """Says None. for a list that has nothing in it."""
    sections = {
        # Meets FR-406-33.
        "The planner's decisions on open points": list(
            map(decision_item, end.decisions)
        ),
        # Meets FR-406-22.
        "Findings the planner declined": list(map(declined_item, end.declined)),
        # Meets FR-406-34.
        "Findings the planner didn't get": list(map(not_given_item, end.not_given)),
    }
    return (
        "\n\n".join(
            f"## {heading}\n\n" + ("\n\n".join(items) if items else NONE)
            for heading, items in sections.items()
        )
        + "\n"
    )


def decision_item(decision: BlueprintDecision) -> str:
    return (
        f"- On this text:\n\n{quote(decision.about)}\n\n"
        f"  It left unclear: {indent(decision.unclear)}\n\n"
        f"  The planner chose: {indent(decision.decision)}"
    )


def declined_item(declined: DeclinedFinding) -> str:
    reason = (
        f"Declined because: {indent(declined.reason)}"
        if declined.reason.strip()
        else "Declined with no reason."
    )
    # Meets FR-62.
    return f"- From the {declined.reviewer}:\n\n{quote(declined.text)}\n\n  {reason}"


def not_given_item(not_given: NotGivenFinding) -> str:
    # Meets FR-62.
    return f"- From the {not_given.reviewer}:\n\n{quote(not_given.text)}"
