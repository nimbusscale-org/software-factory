import asyncio
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import ClaudeAgentOptions, Message, query

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.roles.agent_list import AgentListEntry, ModelUse
from software_factory.roles.definition import ResultModel, RoleDefinition
from software_factory.roles.doc_reviewer import doc_reviewer
from software_factory.roles.fake_agent_sdk import (
    FakeQuery,
    RawMessage,
    ReplayTransport,
    result_message,
    saved_response,
)
from software_factory.roles.implementer import IMPLEMENTER, ImplementerResult
from software_factory.roles.quality_reviewer import (
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import (
    RoleOutcome,
    RoleRunner,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from pydantic import JsonValue

WORKING_COPY = Path("/work/copy")
USER = FAKE_ROLE_USERS.implementer

IMPLEMENTER_RESULT: dict[str, JsonValue] = {
    "status": "done",
    "reason": "`make check` passed.",
    "summary": "Adds the trip length check.",
    "declined": [],
    "disagreements": [],
    "decisions": [],
    "missing_reasons": [],
    "wrong_acceptance_tests": [],
    "unmet_criteria": [],
    "protected_files": [],
    "how_fixed": "",
    "commit_message": "Check the trip length",
}


def start[ResultT: ResultModel](
    definition: RoleDefinition[ResultT], messages: list[RawMessage]
) -> RoleOutcome[ResultT]:
    runner = RoleRunner(FakeQuery([messages]))
    return asyncio.run(runner.start(definition, "Do the work.", WORKING_COPY, USER))


def test_hands_back_the_result_and_session() -> None:
    outcome = start(
        IMPLEMENTER,
        [result_message(structured_output=IMPLEMENTER_RESULT, session_id="s-1")],
    )

    # TR-1.
    assert outcome.result == ImplementerResult.model_validate(IMPLEMENTER_RESULT)
    # TD-3.
    assert outcome.session_id == "s-1"


def test_success_without_structured_output_aborts_the_job() -> None:
    # TR-30.
    with pytest.raises(RoleFailedError, match="without handing back a result"):
        start(IMPLEMENTER, saved_response("success_without_structured_output"))


def test_turn_cap_reached_aborts_the_job() -> None:
    # FR-81.
    with pytest.raises(RoleFailedError, match="reached its turn cap of 150 turns"):
        start(IMPLEMENTER, saved_response("turn_cap_reached"))


def test_result_that_doesnt_fit_its_schema_aborts_the_job() -> None:
    result: JsonValue = {**IMPLEMENTER_RESULT, "declined": [{"finding_id": "R1-1"}]}

    # TR-30.
    with pytest.raises(RoleFailedError, match="doesn't fit its result schema"):
        start(IMPLEMENTER, [result_message(structured_output=result)])


def test_result_with_a_field_the_schema_lacks_aborts_the_job() -> None:
    result: JsonValue = {**IMPLEMENTER_RESULT, "notes": "extra"}

    # TR-30.
    with pytest.raises(RoleFailedError, match="doesn't fit its result schema"):
        start(IMPLEMENTER, [result_message(structured_output=result)])


def test_error_result_aborts_the_job() -> None:
    error = result_message(
        subtype="error_during_execution", is_error=True, errors=["API error"]
    )

    # TR-30.
    with pytest.raises(RoleFailedError, match="stopped with an error: API error"):
        start(IMPLEMENTER, [error])


def test_no_result_message_aborts_the_job() -> None:
    # TR-30.
    with pytest.raises(RoleFailedError, match="ended without a result"):
        start(IMPLEMENTER, [])


def test_quality_reviewer_that_stopped_aborts_the_job() -> None:
    stopped: JsonValue = {
        "status": "stopped",
        "reason": "git diff printed: not a git repository.",
        "findings": [],
        "dropped": [],
    }

    # TR-31.
    with pytest.raises(RoleFailedError, match="not a git repository"):
        start(
            quality_reviewer(UNCOMMITTED_CHANGES),
            [result_message(structured_output=stopped)],
        )


def test_start_uses_a_new_session_and_resume_the_same_one() -> None:
    fake = FakeQuery(
        [
            [result_message(structured_output=IMPLEMENTER_RESULT, session_id="s-1")],
            [result_message(structured_output=IMPLEMENTER_RESULT, session_id="s-1")],
        ]
    )
    runner = RoleRunner(fake)

    async def start_and_resume() -> None:
        outcome = await runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER)
        await runner.resume(outcome, IMPLEMENTER, "Findings: F1.", WORKING_COPY)

    asyncio.run(start_and_resume())

    # TD-3.
    assert [options.resume for options in fake.options] == [None, "s-1"]


def listed(agent_list: Path) -> list[AgentListEntry]:
    lines = agent_list.read_text(encoding="utf-8").splitlines()
    return [AgentListEntry.model_validate_json(line) for line in lines]


def test_lists_each_start_and_resume_in_order(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    fake = FakeQuery(
        [
            [result_message(structured_output=IMPLEMENTER_RESULT, session_id="s-1")],
            [
                result_message(
                    structured_output=IMPLEMENTER_RESULT,
                    session_id="s-1",
                    num_turns=4,
                    total_cost_usd=0.25,
                )
            ],
        ]
    )
    runner = RoleRunner(fake, agent_list=agent_list)

    async def start_and_resume() -> None:
        outcome = await runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER)
        await runner.resume(outcome, IMPLEMENTER, "Findings: F1.", WORKING_COPY)

    asyncio.run(start_and_resume())

    started, resumed = listed(agent_list)
    # FR-46.
    assert (started.agent, started.resumed) == ("implementer", False)
    assert (resumed.agent, resumed.resumed) == ("implementer", True)
    assert resumed.session_id == "s-1"
    assert (resumed.ended, resumed.error) == ("success", None)
    assert (resumed.turns, resumed.cost_usd) == (4, 0.25)
    assert resumed.result == IMPLEMENTER_RESULT


def test_lists_a_role_whose_job_aborts(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    runner = RoleRunner(
        FakeQuery([saved_response("turn_cap_reached"), []]), agent_list=agent_list
    )

    with pytest.raises(RoleFailedError):
        asyncio.run(runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER))
    with pytest.raises(RoleFailedError):
        asyncio.run(runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER))

    at_turn_cap, no_result = listed(agent_list)
    # FR-46.
    assert at_turn_cap.ended == "error_max_turns"
    assert at_turn_cap.session_id is not None
    assert at_turn_cap.replies == 2
    assert (no_result.ended, no_result.session_id) == ("no_result", None)


def test_lists_the_tokens_and_cost_of_each_model(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    runner = RoleRunner(
        FakeQuery([saved_response("turn_cap_reached")]), agent_list=agent_list
    )

    with pytest.raises(RoleFailedError):
        asyncio.run(runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER))

    (entry,) = listed(agent_list)
    # FR-46.
    assert entry.models == {
        "claude-haiku-5-5": ModelUse(
            input_tokens=1206,
            output_tokens=165,
            cache_read_input_tokens=15874,
            cache_creation_input_tokens=4834,
            web_search_requests=0,
            cost_usd=0.00132864,
        )
    }


def test_lists_no_models_when_the_model_usage_doesnt_fit(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    usage_without_tokens: JsonValue = {"claude-opus-5-6": {"costUSD": 0.5}}
    fake = FakeQuery(
        [
            [
                result_message(
                    structured_output=IMPLEMENTER_RESULT,
                    modelUsage=usage_without_tokens,
                )
            ]
        ]
    )
    runner = RoleRunner(fake, agent_list=agent_list)

    asyncio.run(runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER))

    (entry,) = listed(agent_list)
    # TR-14.
    assert entry.models is None
    assert entry.ended == "success"


def test_reads_a_line_written_without_models() -> None:
    line = (
        '{"agent": "implementer", "resumed": false, "session_id": "s-1",'
        ' "ended": "success", "error": null, "turns": 2, "cost_usd": 0.5,'
        ' "duration_ms": 1000, "result": null}'
    )

    entry = AgentListEntry.model_validate_json(line)

    # Bug: a run folder's list written before it held `models` couldn't be read back.
    assert entry.models is None


def test_gives_the_role_150_percent_of_its_turn_budget_each_time() -> None:
    implementer = replace(IMPLEMENTER, turn_budget=7)
    fake = FakeQuery(
        [
            [result_message(structured_output=IMPLEMENTER_RESULT)],
            [result_message(structured_output=IMPLEMENTER_RESULT)],
        ]
    )
    runner = RoleRunner(fake)

    async def start_and_resume() -> None:
        outcome = await runner.start(implementer, "Do the work.", WORKING_COPY, USER)
        await runner.resume(outcome, implementer, "Findings: F1.", WORKING_COPY)

    asyncio.run(start_and_resume())

    # FR-528-1: 150% of 7, rounded down.
    assert [options.max_turns for options in fake.options] == [10, 10]


def test_gives_the_role_its_result_schema() -> None:
    fake = FakeQuery([[result_message(structured_output=IMPLEMENTER_RESULT)]])

    asyncio.run(RoleRunner(fake).start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER))

    # TR-1: the role is given the schema its result is checked against.
    assert fake.options[0].output_format == {
        "type": "json_schema",
        "schema": ImplementerResult.model_json_schema(),
    }


def test_api_failure_gives_the_text_claude_code_sent() -> None:
    failure = result_message(
        is_error=True, errors=[], result="API Error: 529 Overloaded"
    )

    # TR-30. Bug: an API failure comes as a success with is_error set, and the reason
    # read "success".
    with pytest.raises(RoleFailedError, match="API Error: 529 Overloaded"):
        start(IMPLEMENTER, [failure])


def test_sdk_error_after_a_success_result_aborts_the_job() -> None:
    def crashing_query(
        *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        success = result_message(structured_output=IMPLEMENTER_RESULT)
        transport = ReplayTransport([success], exit_code=2)
        return query(prompt=prompt, options=options, transport=transport)

    runner = RoleRunner(crashing_query)

    # TR-31: Claude Code failing after a good result still aborts the job.
    with pytest.raises(RoleFailedError, match="exit code 2"):
        asyncio.run(runner.start(IMPLEMENTER, "Do the work.", WORKING_COPY, USER))


@pytest.mark.parametrize(
    "definition",
    [
        IMPLEMENTER,
        quality_reviewer(UNCOMMITTED_CHANGES),
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False),
    ],
)
def test_role_loads_no_settings_and_gets_no_github_token(
    definition: RoleDefinition[ResultModel],
) -> None:
    fake = FakeQuery([[]])

    with pytest.raises(RoleFailedError):
        asyncio.run(
            RoleRunner(fake).start(definition, "Do the work.", WORKING_COPY, USER)
        )

    [options] = fake.options
    # AD-13.
    assert options.setting_sources == []
    # AD-7.
    assert options.env["GH_TOKEN"] == options.env["GITHUB_TOKEN"] == ""


@pytest.mark.parametrize(
    "definition",
    [
        IMPLEMENTER,
        quality_reviewer(UNCOMMITTED_CHANGES),
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False),
    ],
)
def test_role_gets_the_standards_plugin_and_only_its_skill(
    definition: RoleDefinition[ResultModel],
) -> None:
    fake = FakeQuery([[]])

    with pytest.raises(RoleFailedError):
        asyncio.run(
            RoleRunner(fake).start(definition, "Do the work.", WORKING_COPY, USER)
        )

    [options] = fake.options
    # AD-14, AD-432-1.
    assert options.plugins == [{"type": "local", "path": "/factory/plugins/standards"}]
    assert "Skill" in (options.tools or [])
    # AD-13.
    assert options.skills == ["software-factory-standards:standards"]
    skill_rules = [rule for rule in options.allowed_tools if rule.startswith("Skill")]
    assert skill_rules == ["Skill(software-factory-standards:standards)"]


@pytest.mark.parametrize(
    "definition",
    [
        IMPLEMENTER,
        quality_reviewer(UNCOMMITTED_CHANGES),
        doc_reviewer(UNCOMMITTED_CHANGES, has_parent_issue=False),
    ],
)
def test_role_gets_the_task_list_tools(
    definition: RoleDefinition[ResultModel],
) -> None:
    fake = FakeQuery([[]])

    with pytest.raises(RoleFailedError):
        asyncio.run(
            RoleRunner(fake).start(definition, "Do the work.", WORKING_COPY, USER)
        )

    [options] = fake.options
    task_list_tools = {"TaskCreate", "TaskUpdate", "TaskList", "TaskGet"}
    # TR-36: every role gets the task-list tools, in its tools and its allowed rules.
    assert task_list_tools <= set(options.tools or [])
    assert task_list_tools <= set(options.allowed_tools)
