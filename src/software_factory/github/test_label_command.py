import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from software_factory.github import label_command as command
from software_factory.github.api import GitHubError
from software_factory.github.fake_github import REPO, FakeGitHub

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import JsonValue

REFUSAL = "A request to GitHub failed: gh: Resource not accessible"


@dataclass
class Refusing:
    """The fake GitHub, refusing each operation in `refused` with a reply."""

    github: FakeGitHub
    refused: dict[str, str]

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue], /
    ) -> JsonValue:
        for operation, message in self.refused.items():
            if operation in query:
                raise GitHubError(message, reply={"data": None})
        return await self.github(query, variables)


def run_main(monkeypatch: pytest.MonkeyPatch, graphql: FakeGitHub | Refusing) -> None:
    monkeypatch.setattr(command, "gh_graphql", graphql)
    monkeypatch.setattr(sys, "argv", ["add-issue-label", str(REPO), "from-nit"])
    command.main()


def test_a_label_in_another_case_counts_as_the_repos(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    github = FakeGitHub(labels=["not-from-nit", "From-Nit"])

    run_main(monkeypatch, github)

    # FR-689-6: GitHub refuses a label whose name differs from another's only in case,
    # so the repo has the label already.
    assert github.labels == ["not-from-nit", "From-Nit"]
    assert "already has the label 'From-Nit'" in capsys.readouterr().out


def test_a_refused_label_the_repo_lacks_ends_with_githubs_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    github = FakeGitHub(labels=["not-from-nit"])

    with pytest.raises(SystemExit) as error:
        run_main(monkeypatch, Refusing(github, {"CreateLabel": REFUSAL}))

    # FR-645-1.
    assert github.operations[-1] == "SearchLabels"
    assert error.value.code == REFUSAL


def test_a_failed_search_ends_with_the_error_from_creating_the_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused = {"CreateLabel": REFUSAL, "SearchLabels": "The search failed."}

    with pytest.raises(SystemExit) as error:
        run_main(monkeypatch, Refusing(FakeGitHub(labels=[]), refused))

    # FR-645-1.
    assert error.value.code == REFUSAL
