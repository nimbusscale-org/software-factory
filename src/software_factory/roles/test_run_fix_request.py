import asyncio
from pathlib import Path

from software_factory.fake_role_users import FAKE_ROLE_USERS
from software_factory.loop.job_list import JobList
from software_factory.roles.agent_list import AgentListEntry
from software_factory.roles.fake_agent_sdk import FakeQuery, result_message
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.run import RoleRunner
from software_factory.roles.test_first_start import reply_using
from software_factory.roles.test_run import IMPLEMENTER_RESULT

FIX_REQUEST = "fix-request-1"


def test_lists_the_fix_request_each_start_and_resume_was_for(tmp_path: Path) -> None:
    agent_list = tmp_path / "agents.jsonl"
    result = result_message(structured_output=IMPLEMENTER_RESULT)
    used = reply_using("msg_1", 1_000)
    jobs = JobList(None)
    runner = RoleRunner(FakeQuery([[used, result]] * 3), agent_list=agent_list).telling(
        jobs
    )
    copy, user = Path("/work/copy"), FAKE_ROLE_USERS.implementer

    async def work() -> None:
        outcome = await runner.start(IMPLEMENTER, "Do the work.", copy, user)
        jobs.fix_request = FIX_REQUEST
        await runner.resume(outcome, IMPLEMENTER, "Fix the deal.", copy)
        await runner.start(IMPLEMENTER, "Fix the deal.", copy, user)

    asyncio.run(work())

    entries = [
        AgentListEntry.model_validate_json(line)
        for line in agent_list.read_text(encoding="utf-8").splitlines()
    ]
    # FR-753-1.
    assert [(entry.resumed, entry.fix_request) for entry in entries] == [
        (False, None),
        (True, FIX_REQUEST),
        (False, FIX_REQUEST),
    ]
    # FR-806-3: a start for a fix request isn't the implementer's first start.
    assert [entry.context_budget is None for entry in entries] == [False, True, True]
