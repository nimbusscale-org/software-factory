from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    board_status,
    fake_github,
    push_files,
    services,
    start_run,
)
from software_factory.loop.run import RunRefusedError
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

# A spec that defines FR-1 twice, which the doc check prints as a RULE line.
BROKEN_SPEC = (
    "# Functional spec\n\n## F-SEC-1. Tiles\n\n"
    "**FR-1.** The game shall deal 7 tiles to each player.\n\n"
    "**FR-1.** The game shall deal 8 tiles to each player.\n"
)
BROKEN_RULE = "RULE docs/functional-spec.md:7 FR-1 is defined twice in this doc"


def test_default_branch_that_breaks_a_doc_check_rule_refuses_the_run(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {"docs/functional-spec.md": BROKEN_SPEC})
    github = fake_github()
    roles = ScriptedQuery([])

    # FR-360-1.
    with pytest.raises(RunRefusedError) as refused:
        start_run(services(github, roles, remote, tmp_path / "home"))

    # FR-360-2: the reason gives the broken rule.
    assert BROKEN_RULE in str(refused.value)
    # FR-360-1: refused before any work.
    assert not roles.prompts_of(IMPLEMENTER.name)
    assert github.pull_requests == []
    # FR-123, FR-124.
    assert board_status(github) == "Needs attention"
    [comment] = github.comments.get(github.issue(ISSUE_NUMBER).id, [])
    assert BROKEN_RULE in comment
