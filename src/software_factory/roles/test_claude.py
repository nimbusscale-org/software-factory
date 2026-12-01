"""The tests that call Claude (CS-4). Run them in an SFE with
`bash tools/test-in-sfe.sh`, which runs every test that calls Claude.

They check what the fake Agent SDK takes for granted, on Haiku to keep them cheap.
"""

import asyncio
import json
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pytest
from claude_agent_sdk import query

from software_factory.role_users import SFE_ROLE_USERS
from software_factory.roles.definition import ResultModel, RoleDefinition
from software_factory.roles.explore import EXPLORE, EXPLORE_AGENT
from software_factory.roles.run import RoleRunner
from software_factory.roles.transcripts import TRANSCRIPTS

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


class FoundWord(ResultModel):
    code_word: str


# Not the role's model, so the agent's transcript shows which model it ran on. The full
# ID, since the transcript names the model by it, not by its alias.
AGENT_MODEL = "claude-haiku-4-5-20251001"

EXPLORING_ROLE = RoleDefinition(
    name="exploring test role",
    model="claude-haiku-5-5",
    effort="low",
    prompt="You are a test role. Follow the steps you're given exactly.",
    tools=("Read", "Glob", "Grep", "Agent"),
    allowed_rules=("Read", "Glob", "Grep", f"Agent({EXPLORE})"),
    turn_cap=5,
    result_model=FoundWord,
    agents={EXPLORE: replace(EXPLORE_AGENT, model=AGENT_MODEL)},
)

EXPLORE_ASK = (
    f"Start one `{EXPLORE}` agent with the task: find the file in this repo that holds"
    " a code word, and say the code word. Don't search for it yourself. When the agent"
    " answers, hand back the code word it found."
)


def models_in(transcript: Path) -> set[str]:
    """The model of each of the agent's replies in a transcript file."""
    entries = [json.loads(line) for line in transcript.read_text().splitlines()]
    return {
        entry["message"]["model"]
        for entry in entries
        if entry.get("type") == "assistant"
    }


@pytest.mark.claude
def test_role_starts_an_explore_agent_and_gets_its_answer(shared: Path) -> None:
    repo = shared / "repo"
    (repo / "notes" / "deep").mkdir(parents=True)
    (repo / "notes" / "a.txt").write_text("Nothing here.\n")
    (repo / "notes" / "deep" / "word.md").write_text("The code word is HERON.\n")
    for path in [repo, *repo.rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o644)
    runner = RoleRunner(query)

    outcome = asyncio.run(
        runner.start(EXPLORING_ROLE, EXPLORE_ASK, repo, SFE_ROLE_USERS.implementer)
    )

    # TD-35: the role gets what the explore agent found.
    assert outcome.result == FoundWord(code_word="HERON")
    # FR-40: the agent's transcript is in the run folder, next to the role's.
    transcripts = list(
        TRANSCRIPTS.glob(f"*/{outcome.session_id}/subagents/agent-*.jsonl")
    )
    assert transcripts
    # AD-19: the agent runs on the model its definition gives it, not the role's.
    assert {model for path in transcripts for model in models_in(path)} == {AGENT_MODEL}
