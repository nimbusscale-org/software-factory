import asyncio
import json
from contextlib import suppress
from typing import TYPE_CHECKING

from software_factory.fake_role_users import fake_role_users
from software_factory.roles.agent_list import AgentListEntry, recorded_entries
from software_factory.roles.fake_agent_sdk import FakeQuery, RawMessage, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.role_result import RoleFailedError
from software_factory.roles.run import RoleRunner
from software_factory.roles.test_carry_on import DONE, JOB_MESSAGE, PROJECT_KEY, SESSION
from software_factory.roles.test_run_replies import reply

if TYPE_CHECKING:
    from pathlib import Path


def reply_using(message_id: str, context: int) -> RawMessage:
    sent = reply(message_id)
    message = sent["message"]
    assert isinstance(message, dict)
    message["usage"] = {
        "input_tokens": 10,
        "cache_read_input_tokens": context - 10,
        "cache_creation_input_tokens": 0,
    }
    return sent


def done(context: int) -> list[RawMessage]:
    result = result_message(structured_output=DONE, session_id=SESSION)
    return [reply_using("msg_9", context), result]


def starts_listed(agent_list: Path) -> list[tuple[bool, str, int | None, bool]]:
    """Each line's `resumed`, `ended` and `context_used`, and whether it has the
    context budget."""
    return [
        (each.resumed, each.ended, each.context_used, each.context_budget is not None)
        for each in recorded_entries(agent_list)
    ]


def carry_on(tmp_path: Path, starts: list[AgentListEntry], context: int) -> None:
    """Carries on the implementer's session in a new SFE, whose runner knows
    `starts`."""
    runner = RoleRunner(
        FakeQuery([done(context)]),
        agent_list=tmp_path / "agents.jsonl",
        transcripts=tmp_path / "transcripts",
    )
    runner.starts.extend(starts)
    user = fake_role_users(tmp_path / "homes").implementer
    asyncio.run(runner.carry_on(IMPLEMENTER, JOB_MESSAGE, tmp_path, user, SESSION))


def test_first_start_a_machine_stop_cut_off_is_listed_from_its_transcript(
    tmp_path: Path,
) -> None:
    subagents = {**reply_using("msg_2", 9_000), "isSidechain": True}
    lines = [reply_using("msg_1", 4_000), subagents, reply_using("msg_3", 3_000)]
    transcript = tmp_path / "transcripts" / PROJECT_KEY / f"{SESSION}.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text("".join(json.dumps(line) + "\n" for line in lines))
    agent_list = tmp_path / "agents.jsonl"

    carry_on(tmp_path, [], 5_000)
    # A second machine stop, after the first start is in the list.
    carry_on(tmp_path, recorded_entries(agent_list), 6_000)

    # FR-46, FR-806-2, FR-806-3.
    assert starts_listed(agent_list) == [
        (False, "cut_off", 4_000, True),
        (True, "success", 5_000, False),
        (True, "success", 6_000, False),
    ]


def test_only_one_start_is_the_implementers_first(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    failed = [result_message(is_error=True, result="API Error: 500")]
    # A resumed run starts the implementer again when its transcript was lost.
    turns = [done(3_000), done(4_000)]
    for starts_before in ([], [failed]):
        agent_list.unlink(missing_ok=True)
        runner = RoleRunner(FakeQuery([*starts_before, *turns]), agent_list)
        user = fake_role_users(tmp_path / "homes").implementer
        for _ in range(len(starts_before) + len(turns)):
            started = runner.start(IMPLEMENTER, JOB_MESSAGE, tmp_path, user)
            with suppress(RoleFailedError):
                asyncio.run(started)

        # FR-806-3, FR-806-7.
        assert starts_listed(agent_list) == [
            *((False, "success", None, False) for _ in starts_before),
            (False, "success", 3_000, True),
            (False, "success", 4_000, False),
        ]
