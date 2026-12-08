import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.definition import OPUS, RoleDefinition, role_options
from software_factory.roles.fact_checker import (
    FACT_CHECKER,
    FactCheckerResult,
    aborts_job_for,
    fact_checker,
)
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.fake_issue_tool import fake_issue_tool
from software_factory.roles.fake_pull_request_tool import fake_pull_request_tool
from software_factory.roles.issue_tool import ISSUE_TOOL
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from pydantic import JsonValue

SETTLED: dict[str, JsonValue] = {
    "finding_id": "R1-1",
    "label": "F3",
    "label_reason": "The change added the claim.",
    "mark": "important",
    "evidence": "Ran `make --question`, which ran the `+` recipe.",
}

STILL_OPEN: dict[str, JsonValue] = {
    "finding_id": "R1-2",
    "tried": "Read the prompt.",
    "why_open": "Only a call to Claude would show it.",
    "what_to_check": "Run the prompt once.",
}


def fact_check(
    settled: list[JsonValue], still_open: list[JsonValue], status: str = "done"
) -> dict[str, JsonValue]:
    return {
        "status": status,
        "reason": "Checked each finding.",
        "settled": settled,
        "still_open": still_open,
    }


def start(given_ids: list[str], result: dict[str, JsonValue]) -> FactCheckerResult:
    """Runs a fact checker given the findings with `given_ids`, which hands back
    `result`."""
    definition = RoleDefinition(
        name=FACT_CHECKER,
        model=OPUS,
        effort="high",
        prompt="Check the findings.",
        tools=(),
        allowed_rules=(),
        turn_budget=100,
        result_model=FactCheckerResult,
        prompt_cache_ttl="5m",
        aborts_job=aborts_job_for(given_ids),
    )
    runner = RoleRunner(FakeQuery([[result_message(structured_output=result)]]))
    outcome = asyncio.run(
        runner.start(
            definition,
            "Check R1-1 and R1-2.",
            Path("/work/check"),
            FAKE_ROLE_USERS.quality_reviewer,
        )
    )
    return outcome.result


def test_result_with_each_finding_in_one_list_is_kept() -> None:
    result = start(["R1-1", "R1-2"], fact_check([SETTLED], [STILL_OPEN]))

    # TR-1.
    assert [s.finding_id for s in result.settled] == ["R1-1"]
    assert [o.finding_id for o in result.still_open] == ["R1-2"]


@pytest.mark.parametrize(
    ("settled", "still_open", "reason"),
    [
        ([SETTLED], [], r"It left out R1-2\."),
        ([SETTLED], [STILL_OPEN, {**STILL_OPEN, "finding_id": "R1-1"}], "R1-1 more"),
        ([SETTLED, {**SETTLED, "finding_id": "R1-2"}], [STILL_OPEN], "R1-2 more"),
        ([SETTLED], [STILL_OPEN, {**STILL_OPEN, "finding_id": "R1-9"}], "R1-9, which"),
    ],
)
def test_result_that_doesnt_fit_the_findings_given_aborts_the_job(
    settled: list[JsonValue], still_open: list[JsonValue], reason: str
) -> None:
    # TR-30.
    with pytest.raises(RoleFailedError, match=reason):
        start(["R1-1", "R1-2"], fact_check(settled, still_open))


def test_fact_checker_that_stopped_aborts_the_job() -> None:
    stopped = {**fact_check([], []), "reason": "The issue tool failed."}

    # TR-31.
    with pytest.raises(RoleFailedError, match="The issue tool failed"):
        start(["R1-1"], {**stopped, "status": "stopped"})


@pytest.mark.parametrize(
    "mark", ["important", "pre_existing", "nit", "to_check", "dropped"]
)
def test_settled_finding_takes_each_mark(mark: str) -> None:
    result = FactCheckerResult.model_validate(
        fact_check([{**SETTLED, "mark": mark}], [])
    )

    # FR-111.
    assert result.settled[0].mark == mark


def test_web_fetch_is_refused_on_each_host_that_serves_prs_and_commits() -> None:
    definition = fact_checker(["R1-1"], fake_issue_tool(()))

    options = role_options(definition, Path("/work/check"), session_id=None)

    # TR-601-1: not the project's PRs and commits through GitHub's API, nor a PR's
    # patch. A `domain:` rule matches only the host it names.
    assert "WebFetch(domain:api.github.com)" in options.disallowed_tools
    # TR-601-1: nor through www.github.com.
    assert "WebFetch(domain:www.github.com)" in options.disallowed_tools
    assert (
        "WebFetch(domain:patch-diff.githubusercontent.com)" in options.disallowed_tools
    )


def test_fact_checker_has_no_tool_that_reads_prs() -> None:
    definition = fact_checker(["R1-1"], fake_issue_tool(()))

    options = role_options(definition, Path("/work/check"), session_id=None)

    # TR-601-1: the fact checker gets the issue tool, and not the PR tool.
    assert [t.name for t in definition.workflow_tools] == [ISSUE_TOOL]
    assert fake_pull_request_tool(()).permission_rule not in options.allowed_tools


@pytest.mark.parametrize("field", ["settled", "still_open"])
def test_result_needs_each_list_even_when_its_empty(field: str) -> None:
    result = fact_check([], [])
    del result[field]

    # CS-8.
    with pytest.raises(ValidationError, match=field):
        FactCheckerResult.model_validate(result)
