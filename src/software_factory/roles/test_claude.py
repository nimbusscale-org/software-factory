"""The test that calls Claude (CS-4). Run it in an SFE with `bash tools/test-in-sfe.sh`,
which runs every test that calls Claude.

It checks what the fake Agent SDK takes for granted, on Haiku to keep it cheap.
"""

import asyncio
import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pytest
from claude_agent_sdk import query

from software_factory.role_users import SFE_ROLE_USERS
from software_factory.roles.definition import ResultModel, RoleDefinition
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import Iterator


class CodeWord(ResultModel):
    found_in: Literal["project", "parent folder"]
    code_word: str


# A list of a nested model, as the roles' results have, so the schema has $defs and
# $ref.
class CodeWords(ResultModel):
    code_words: list[CodeWord]


ROLE = RoleDefinition(
    name="test role",
    model="claude-haiku-5-5",
    effort="low",
    prompt="You are a test role. Answer from your context, without tools.",
    tools=("Read",),
    allowed_rules=("Read",),
    turn_cap=5,
    result_model=CodeWords,
)

ASK = (
    "List each code word your context gives, from each CLAUDE.md you were given,"
    " and say whether it came from the project or its parent folder."
)


@pytest.fixture
def shared() -> Iterator[Path]:
    """A folder the role's user can open.

    Outside pytest's own temporary folder, which only the workflow's user can open.
    """
    folder = Path(tempfile.mkdtemp(prefix="claude-test-"))
    folder.chmod(0o755)
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


@pytest.mark.claude
def test_role_starts_and_resumes_with_a_result(shared: Path) -> None:
    (shared / "CLAUDE.md").write_text("The parent folder's code word is OTTER.\n")
    repo = shared / "repo"
    repo.mkdir()
    (repo / "CLAUDE.md").write_text("The project's code word is PELICAN.\n")
    runner = RoleRunner(query)

    async def start_and_resume() -> tuple[str, str]:
        started = await runner.start(ROLE, ASK, repo, SFE_ROLE_USERS.implementer)
        # AD-13: neither the project's CLAUDE.md nor its parent folder's.
        assert started.result == CodeWords(code_words=[])
        resumed = await runner.resume(
            started,
            ROLE,
            "Hand back the same answer again.",
            repo,
        )
        assert resumed.result == started.result
        return started.session_id, resumed.session_id

    started_session, resumed_session = asyncio.run(start_and_resume())

    assert resumed_session == started_session
