"""The judges that decide whether a grader holds (TR-42)."""

import asyncio
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError, ResultMessage
from pydantic import ValidationError

from software_factory.evals.summary import GraderRecord, JudgeVerdict

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.evals.graders import RoleGrader
    from software_factory.roles.run import Query

# Meets TD-40.
JUDGE_MODEL = "claude-sonnet-5-5"
# Meets TD-43.
JUDGES_PER_GRADER = 3

JUDGE_INSTRUCTIONS = (
    "You judge one grader in an eval of an agent. The message holds the grader, a"
    " statement about the agent's result, in <grader> tags, and the agent's result, as"
    " JSON, in <result> tags. Decide from the result alone whether the statement is"
    " true of it. Your verdict is pass when the statement is true, and fail when it"
    " isn't. Give your reason in one or two sentences."
)


@dataclass(frozen=True)
class Judged:
    verdict: JudgeVerdict
    cost_usd: float


@dataclass(frozen=True)
class JudgedGrader:
    record: GraderRecord
    # What the grader's judges cost together.
    cost_usd: float


async def judge_grader(
    query: Query, grader: RoleGrader, result: JsonValue
) -> JudgedGrader:
    """Asks the judges whether the grader holds for the role's result."""
    judged = await asyncio.gather(
        *(ask_judge(query, grader, result) for _ in range(JUDGES_PER_GRADER))
    )
    verdicts = [j.verdict for j in judged]
    passes = sum(v.verdict == "pass" for v in verdicts)
    record = GraderRecord(
        file=grader.file,
        statement=grader.statement,
        judges=verdicts,
        # Meets TD-43.
        held=passes * 2 > len(verdicts),
    )
    return JudgedGrader(record=record, cost_usd=sum(j.cost_usd for j in judged))


def judge_prompt(grader: RoleGrader, result: JsonValue) -> str:
    """Meets TD-42."""
    return (
        f"<grader>\n{grader.statement}\n</grader>\n\n"
        f"<result>\n{json.dumps(result, indent=2)}\n</result>\n"
    )


def judge_options() -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=JUDGE_MODEL,
        thinking={"type": "disabled"},
        system_prompt=JUDGE_INSTRUCTIONS,
        # Meets TD-41. Claude Code adds the tool the judge hands back its verdict with.
        tools=[],
        # No settings file and no CLAUDE.md, so nothing but the prompt reaches the
        # judge.
        setting_sources=[],
        output_format={
            "type": "json_schema",
            "schema": JudgeVerdict.model_json_schema(),
        },
        # The role's result can hold an @path, which would otherwise make Claude Code
        # read that file into the prompt.
        verbatim_prompts=True,
        # Otherwise Claude Code puts its memory in the system prompt.
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
    )


async def ask_judge(query: Query, grader: RoleGrader, result: JsonValue) -> Judged:
    """One judge's verdict. A judge that hands back no verdict counts as a fail, with
    the reason it gave none."""
    result_message = None
    sdk_error = None
    try:
        async for message in query(
            prompt=judge_prompt(grader, result), options=judge_options()
        ):
            if isinstance(message, ResultMessage):
                result_message = message
    except ClaudeSDKError as error:
        sdk_error = error
    if result_message is None:
        why = "it sent no result" if sdk_error is None else f"of an error: {sdk_error}"
        return no_verdict(why, 0.0)
    cost = result_message.total_cost_usd or 0.0
    if result_message.is_error or result_message.structured_output is None:
        errors = "; ".join(result_message.errors or []) or "no error given"
        return no_verdict(f"it ended with {result_message.subtype}: {errors}", cost)
    try:
        verdict = JudgeVerdict.model_validate(result_message.structured_output)
    except ValidationError as error:
        return no_verdict(f"its result isn't a verdict: {error}", cost)
    return Judged(verdict=verdict, cost_usd=cost)


def no_verdict(why: str, cost_usd: float) -> Judged:
    reason = f"The judge gave no verdict, because {why}."
    return Judged(JudgeVerdict(verdict="fail", reason=reason), cost_usd)
