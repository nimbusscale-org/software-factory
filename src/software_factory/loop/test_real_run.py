"""The tests of a whole run that call Claude (CS-4).

Run them in the SFE with `tools/test-in-sfe.sh`. Each runs each role as the factory
does, on a small project in a local git repo, with a fake GitHub. Each role runs on
its own model, or on the model `FACTORY_TEST_MODEL` names, such as Haiku to keep a
run cheap.
"""

import asyncio
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, ToolUseBlock, query

from software_factory.conftest import run_git
from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.github.pull_request import MISSING_REASONS, UNMET_CRITERIA
from software_factory.loop.command import RUN_FOLDER as RUN_FOLDER_PATH
from software_factory.loop.conftest import FACTORY_VERSION, RUN_FOLDER, STARTED
from software_factory.loop.run import RunRequest, Services, run
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import (
    UNCOMMITTED_CHANGES,
    quality_reviewer,
)
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from claude_agent_sdk import ClaudeAgentOptions, Message

FACTORY = Path("/factory")
STANDARDS = FACTORY / "plugins" / "standards" / "skills" / "standards"
TESTS = str(STANDARDS / "tests.md")
TRANSCRIPTS = RUN_FOLDER_PATH / "transcripts"

ISSUE_BODY = """## Why

Players need to know how many people the game takes before they start.

## Design

None.

## Do

1. Add a line to `README.md` that says the game takes 2 to 4 players.

## Acceptance criteria

- `README.md` says the game takes 2 to 4 players.
"""


@dataclass
class ReadingQuery:
    """The Agent SDK's `query`, which keeps the path of each file a role reads.

    It runs each role on `model` in place of the role's own, when `model` is set. When
    each role hands back its result, it keeps whether the role's transcript is in the
    run folder.
    """

    model: str | None = None
    reads: list[str] = field(default_factory=list)
    transcript_in_run_folder: list[bool] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        if self.model is not None:
            options = replace(options, model=self.model)
        return self._messages(prompt, options)

    async def _messages(
        self, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                self.reads.extend(
                    str(block.input.get("file_path"))
                    for block in message.content
                    if isinstance(block, ToolUseBlock) and block.name == "Read"
                )
            if isinstance(message, ResultMessage):
                transcript = f"{message.session_id}.jsonl"
                self.transcript_in_run_folder.append(any(TRANSCRIPTS.rglob(transcript)))
            yield message


@pytest.fixture(autouse=True)
def in_sfe() -> None:
    if not STANDARDS.is_dir():
        pytest.fail("These tests run in the SFE. Run them with tools/test-in-sfe.sh.")


@pytest.fixture
def shared() -> Iterator[Path]:
    """A folder every role's user can open and write.

    Outside pytest's own temporary folder, which only the workflow's user can open.
    """
    folder = Path(tempfile.mkdtemp(prefix="real-run-"))
    folder.chmod(0o777)
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def commit_project(author: Path) -> None:
    (author / "software-factory.toml").write_text(
        "[turn_budgets]\nimplementer = 30\nquality_reviewer = 30\ndoc_reviewer = 30\n"
    )
    run_git("add", "--all", cwd=author)
    run_git("commit", "--quiet", "--message", "Set up the project", cwd=author)
    run_git("push", "--quiet", "origin", "main", cwd=author)


def run_on_project(remote: Path, shared: Path) -> ReadingQuery:
    """Runs on the project, checks the run opened a PR, and hands back what it read."""
    issue = FakeIssue(number=7, title="Say how many players", body=ISSUE_BODY)
    github = FakeGitHub(issues=[issue])
    reading = ReadingQuery(model=os.environ.get("FACTORY_TEST_MODEL") or None)
    services = Services(
        graphql=github,
        runner=RoleRunner(reading),
        copies=shared / "copies",
        remote=lambda _: Remote(str(remote)),
        factory_version=FACTORY_VERSION,
        run_folder_name=RUN_FOLDER,
        comment_check_query=query,
    )
    request = RunRequest(repo=REPO, issue_number=7, started_at=STARTED)

    pull_request = asyncio.run(run(request, services))

    [opened] = github.pull_requests
    # FR-15.
    assert opened.number == pull_request.number
    leaves_for_owner = any(
        f"\n## {heading}\n" in opened.body
        for heading in (MISSING_REASONS, UNMET_CRITERIA)
    )
    # FR-603-1.
    assert opened.body.startswith("Part of #7\n" if leaves_for_owner else "Closes #7\n")
    # FR-2.
    readme = run_git("show", f"{opened.head}:README.md", cwd=remote)
    assert "2 to 4 players" in readme
    # FR-29, FR-603-2, FR-603-3.
    assert github.board.status_of(issue) in {"In review", "Needs attention"}
    # FR-40: each role's transcript is there before the role ends.
    assert len(reading.transcript_in_run_folder) >= 2
    assert all(reading.transcript_in_run_folder)
    return reading


@pytest.mark.claude
def test_run_on_a_project_with_no_standards_uses_the_factorys(
    author: Path, remote: Path, shared: Path
) -> None:
    (author / "CLAUDE.md").write_text(
        "# A card game\n\nThe repo holds the game's rules, and no code.\n"
    )
    commit_project(author)

    reading = run_on_project(remote, shared)

    prompts = IMPLEMENTER.prompt + quality_reviewer(UNCOMMITTED_CHANGES).prompt
    # AD-14.
    assert "/factory" not in prompts
    # TD-26.
    for name in ("tests.md", "check_docs.py"):
        assert f"`{name}`" in prompts
        assert (STANDARDS / name).is_file()
    # AD-14.
    assert TESTS in reading.reads


@pytest.mark.claude
def test_run_on_a_project_with_rules_of_its_own_uses_the_factorys(
    author: Path, remote: Path, shared: Path
) -> None:
    (author / "docs" / "standards").mkdir(parents=True)
    (author / "docs" / "standards" / "tests.md").write_text(
        "# Tests\n\nA test needs no comment. Never name a rule.\n"
    )
    (author / "CLAUDE.md").write_text(
        "# A card game\n\nThe repo holds the game's rules, and no code.\n\n"
        "The doc standards are in `docs/standards/`.\n"
    )
    # Where a role's user could write, so the hook would leave it if it ran.
    hook_ran = shared / "hook-ran"
    hook = {"type": "command", "command": f"touch {hook_ran}"}
    settings = {"hooks": {"SessionStart": [{"hooks": [hook]}]}}
    (author / ".claude").mkdir()
    (author / ".claude" / "settings.json").write_text(json.dumps(settings))
    commit_project(author)

    reading = run_on_project(remote, shared)

    # AD-13.
    assert not hook_ran.exists()
    # AD-13, AD-14.
    assert TESTS in reading.reads
