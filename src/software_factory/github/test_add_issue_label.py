import asyncio
import json
from typing import TYPE_CHECKING

import pytest

from software_factory.github import api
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
            taken = "Name has already been taken"
            message = f"A request to GitHub failed: gh: {taken}"
            raise GitHubError(message, reply={"errors": [{"message": taken}]})
        if "ReadLabel" in query:
            label: JsonValue = {"id": "LA_1"} if created else None
            return {"data": {"repository": {"label": label}}}
        return {"data": {"repository": {"id": "R_repo", "defaultBranchRef": None}}}

    line = asyncio.run(add_issue_label(github, REPO, "from-nit"))

    # FR-689-6: a label something else creates meanwhile counts as one the repo has.
    assert line == f"{REPO} has the label from-nit."


def test_a_create_request_that_hangs_fails_though_the_label_is_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[JsonValue] = []

    async def gh_api(_: tuple[str, ...], request: str) -> JsonValue:
        body = json.loads(request)
        if "CreateLabel" in body["query"]:
            created.append(body["variables"]["name"])
            await asyncio.Event().wait()
        if "ReadLabel" in body["query"]:
            label: JsonValue = {"id": "LA_1"} if created else None
            return {"data": {"repository": {"label": label}}}
        return {"data": {"repository": {"id": "R_repo", "defaultBranchRef": None}}}

    monkeypatch.setattr(api, "gh_api", gh_api)
    monkeypatch.setattr(api, "REQUEST_LIMIT_SECONDS", 0.5)

    # TR-710-1.
    with pytest.raises(GitHubError, match="took over"):
        asyncio.run(add_issue_label(api.gh_graphql_in_time, REPO, "from-nit"))
    assert created == ["from-nit"]
