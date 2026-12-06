"""Tests of the run-end record when an error the workflow doesn't handle ends a run."""

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from software_factory.loop.conftest import fake_github, services, start_run
from software_factory.roles.fake_agent_sdk import ScriptedQuery

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue


class ReadFailedError(Exception):
    pass


def test_unhandled_error_before_the_run_starts_is_recorded(
    remote: Path, tmp_path: Path
) -> None:
    github = fake_github()

    async def failing_read(query: str, variables: Mapping[str, JsonValue]) -> JsonValue:
        if "ReadIssue" in query:
            message = "The read crashed."
            raise ReadFailedError(message)
        return await github(query, variables)

    record_path = tmp_path / "run-end.json"
    run_services = replace(
        services(github, ScriptedQuery([]), remote, tmp_path / "home"),
        graphql=failing_read,
        run_end=record_path,
    )

    with pytest.raises(ReadFailedError):
        start_run(run_services)

    record = json.loads(record_path.read_text())
    # FR-429-2: a run that an error the workflow doesn't handle keeps from starting is
    # recorded as refused.
    assert record["outcome"] == "refused"
    assert "The read crashed." in record["reason"]
    assert record["github_changes"] == []
