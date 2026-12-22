import asyncio
from typing import TYPE_CHECKING

from software_factory.github.add_issue_label import add_issue_label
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
