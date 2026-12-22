import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from software_factory.github import label_command as command
from software_factory.github.api import GitHubError, GraphQL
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


def run_main(monkeypatch: pytest.MonkeyPatch, graphql: GraphQL) -> None:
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
    assert "has the label 'From-Nit'" in capsys.readouterr().out


def test_a_repo_with_no_commits_gets_the_label(monkeypatch: pytest.MonkeyPatch) -> None:
    github = FakeGitHub(labels=[], default_branch=None)

    run_main(monkeypatch, github)

    # FR-689-6.
    assert github.labels == ["from-nit"]


def test_a_label_created_before_a_timeout_isnt_called_one_the_repo_had(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    github = FakeGitHub(labels=[])

    async def time_out_after_creating(
        query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        reply = await github(query, variables)
        if "CreateLabel" in query:
            message = "A request to GitHub failed: gh: HTTP 504"
            raise GitHubError(message, reply={"message": "No response in time."})
        return reply

    run_main(monkeypatch, time_out_after_creating)

    # Bug: a label the request had just created was reported as one the repo had
    # before.
    output = capsys.readouterr().out
    assert "has the label 'from-nit'" in output
    assert "already" not in output
    assert "Nothing changed" not in output


def test_a_refused_label_the_repo_lacks_ends_with_githubs_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    github = FakeGitHub(labels=["not-from-nit"])

    with pytest.raises(SystemExit) as error:
        run_main(monkeypatch, Refusing(github, {"CreateLabel": REFUSAL}))

    # FR-689-6: once GitHub refuses the label, the command looks for it in another
    # case.
    assert github.operations[-1] == "SearchLabels"
    # FR-645-1.
    assert error.value.code == REFUSAL


def test_a_failed_search_ends_with_the_error_from_creating_the_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused = {"CreateLabel": REFUSAL, "SearchLabels": "The search failed."}

    with pytest.raises(SystemExit) as error:
        run_main(monkeypatch, Refusing(FakeGitHub(labels=[]), refused))

    # FR-645-1.
    assert error.value.code == REFUSAL
