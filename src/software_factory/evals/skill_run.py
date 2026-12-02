"""Doing an eval case's skill runs, and grading each one (TR-42)."""

import asyncio
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    TextBlock,
    ToolUseBlock,
)

from software_factory.evals.graders import read_skill_grader
from software_factory.evals.repo import place_files
from software_factory.evals.skill_grading import (
    GradedSkillRun,
    SkillRunOutcome,
    ToolCall,
    grade_skill_run,
)
from software_factory.evals.summary import (
    SkillCaseRecord,
    SkillRunRecord,
    skill_case_record,
)
from software_factory.role_users import remove_as, run_as, share_folder
from software_factory.roles.definition import FACTORY_PLUGIN, ROLE_ENVIRONMENT
from software_factory.roles.run import (
    Streamed,
    as_role_user,
    error_text,
    kept_transcript,
)
from software_factory.roles.transcripts import TranscriptStore

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from claude_agent_sdk import Message

    from software_factory.evals.case import EvalCase, SkillRuns
    from software_factory.evals.eval_run import EvalServices
    from software_factory.evals.graders import SkillGrader
    from software_factory.role_users import RoleUser

# In `evals/`, the folder that holds the eval cases' folder. The eval adds it to the
# graders of each skill run that isn't an ablation run, so every eval case checks that
# the session loaded the factory standards from one file. An ablation run has no
# factory plugin, so its session can't load them.
LOADS_STANDARDS_GRADER = "loads-standards-grader.md"

SKILL_RUN_TRANSCRIPTS = "skill-runs"
ABLATION_RUN_TRANSCRIPTS = "ablation-runs"

# A role's environment, apart from the setting that takes Claude Code's own agents
# away, since a person's session has them.
SKILL_RUN_ENVIRONMENT = {
    name: ROLE_ENVIRONMENT[name]
    for name in (
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY",
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
    )
}


async def run_skill_case(
    case: EvalCase, services: EvalServices, *, ablation: bool
) -> SkillCaseRecord:
    """Does the eval case's skill runs, and as many ablation runs when `ablation` is
    true, and grades each one."""
    skill = case.skill
    if skill is None:
        message = f"The eval case {case.name} has no skill runs."
        raise ValueError(message)
    loads_standards = read_skill_grader(case.folder.parents[1] / LOADS_STANDARDS_GRADER)
    kinds = [False, True] if ablation else [False]
    skill_runs = [
        await run_skill_once(
            SkillRun(
                case=case,
                skill=skill,
                number=number,
                ablation=kind,
                graders=skill.graders if kind else (loads_standards, *skill.graders),
            ),
            services,
        )
        for kind in kinds
        for number in range(1, skill.runs + 1)
    ]
    return skill_case_record(case.name, skill_runs)


@dataclass(frozen=True)
class SkillRun:
    """One skill run, or ablation run, of an eval case."""

    case: EvalCase
    skill: SkillRuns
    # Counts from 1 among the eval case's runs of the same kind.
    number: int
    ablation: bool
    graders: tuple[SkillGrader, ...]

    def transcripts(self, services: EvalServices) -> Path:
        """The skill run's own folder of transcripts."""
        kind = ABLATION_RUN_TRANSCRIPTS if self.ablation else SKILL_RUN_TRANSCRIPTS
        return services.transcripts / kind / self.case.folder.name / str(self.number)


async def run_skill_once(run: SkillRun, services: EvalServices) -> SkillRunRecord:
    """Does the skill run in a new repo, since its session may change the repo, and
    grades it when its session doesn't fail."""
    # Meets TD-56.
    user = services.role_users.implementer
    async with skill_run_repo(run.case, user) as repo:
        session = await run_session(run, services, repo)
        graded = (
            GradedSkillRun(graders=[], files={}, judge_cost_usd=0.0)
            if session.error is not None
            else await grade_skill_run(
                services.judge_query, run.graders, session.outcome(repo)
            )
        )
    result_message = session.streamed.result_message
    return SkillRunRecord(
        passed=session.error is None and graded.passed,
        ablation=run.ablation,
        session_cost_usd=None
        if result_message is None
        else result_message.total_cost_usd,
        session_turns=None if result_message is None else result_message.num_turns,
        session_duration_ms=None
        if result_message is None
        else result_message.duration_ms,
        judge_cost_usd=graded.judge_cost_usd,
        session_error=session.error,
        last_message=session.last_message,
        files=graded.files,
        graders=graded.graders,
    )


@asynccontextmanager
async def skill_run_repo(case: EvalCase, user: RoleUser) -> AsyncIterator[Path]:
    """The eval case's repo, built by the role's user `user` in a new folder that user
    owns, and removed when the block ends.

    The workflow's user reads the files the session leaves in it through the role's
    group.
    """
    folder = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="skill-run-"))
    try:
        # The role's user makes the repo's folder in this one, and other users can't
        # reach it.
        await asyncio.to_thread(share_folder, folder, user, 0o770)
        repo = folder / "repo"
        await run_as(user, "mkdir", "--mode=750", "--", str(repo))
        # As the role's user, since git refuses to work in a repo another user owns,
        # and the session runs git as that user.
        await place_files(case, repo, user)
        yield repo
    finally:
        await remove_as(user, folder)


def skill_run_options(
    skill: SkillRuns, repo: Path, *, ablation: bool
) -> ClaudeAgentOptions:
    """The options a skill run's session starts with, as a person's session in the eval
    case's repo starts."""
    return ClaudeAgentOptions(
        model=skill.model,
        max_turns=skill.max_turns,
        system_prompt={"type": "preset", "preset": "claude_code"},
        tools={"type": "preset", "preset": "claude_code"},
        # Nobody is there to answer a permission prompt.
        permission_mode="bypassPermissions",
        # Meets TR-44.
        setting_sources=["project"],
        # Meets TR-43.
        plugins=[] if ablation else [{"type": "local", "path": str(FACTORY_PLUGIN)}],
        env=SKILL_RUN_ENVIRONMENT,
        cwd=repo,
    )


@dataclass
class Session:
    """What a skill run's session sent, read to its end."""

    streamed: Streamed = field(default_factory=Streamed)
    assistant_messages: list[AssistantMessage] = field(default_factory=list)
    # Why the session failed, or None when it ended with success.
    error: str | None = None

    async def read(self, messages: AsyncIterator[Message]) -> None:
        await self.streamed.read(self.kept_assistant_messages(messages))

    async def kept_assistant_messages(
        self, messages: AsyncIterator[Message]
    ) -> AsyncIterator[Message]:
        async for message in messages:
            if isinstance(message, AssistantMessage):
                self.assistant_messages.append(message)
            yield message

    @property
    def tool_calls(self) -> tuple[ToolCall, ...]:
        """Each tool call of the session, its agents' calls included."""
        return tuple(
            ToolCall(block.name, block.input)
            for message in self.assistant_messages
            for block in message.content
            if isinstance(block, ToolUseBlock)
        )

    @property
    def last_message(self) -> str | None:
        """The text of the session's own last message that has text, or None when it
        sent none."""
        for message in reversed(self.assistant_messages):
            if message.parent_tool_use_id is not None:
                continue
            texts = [b.text for b in message.content if isinstance(b, TextBlock)]
            if texts:
                return "\n\n".join(texts)
        return None

    def outcome(self, repo: Path) -> SkillRunOutcome:
        return SkillRunOutcome(
            tool_calls=self.tool_calls, last_message=self.last_message, repo=repo
        )


async def run_session(run: SkillRun, services: EvalServices, repo: Path) -> Session:
    """Starts the skill run's session in `repo`, as the implementer's user, with its
    transcript in the skill run's own folder, and reads it to its end."""
    user = services.role_users.implementer
    transcripts = run.transcripts(services)
    await asyncio.to_thread(transcripts.mkdir, mode=0o700, parents=True, exist_ok=True)
    store = TranscriptStore(transcripts)
    options = skill_run_options(run.skill, repo, ablation=run.ablation)
    session = Session()
    await session.read(
        services.session_query(
            prompt=run.skill.prompt, options=as_role_user(options, user, store)
        )
    )
    errors = [
        error
        for error in (
            session_error(session.streamed, options),
            await kept_transcript(store, user, session.streamed.mirror_errors),
        )
        if error is not None
    ]
    session.error = " ".join(str(e) for e in errors) or None
    return session


def session_error(streamed: Streamed, options: ClaudeAgentOptions) -> str | None:
    """Why the session failed, or None when it ended with success."""
    result_message = streamed.result_message
    sdk_error = streamed.sdk_error
    # When a session ends with an error result, such as at its max_turns, the SDK
    # hands over the result message and then raises. The result message says more
    # than the error does.
    if sdk_error is not None and (
        result_message is None or not result_message.is_error
    ):
        return f"The session stopped with an error: {sdk_error}"
    if result_message is None:
        return "The session ended without a result."
    if result_message.subtype == "error_max_turns":
        return f"The session reached its max_turns of {options.max_turns} turns."
    if result_message.is_error or result_message.subtype != "success":
        return f"The session stopped with an error: {error_text(result_message)}"
    return None
