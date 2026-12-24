import re
from typing import TYPE_CHECKING

from software_factory.loop.conftest import (
    ISSUE_NUMBER,
    board_status,
    doc_reviewer_turn,
    fake_github,
    implementer_turn,
    push_files,
    quality_reviewer_turn,
    services,
    start_run,
)
from software_factory.roles.fake_agent_sdk import ScriptedQuery
from software_factory.roles.implementer import IMPLEMENTER

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.fake_agent_sdk import RoleTurn

FUNCTIONAL_SPEC = "docs/functional-spec.md"
TECHNICAL_SPEC = "docs/technical-spec.md"
# An issue that isn't the run's.
OTHER_ISSUE = 99

# The sample projects' IDs in the issue form are built from their parts, since the doc
# check takes an ID written out in this file as a citation of this repo's specs.
FR_ISSUE = f"FR-{ISSUE_NUMBER}-1"
TR_ISSUE = f"TR-{ISSUE_NUMBER}-1"
TR_OTHER_ISSUE = f"TR-{OTHER_ISSUE}-1"


def functional_spec(*items: str) -> str:
    """A functional spec with one section that holds `items`."""
    return "# Functional spec\n\n## F-SEC-1. Tiles\n\n" + "\n\n".join(items) + "\n"


def technical_spec(*items: str) -> str:
    """A technical spec with one section that holds `items`."""
    return "# Technical spec\n\n## T-SEC-1. Tiles\n\n" + "\n\n".join(items) + "\n"


def requirement(item_id: str, what: str) -> str:
    return f"**{item_id}.** The game shall {what}."


def form(prefix: str) -> str:
    """The ID form the check names for an item with `prefix` in a run on the issue."""
    return f"{prefix}-{ISSUE_NUMBER}-<count>"


def reviews_after_a_retry(first: RoleTurn, retry: RoleTurn) -> ScriptedQuery:
    """The implementer's first result fails the check step, its retry passes, and the
    round's reviews find nothing."""
    return ScriptedQuery([first, retry, quality_reviewer_turn([]), doc_reviewer_turn()])


def names(prompt: str, item_id: str) -> bool:
    """Whether `prompt` names `item_id` as a whole ID, not as the start of a longer
    one, such as an item in the issue form that starts with it."""
    return re.search(rf"(?<![\w-]){re.escape(item_id)}(?![\w-])", prompt) is not None


def test_new_spec_item_in_the_plain_form_goes_back_to_the_implementer(
    remote: Path, tmp_path: Path
) -> None:
    roles = reviews_after_a_retry(
        implementer_turn(
            {FUNCTIONAL_SPEC: functional_spec(requirement("FR-1", "have tiles"))},
            "Add the tiles",
        ),
        implementer_turn(
            {FUNCTIONAL_SPEC: functional_spec(requirement(FR_ISSUE, "have tiles"))},
            "Number the tiles item for the issue",
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-468-1, FR-794-1: the check step failed on the item's ID, and the retry's
    # message named the item and the form its ID should have.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert names(retry_prompt, "FR-1")
    assert form("FR") in retry_prompt
    # FR-468-1: an item whose ID has the run's issue number passes the check step, so
    # the reviews ran and the PR opened.
    assert len(github.pull_requests) == 1
    assert board_status(github) == "In review"


def test_new_spec_item_with_another_issues_number_goes_back_to_the_implementer(
    remote: Path, tmp_path: Path
) -> None:
    roles = reviews_after_a_retry(
        implementer_turn(
            {
                TECHNICAL_SPEC: technical_spec(
                    requirement(TR_OTHER_ISSUE, "store tiles")
                )
            },
            "Add the tile store",
        ),
        implementer_turn(
            {TECHNICAL_SPEC: technical_spec(requirement(TR_ISSUE, "store tiles"))},
            "Number the tile store item for the issue",
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-468-1, FR-794-1.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert names(retry_prompt, TR_OTHER_ISSUE)
    assert form("TR") in retry_prompt
    # FR-468-1.
    assert len(github.pull_requests) == 1


def test_spec_item_the_base_branch_defines_is_not_new_when_it_moves(
    author: Path, remote: Path, tmp_path: Path
) -> None:
    push_files(author, {FUNCTIONAL_SPEC: functional_spec(requirement("FR-1", "exist"))})
    # The result moves the base branch's item to a section of its own, and adds one.
    moved = (
        "# Functional spec\n\n## F-SEC-1. Tiles\n\n{added}\n\n"
        "## F-SEC-2. The game\n\n" + requirement("FR-1", "exist") + "\n"
    )
    roles = reviews_after_a_retry(
        implementer_turn(
            {FUNCTIONAL_SPEC: moved.format(added=requirement("FR-2", "have tiles"))},
            "Add the tiles",
        ),
        implementer_turn(
            {FUNCTIONAL_SPEC: moved.format(added=requirement(FR_ISSUE, "have tiles"))},
            "Number the tiles item for the issue",
        ),
    )
    github = fake_github()

    start_run(services(github, roles, remote, tmp_path / "home"))

    assert not roles.turns
    # FR-468-1: only the item the result added failed the check step.
    [_, retry_prompt] = roles.prompts_of(IMPLEMENTER.name)
    assert names(retry_prompt, "FR-2")
    assert not names(retry_prompt, "FR-1")
    # FR-468-1: the moved item kept its plain ID and still passed.
    assert len(github.pull_requests) == 1
