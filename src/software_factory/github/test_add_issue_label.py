import asyncio
from typing import TYPE_CHECKING

from software_factory.github.add_issue_label import add_issue_label
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import REPO

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue


def test_a_repo_with_no_commits_gets_the_label() -> None:
    created: list[JsonValue] = []

    async def github(query: str, variables: Mapping[str, JsonValue], /) -> JsonValue:
        if "CreateLabel" in query:
            created.append(variables["name"])
            return {"data": {"createLabel": {"label": {"id": "LA_1"}}}}
        if "ReadLabel" in query:
            return {"data": {"repository": {"label": None}}}
        return {"data": {"repository": {"id": "R_repo", "defaultBranchRef": None}}}

    asyncio.run(add_issue_label(github, REPO, "from-nit"))

    # FR-689-6.
    assert created == ["from-nit"]


def test_a_label_created_after_the_look_ends_the_command_well() -> None:
    created: list[JsonValue] = []

    async def github(query: str, variables: Mapping[str, JsonValue], /) -> JsonValue:
        if "CreateLabel" in query:
            created.append(variables["name"])
            message = "A request to GitHub failed: Name has already been taken"
            raise GitHubError(message)
        if "ReadLabel" in query:
            label: JsonValue = {"id": "LA_1"} if created else None
            return {"data": {"repository": {"label": label}}}
        return {"data": {"repository": {"id": "R_repo", "defaultBranchRef": None}}}

    line = asyncio.run(add_issue_label(github, REPO, "from-nit"))

    # FR-689-6: a label something else creates meanwhile counts as one the repo has.
    assert line == f"{REPO} has the label from-nit."
