import asyncio
import json
import sys
from typing import TYPE_CHECKING

import pytest

from software_factory.github.api import (
    GitHubError,
    GraphQL,
    Reply,
    Repo,
    RestReply,
    ask,
    gh_graphql,
    patch,
)
from software_factory.github.fake_github import FakeGitHub

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue


class Count(Reply):
    total_count: int


class CountReply(Reply):
    count: Count


def test_repo_is_read_from_owner_and_name() -> None:
    # FR-1: the repo is given as owner/name.
    assert Repo.parse("example-org/example-repo") == Repo("example-org", "example-repo")


@pytest.mark.parametrize(
    "text", ["example-repo", "/example-repo", "example-org/", "a/b/c"]
)
def test_repo_that_isnt_owner_and_name_is_refused(text: str) -> None:
    # FR-1: a repo that isn't given as owner/name is refused.
    with pytest.raises(ValueError, match="Give it as owner/name"):
        Repo.parse(text)


def replying(data: JsonValue) -> GraphQL:
    async def fake(_query: str, _variables: Mapping[str, JsonValue]) -> JsonValue:
        return {"data": data}

    return fake


def test_reply_that_doesnt_fit_its_schema_ends_the_run() -> None:
    github = replying({"count": {"totalCount": "3"}})

    # TR-14, FR-645-1.
    with pytest.raises(GitHubError, match="doesn't fit its schema"):
        asyncio.run(ask(github, "query Count { }", {}, CountReply))


def test_reply_with_data_of_another_shape_ends_the_run() -> None:
    github = FakeGitHub(broken={"Count"})

    # TR-14, FR-645-1.
    with pytest.raises(GitHubError, match="doesn't fit its schema"):
        asyncio.run(ask(github, "query Count { }", {}, CountReply))


def test_reply_with_no_data_ends_the_run() -> None:
    async def github(_query: str, _variables: Mapping[str, JsonValue]) -> JsonValue:
        return {"errors": [{"message": "Something went wrong"}]}

    # TR-14, FR-645-1.
    with pytest.raises(GitHubError, match="doesn't fit its schema"):
        asyncio.run(ask(github, "query Count { }", {}, CountReply))


class Setting(RestReply):
    allow_auto_merge: bool


def test_rest_reply_that_doesnt_fit_its_schema_ends_the_run() -> None:
    async def github(_path: str, _fields: Mapping[str, JsonValue]) -> JsonValue:
        return {"allow_auto_merge": "true"}

    # TR-14, FR-645-1.
    with pytest.raises(GitHubError, match="doesn't fit its schema"):
        asyncio.run(patch(github, "repos/o/r", {"allow_auto_merge": True}, Setting))


def fake_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: str) -> None:
    """Puts a gh on the PATH that runs `script`, a Python program."""
    folder = tmp_path / "bin"
    folder.mkdir()
    gh = folder / "gh"
    gh.write_text(f"#!{sys.executable}\n{script}")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder))


def test_gh_that_fails_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    errors = {"errors": [{"message": "Could not resolve to a Repository"}]}
    fail = (
        "import sys\n"
        f"print({json.dumps(errors)!r})\n"
        "print('gh: Could not resolve to a Repository', file=sys.stderr)\n"
        "sys.exit(1)\n"
    )
    fake_gh(tmp_path, monkeypatch, fail)

    with pytest.raises(GitHubError, match="failed: gh: Could not resolve") as error:
        asyncio.run(gh_graphql("query Count { }", {}))

    # TD-60: the issue tool tells an issue the repo doesn't have from a failure by the
    # errors in GitHub's reply.
    assert error.value.reply == errors


def test_gh_reply_that_isnt_json_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_gh(tmp_path, monkeypatch, "print('<html>')\n")

    # FR-645-1: a reply that isn't JSON doesn't fit its schema either.
    with pytest.raises(GitHubError, match="isn't JSON"):
        asyncio.run(gh_graphql("query Count { }", {}))


def test_gh_that_isnt_installed_ends_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    # FR-645-1.
    with pytest.raises(GitHubError, match="gh, isn't installed"):
        asyncio.run(gh_graphql("query Count { }", {}))
