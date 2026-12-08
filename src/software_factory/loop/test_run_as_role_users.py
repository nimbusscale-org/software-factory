"""A container test of a whole run with the role users.

It runs in an SFE built from the change, as the workflow's user, and skips unless
FACTORY_CONTAINER_TESTS is 1 (CS-540-1). It calls Claude: each role runs on the model
FACTORY_TEST_MODEL names, such as Haiku to keep it cheap, when that's set.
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
from claude_agent_sdk import ResultMessage, query

from software_factory.git.working_copy import Remote
from software_factory.github.fake_github import REPO, FakeGitHub, FakeIssue
from software_factory.loop.command import RUN_FOLDER as RUN_FOLDER_PATH
from software_factory.loop.conftest import (
    FACTORY_VERSION,
    RUN_FOLDER,
    STARTED,
    push_files,
)
from software_factory.loop.run import RunRequest, Services, run
from software_factory.roles.decision_reviewer import DECISION_REVIEWER
from software_factory.roles.doc_reviewer import DOC_REVIEWER
from software_factory.roles.fact_checker import FACT_CHECKER
from software_factory.roles.fake_agent_sdk import role_name
from software_factory.roles.fix_validator import FIX_VALIDATOR
from software_factory.roles.implementer import IMPLEMENTER
from software_factory.roles.quality_reviewer import QUALITY_REVIEWER
from software_factory.roles.run import RoleRunner

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from claude_agent_sdk import ClaudeAgentOptions, Message

pytestmark = pytest.mark.container

AS_ROLE = "/factory/tools/as-role.sh"
IMPLEMENTER_USER = "implementer"
QUALITY_REVIEWER_USER = "quality-reviewer"
DOC_REVIEWER_USER = "doc-reviewer"
FACT_CHECKER_USER = "fact-checker"
FIX_VALIDATOR_USER = "fix-validator"
DECISION_REVIEWER_USER = "decision-reviewer"
REVIEWER_USERS = {QUALITY_REVIEWER_USER, DOC_REVIEWER_USER}
ROLE_USERS = {
    IMPLEMENTER.name: IMPLEMENTER_USER,
    QUALITY_REVIEWER: QUALITY_REVIEWER_USER,
    DOC_REVIEWER: DOC_REVIEWER_USER,
    # The fact checker starts only when a reviewer reports a finding to check
    # (FR-601-1), which a reviewer on real Claude does in some runs and not others.
    FACT_CHECKER: FACT_CHECKER_USER,
    # The fix validator starts only when the round has an important finding
    # (FR-440-1), which a reviewer on real Claude reports in some runs and not others.
    FIX_VALIDATOR: FIX_VALIDATOR_USER,
    # The decision reviewer starts only when the implementer lists a decision or a
    # disagreement (FR-590-3), which an implementer on real Claude does in some runs
    # and not others.
    DECISION_REVIEWER: DECISION_REVIEWER_USER,
}
# The project setup writes the name of the user it ran as into this file.
SETUP_USER = ".setup-user"
MAKEFILE = (
    f"setup:\n\t@id --user --name > {SETUP_USER}\n\ncheck:\n\t@true\n\ntest:\n\t@true\n"
)

ISSUE_BODY = """## Why

Players need to know how many people the game takes before they start.

## Design

None.

## Do

1. Add a line to `README.md` that says the game takes 2 to 4 players.

## Acceptance criteria

- `README.md` says the game takes 2 to 4 players.
"""


@dataclass(frozen=True)
class RoleStart:
    """What each role's user could do with the copies when a role started."""

    role_user: str
    # The copy the role starts in.
    copy: Path
    can_write_copy: bool
    # None in the implementer's own start.
    implementer_can_write_copy: bool | None
    # None in the implementer's own start.
    can_read_working_copy: bool | None
    # None where no project setup ran in the copy.
    setup_user: str | None


async def can(role_user: str, test_flag: str, path: Path) -> bool:
    """Whether `test <test_flag> <path>` succeeds as the role's user."""
    bash = shutil.which("bash")
    assert bash is not None
    process = await asyncio.create_subprocess_exec(
        bash,
        *(AS_ROLE, role_user, "test", test_flag, str(path)),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    return await process.wait() == 0


def setup_user(copy: Path) -> str | None:
    written = copy / SETUP_USER
    return written.read_text().strip() if written.is_file() else None


@dataclass
class WatchingQuery:
    """The Agent SDK's `query`, which checks the copies each time a role starts, and
    keeps each session's ID and whether its transcript was in the run folder when it
    handed back its result."""

    model: str | None = None
    starts: list[RoleStart] = field(default_factory=list)
    sessions: list[str] = field(default_factory=list)
    transcript_in_run_folder: list[bool] = field(default_factory=list)
    working_copy: Path | None = None

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        if self.model is not None:
            options = replace(options, model=self.model)
        return self._messages(prompt, options)

    async def _messages(
        self, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        await self._check_copies(options)
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, ResultMessage):
                self.sessions.append(message.session_id)
                transcript = f"{message.session_id}.jsonl"
                found = any(RUN_FOLDER_PATH.rglob(transcript))
                self.transcript_in_run_folder.append(found)
            yield message

    async def _check_copies(self, options: ClaudeAgentOptions) -> None:
        # The role comes from its prompt, never from the user the run gives it, so a
        # role run as another role's user fails the checks below.
        role = role_name(options)
        assert role in ROLE_USERS, f"The {role} isn't meant to start in this run."
        role_user = ROLE_USERS[role]
        assert options.cwd is not None
        copy = Path(options.cwd)
        if role_user == IMPLEMENTER_USER:
            self.working_copy = self.working_copy or copy
            self.starts.append(
                RoleStart(
                    role_user=role_user,
                    copy=copy,
                    can_write_copy=await can(role_user, "-w", copy / "README.md"),
                    implementer_can_write_copy=None,
                    can_read_working_copy=None,
                    setup_user=setup_user(copy),
                )
            )
            return
        assert self.working_copy is not None
        self.starts.append(
            RoleStart(
                role_user=role_user,
                copy=copy,
                can_write_copy=await can(role_user, "-w", copy / "README.md"),
                implementer_can_write_copy=await can(
                    IMPLEMENTER_USER, "-w", copy / "README.md"
                ),
                can_read_working_copy=await can(
                    role_user, "-r", self.working_copy / "README.md"
                ),
                setup_user=setup_user(copy),
            )
        )


@pytest.fixture
def workflow_home() -> Iterator[Path]:
    """The run's copies folder.

    Outside pytest's own temporary folder, which only the workflow's user can open, so
    the role users can reach what the run makes in it.
    """
    home = Path(tempfile.mkdtemp(prefix="workflow-home-"))
    home.chmod(0o755)
    yield home
    shutil.rmtree(home, ignore_errors=True)


def test_each_role_reaches_only_its_own_copy(
    author: Path, remote: Path, workflow_home: Path
) -> None:
    push_files(
        author,
        {
            "Makefile": MAKEFILE,
            ".gitignore": f"{SETUP_USER}\n",
            "software-factory.toml": (
                "[turn_budgets]\nimplementer = 30\nquality_reviewer = 30\n"
                "doc_reviewer = 30\n"
            ),
        },
    )
    issue = FakeIssue(number=7, title="Say how many players", body=ISSUE_BODY)
    github = FakeGitHub(issues=[issue])
    watching = WatchingQuery(model=os.environ.get("FACTORY_TEST_MODEL") or None)
    services = Services(
        graphql=github,
        runner=RoleRunner(watching),
        copies=workflow_home,
        remote=lambda _: Remote(str(remote)),
        factory_version=FACTORY_VERSION,
        run_folder_name=RUN_FOLDER,
        comment_check_query=query,
    )
    request = RunRequest(repo=REPO, issue_number=7, started_at=STARTED)

    asyncio.run(run(request, services))

    # FR-15.
    assert len(github.pull_requests) == 1
    implementer_start = watching.starts[0]
    reviewer_starts = [
        start for start in watching.starts if start.role_user in REVIEWER_USERS
    ]
    [quality_reviewer_start] = [
        start for start in reviewer_starts if start.role_user == QUALITY_REVIEWER_USER
    ]
    # TR-22.
    assert implementer_start.role_user == IMPLEMENTER_USER
    assert implementer_start.can_write_copy
    # TR-22: the project setup in the working copy runs as the implementer's user
    # (TD-33).
    assert implementer_start.setup_user == IMPLEMENTER_USER
    # TR-21, TR-22: each reviewer can write only its own review copy, and can't read
    # the working copy, which holds the implementer's commit messages.
    assert {start.role_user for start in reviewer_starts} == REVIEWER_USERS
    for start in reviewer_starts:
        assert start.can_write_copy, start
        assert start.implementer_can_write_copy is False, start
        assert start.can_read_working_copy is False, start
    # TR-526-1: as the quality reviewer's user (TD-33).
    assert quality_reviewer_start.setup_user == QUALITY_REVIEWER_USER
    # FR-40: each role's transcript is there before the role ends.
    assert len(watching.transcript_in_run_folder) >= 3
    assert all(watching.transcript_in_run_folder)
    # FR-40, FR-91: the workflow's user writes each transcript, which is the owner's
    # user outside the SFE, and it holds its session's lines.
    for session in watching.sessions:
        [transcript] = RUN_FOLDER_PATH.rglob(f"{session}.jsonl")
        assert transcript.stat().st_uid == os.getuid(), transcript
        lines = [json.loads(line) for line in transcript.read_text().splitlines()]
        session_ids = {line["sessionId"] for line in lines if "sessionId" in line}
        assert session_ids == {session}, transcript
