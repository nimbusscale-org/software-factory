from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.loop.run import RunRefusedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

# A decision with no Why, which the doc check reports as only worth a look.
SPEC_WITH_A_SIGNAL = (
    "# Technical spec\n\n## T-SEC-1. Decisions\n\n**AD-1.** Python for the whole app.\n"
)


def test_doc_check_line_only_worth_a_look_on_the_default_branch_doesnt_refuse_the_run(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"docs/technical-spec.md": SPEC_WITH_A_SIGNAL})
    roles = ScriptedQuery(
        [
            implementer_turn({"TILES.md": "Tiles\n"}, "Add the tiles"),
            quality_reviewer_turn([]),
            doc_reviewer_turn(),
        ]
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-360-1.
    assert roles.prompts_of(IMPLEMENTER.name)
    assert len(github.pull_requests) == 1


def test_refusal_for_broken_rules_gives_10_of_them_and_how_many_more(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    items = "".join(
        f"**FR-{n}.** The game shall deal {n} tiles.\n\n" for n in range(1, 13)
    )
    spec = f"# Functional spec\n\n## F-SEC-1. Tiles\n\n{items}{items}"
    push_files(author, {"docs/functional-spec.md": spec})

    with pytest.raises(RunRefusedError) as refused:
        start_run(services(fake_github(), ScriptedQuery([]), remote, tmp_path / "home"))

    # FR-360-1, FR-122.
    reason = str(refused.value)
    assert reason.count("\nRULE ") == 10
    assert "... and 2 more RULE lines" in reason
