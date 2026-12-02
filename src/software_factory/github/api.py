import asyncio
import json
import os
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError
from pydantic.alias_generators import to_camel

if TYPE_CHECKING:
    from collections.abc import Mapping


class GitHubError(Exception):
    """A request to GitHub failed, its reply doesn't fit its schema (TR-33), or GitHub
    lacks what the factory's config needs, such as a board with no Status field.

    The message says why, in words for the owner.
    """

    def __init__(self, message: str, reply: JsonValue = None) -> None:
        super().__init__(message)
        # The JSON GitHub sent with a failed request, such as its errors, or None when
        # it sent none.
        self.reply = reply


class GraphQL(Protocol):
    """Sends one request to GitHub's GraphQL API, and hands back the reply's JSON."""

    async def __call__(
        self, query: str, variables: Mapping[str, JsonValue], /
    ) -> JsonValue: ...


class Reply(BaseModel):
    """The schema for the data in a reply from GitHub (TR-14, TD-10).

    Strict, so a field of the wrong type doesn't fit, such as a number given as text.
    """

    model_config = ConfigDict(strict=True, frozen=True, alias_generator=to_camel)


@dataclass(frozen=True)
class Repo:
    owner: str
    name: str

    @classmethod
    def parse(cls, owner_and_name: str) -> Repo:
        """Reads a repo given as `owner/name`, such as `example-org/example-repo`."""
        owner, slash, name = owner_and_name.partition("/")
        if not owner or not slash or not name or "/" in name:
            message = f"{owner_and_name!r} isn't a repo. Give it as owner/name."
            raise ValueError(message)
        return cls(owner=owner, name=name)

    def __str__(self) -> str:
        return f"{self.owner}/{self.name}"


async def ask[ReplyT: Reply](
    graphql: GraphQL,
    query: str,
    variables: Mapping[str, JsonValue],
    reply_model: type[ReplyT],
) -> ReplyT:
    """Sends the request, and checks the reply's data against `reply_model`."""
    reply = await graphql(query, variables)
    data = reply.get("data") if isinstance(reply, dict) else None
    try:
        return reply_model.model_validate(data)
    except ValidationError as error:
        message = f"A reply from GitHub doesn't fit its schema: {error}"
        raise GitHubError(message) from error


async def gh_graphql(query: str, variables: Mapping[str, JsonValue]) -> JsonValue:
    """Sends the request with the GitHub CLI, logged in as the machine's user."""
    executable = shutil.which("gh")
    if executable is None:
        message = "The GitHub CLI, gh, isn't installed, or isn't on the PATH."
        raise GitHubError(message)
    # A run has no one at the terminal, so gh fails rather than ask a question.
    env = {**os.environ, "GH_PROMPT_DISABLED": "1"}
    process = await asyncio.create_subprocess_exec(
        *(executable, "api", "graphql", "--input", "-"),
        env=env,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    request = json.dumps({"query": query, "variables": dict(variables)})
    stdout, stderr = await process.communicate(request.encode())
    if process.returncode != 0:
        message = f"A request to GitHub failed: {stderr.decode().strip()}"
        # gh exits with 1 when GitHub's reply holds errors, and still prints the reply.
        raise GitHubError(message, reply=json_or_none(stdout))
    try:
        reply: JsonValue = json.loads(stdout)
    except json.JSONDecodeError as error:
        message = f"A reply from GitHub isn't JSON: {error}"
        raise GitHubError(message) from error
    return reply


def json_or_none(text: bytes) -> JsonValue:
    try:
        value: JsonValue = json.loads(text)
    except json.JSONDecodeError:
        return None
    return value
