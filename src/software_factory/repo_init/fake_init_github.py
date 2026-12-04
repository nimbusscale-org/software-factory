"""A fake GitHub for the init script's tests: the board's owner, and one repo to set up.

It answers the board setup's requests too, so a test can check what the init script
leaves alone.
"""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from software_factory.github.fake_board_setup import (
    FakeBoardOwner,
    FakeLabel,
    FakeRepo,
    FakeSetupBoard,
    repo_json,
)
from software_factory.github.fake_github import FakePullRequest
from software_factory.github.fake_requests import BadRequestError, expect, text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from pydantic import JsonValue

type Handler = Callable[[Mapping[str, JsonValue]], JsonValue]

REPO_NAME = "example-org/example-repo"


@dataclass
class FakeInitGitHub(FakeBoardOwner):
    repo_to_set_up: FakeRepo = field(default_factory=lambda: FakeRepo(REPO_NAME))
    pull_requests: list[FakePullRequest] = field(default_factory=list)
    # The numbers of the PRs that are merged or closed.
    closed: set[int] = field(default_factory=set)
    # None for a repo with no commits.
    default_branch: str | None = "main"
    private: bool = False

    def __post_init__(self) -> None:
        if not self.boards:
            self.boards.append(FakeSetupBoard())

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue]
    ) -> JsonValue:
        match = re.search(r"\b(?:query|mutation)\s+(\w+)", query)
        if match is None:
            raise BadRequestError(query)
        handlers: dict[str, Handler] = {
            "ReadRepoToSetUp": self.read_repo_to_set_up,
            "LinkRepo": self.link_repo,
            "CreatePullRequest": self.create_pull_request,
        }
        operation = match.group(1)
        if operation not in handlers:
            return await super().__call__(query, variables)
        self.operations.append(operation)
        return {"data": handlers[operation](variables)}

    @property
    def open_pull_requests(self) -> list[FakePullRequest]:
        return [p for p in self.pull_requests if p.number not in self.closed]

    def read_repo_to_set_up(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        repo = self.repo_to_set_up
        name = f"{text(variables, 'owner')}/{text(variables, 'name')}"
        expect("the repo's name", holds=name == REPO_NAME)
        linked: list[JsonValue] = [
            {"id": board.id} for board in self.boards if repo in board.repos
        ]
        # Newest first, as the init script asks.
        open_ones: list[JsonValue] = [
            {
                **pull_request_json(p),
                "headRefName": p.head,
                "isCrossRepository": False,
            }
            for p in reversed(self.open_pull_requests)
        ]
        node = repo_json(repo)
        if not isinstance(node, dict):
            raise BadRequestError(str(node))
        node.update(
            {
                "defaultBranchRef": (
                    None
                    if self.default_branch is None
                    else {"name": self.default_branch}
                ),
                "isPrivate": self.private,
                "projectsV2": {"nodes": linked},
                "pullRequests": {"nodes": open_ones},
            }
        )
        return {"repository": node}

    def link_repo(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        board = self.board_with("board", text(variables, "projectId"))
        repo = self.repo(text(variables, "repositoryId"))
        if repo not in board.repos:
            board.repos.append(repo)
        return {"linkProjectV2ToRepository": {"repository": {"id": repo.id}}}

    def create_pull_request(self, variables: Mapping[str, JsonValue]) -> JsonValue:
        self.repo(text(variables, "repositoryId"))
        head = text(variables, "head")
        # As GitHub does, it refuses a second open PR from the same branch.
        taken = {p.head for p in self.open_pull_requests}
        expect("a branch with no open PR", holds=head not in taken)
        pull_request = FakePullRequest(
            number=100 + len(self.pull_requests),
            base=text(variables, "base"),
            head=head,
            title=text(variables, "title"),
            body=text(variables, "body"),
        )
        self.pull_requests.append(pull_request)
        return {"createPullRequest": {"pullRequest": pull_request_json(pull_request)}}

    def repo(self, repo_id: str) -> FakeRepo:
        expect("the repo's ID", holds=repo_id == self.repo_to_set_up.id)
        return self.repo_to_set_up

    def label(self, label_id: str) -> tuple[FakeRepo, FakeLabel]:
        repo = self.repo_to_set_up
        found = next((x for x in repo.labels if x.id == label_id), None)
        if found is None:
            raise BadRequestError(label_id)
        return repo, found


def pull_request_json(pull_request: FakePullRequest) -> dict[str, JsonValue]:
    url = f"https://github.com/{REPO_NAME}/pull/{pull_request.number}"
    return {"id": pull_request.id, "number": pull_request.number, "url": url}
