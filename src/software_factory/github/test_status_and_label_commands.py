import json
import pkgutil
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from software_factory.config import factory_config
from software_factory.github import api
from software_factory.github.api import GitHubError
from software_factory.github.fake_board import FakeBoard, FakeOption
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.fake_requests import expect, text

if TYPE_CHECKING:
    from pydantic import JsonValue

PYPROJECT = Path(__file__).parents[3] / "pyproject.toml"

TILES = FakeIssue(number=7, title="Add the tiles", body="## Why\n\nTiles.\n")

REFUSAL = "A request to GitHub failed: HTTP 401: Bad credentials"


@dataclass(frozen=True)
class Ended:
    status: int
    stdout: str
    stderr: str


@dataclass
class FakeGh:
    """Stands in for `gh api`, and answers from the fake GitHub."""

    github: FakeGitHub
    # The operation whose request is refused, such as `AddItem`, or None.
    refused: str | None = None
    # The name, color and description of each label created.
    created: list[tuple[str, str, str]] = field(default_factory=list)

    async def __call__(self, arguments: tuple[str, ...], request: str) -> JsonValue:
        expect("a GraphQL request", holds=arguments == ("graphql",))
        body = json.loads(request)
        query: str = body["query"]
        variables: dict[str, JsonValue] = body["variables"]
        if "owner" in variables and "name" in variables:
            asked = (variables["owner"], variables["name"])
            expect("the repo's name", holds=asked == (REPO.owner, REPO.name))
        if self.refused is not None and re.search(rf"\b{self.refused}\b", query):
            raise GitHubError(REFUSAL)
        if re.search(r"\bmutation\s+CreateLabel\b", query):
            return self.create_label(variables)
        return await self.github(query, variables)

    def create_label(self, variables: dict[str, JsonValue]) -> JsonValue:
        expect("the repo's ID", holds=text(variables, "repositoryId") == "R_repo")
        name = text(variables, "name")
        expect("a name no label has", holds=name not in self.github.labels)
        self.github.labels.append(name)
        label = (name, text(variables, "color"), text(variables, "description"))
        self.created.append(label)
        return {"data": {"createLabel": {"label": {"id": f"LA_{name}"}}}}


@dataclass
class Commands:
    monkeypatch: pytest.MonkeyPatch
    capsys: pytest.CaptureFixture[str]

    def run(self, gh: FakeGh, command: str, *arguments: str) -> Ended:
        """Runs the command as its script in pyproject.toml does."""
        scripts = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"][
            "scripts"
        ]
        main = pkgutil.resolve_name(scripts[command])
        self.monkeypatch.setattr(api, "gh_api", gh)
        self.monkeypatch.setattr(sys, "argv", [command, *arguments])
        code: object = None
        try:
            code = main()
        except SystemExit as error:
            code = error.code
        output = self.capsys.readouterr()
        if code is None or isinstance(code, int):
            return Ended(code or 0, output.out, output.err)
        # Python prints any other exit code on stderr, and exits with 1.
        return Ended(1, output.out, f"{output.err}{code}\n")


@pytest.fixture
def commands(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Commands:
    return Commands(monkeypatch, capsys)


def factory_board() -> FakeBoard:
    statuses = factory_config().statuses.items()
    return FakeBoard(options=[FakeOption(f"opt-{key}", s.name) for key, s in statuses])


def lists_each(names: list[str], ended: Ended) -> bool:
    """Whether the command's output has each name, with spaces, hyphens or
    underscores between its words."""
    output = re.sub(r"[-_\s]+", " ", ended.stdout + ended.stderr).casefold()
    return all(re.sub(r"[-_]", " ", name).casefold() in output for name in names)


def test_the_status_command_moves_an_issue_to_each_status(commands: Commands) -> None:
    for key, status in factory_config().statuses.items():
        for argument in (key.replace("_", "-"), key):
            for start in ({}, {TILES.id: None}, {TILES.id: "opt-backlog"}):
                board = factory_board()
                board.items = dict(start)
                gh = FakeGh(FakeGitHub(issues=[TILES], boards=[board]))

                ended = commands.run(
                    gh, "update-issue-status", str(REPO), str(TILES.number), argument
                )

                # FR-689-4.
                assert ended.status == 0, ended.stderr
                assert board.status_of(TILES) == status.name
                assert list(board.items) == [TILES.id]


def test_the_status_command_refuses_a_status_the_board_doesnt_have(
    commands: Commands,
) -> None:
    board = factory_board()
    board.items = {TILES.id: "opt-ready"}
    gh = FakeGh(FakeGitHub(issues=[TILES], boards=[board]))

    ended = commands.run(
        gh, "update-issue-status", str(REPO), str(TILES.number), "on-hold"
    )

    # FR-689-5.
    assert gh.github.mutations == []
    assert board.items == {TILES.id: "opt-ready"}
    assert lists_each(list(factory_config().statuses), ended)
    # FR-689-5: the exit status shows the caller that nothing changed.
    assert ended.status != 0


def test_the_status_command_fails_when_github_refuses_the_move(
    commands: Commands,
) -> None:
    board = factory_board()
    gh = FakeGh(FakeGitHub(issues=[TILES], boards=[board]), refused="SetItemStatus")

    ended = commands.run(
        gh, "update-issue-status", str(REPO), str(TILES.number), "ready"
    )

    # FR-645-1.
    assert ended.status != 0
    assert REFUSAL in ended.stderr


def test_the_label_command_adds_each_of_the_factorys_labels(
    commands: Commands,
) -> None:
    for name, label in factory_config().labels.items():
        gh = FakeGh(FakeGitHub(labels=["bug"]))

        ended = commands.run(gh, "add-issue-label", str(REPO), name)

        # FR-689-6.
        assert ended.status == 0, ended.stderr
        assert gh.created == [(name, label.color, label.description)]
        assert gh.github.mutations == []


def test_the_label_command_leaves_a_label_the_repo_has(commands: Commands) -> None:
    for name in factory_config().labels:
        gh = FakeGh(FakeGitHub(labels=[name]))

        ended = commands.run(gh, "add-issue-label", str(REPO), name)

        # FR-689-6.
        assert ended.status == 0, ended.stderr
        assert gh.created == []
        assert gh.github.mutations == []


def test_the_label_command_refuses_a_label_that_isnt_the_factorys(
    commands: Commands,
) -> None:
    gh = FakeGh(FakeGitHub(labels=[]))

    ended = commands.run(gh, "add-issue-label", str(REPO), "wontfix")

    # FR-689-7.
    assert gh.created == []
    assert gh.github.mutations == []
    assert lists_each(list(factory_config().labels), ended)
    # FR-689-7: the exit status shows the caller that nothing changed.
    assert ended.status != 0


def test_the_label_command_fails_when_github_refuses_the_label(
    commands: Commands,
) -> None:
    gh = FakeGh(FakeGitHub(labels=[]), refused="CreateLabel")

    ended = commands.run(gh, "add-issue-label", str(REPO), "from-nit")

    # FR-645-1.
    assert ended.status != 0
    assert REFUSAL in ended.stderr
