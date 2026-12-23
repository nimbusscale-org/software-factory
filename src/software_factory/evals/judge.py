"""The judges that decide whether a grader holds (TR-42)."""

import asyncio
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError, ResultMessage
from pydantic import ValidationError

from software_factory.config import factory_config
from software_factory.evals.summary import GraderRecord, JudgeVerdict

if TYPE_CHECKING:
    from pydantic import JsonValue

    from software_factory.evals.graders import RoleGrader
    from software_factory.roles.run import Query

# Meets TD-40.
JUDGE_MODEL = "claude-sonnet-5-6"
# Meets TD-43.
JUDGES_PER_GRADER = 3

VERDICT_INSTRUCTIONS = (
    " Give your reason in one or two sentences, then your verdict: pass when the"
    " statement is true, and fail when it isn't."
)
ROLE_JUDGE_INSTRUCTIONS = (
    "You judge one grader in an eval of an agent. The message holds the grader, a"
    " statement about the agent's result, in <grader> tags, and the agent's result, as"
    " JSON, in <result> tags. Decide from the result alone whether the statement is"
    " true of it." + VERDICT_INSTRUCTIONS
)
WORK_JUDGE_INSTRUCTIONS = (
    "You judge one grader in an eval of an agent. The message holds the grader, a"
    " statement about the agent's work, in <grader> tags, the agent's result, as JSON,"
    " in <result> tags, and the diff of what the agent changed in the repo it worked"
    " in, new files included, in <diff> tags. Decide from the result and the diff"
    " alone whether the statement is true of the agent's work." + VERDICT_INSTRUCTIONS
)
SKILL_JUDGE_INSTRUCTIONS = (
    "You judge one grader in an eval of an agent. The message holds the grader, a"
    " statement about the agent's work, in <grader> tags, and one text the agent"
    " left: either its last message, in <last_message> tags, or a file in the repo it"
    " worked in, in <file> tags whose path attribute is the file's path in the repo."
    " Decide from that text alone whether the statement is true of it."
    + VERDICT_INSTRUCTIONS
)


@dataclass(frozen=True)
class Judged:
    verdict: JudgeVerdict
    cost_usd: float


@dataclass(frozen=True)
class Verdicts:
    """Each judge's verdict on one grader."""

    verdicts: list[JudgeVerdict]
    # What the grader's judges cost together.
    cost_usd: float

    @property
    def held(self) -> bool:
        # Meets TD-43.
        return sum(v.verdict == "pass" for v in self.verdicts) * 2 > len(self.verdicts)


@dataclass(frozen=True)
class JudgedGrader:
    record: GraderRecord
    # What the grader's judges cost together.
    cost_usd: float


async def judge_grader(
    query: Query, grader: RoleGrader, result: JsonValue, diff: str | None = None
) -> JudgedGrader:
    """Asks the judges whether the grader holds for the role's result, and for `diff`,
    the diff of what the role changed, or for the result alone when `diff` is None."""
    instructions = ROLE_JUDGE_INSTRUCTIONS if diff is None else WORK_JUDGE_INSTRUCTIONS
    verdicts = await ask_judges(query, instructions, judge_prompt(grader, result, diff))
    record = GraderRecord(
        file=grader.file,
        statement=grader.statement,
        judges=verdicts.verdicts,
        held=verdicts.held,
    )
    return JudgedGrader(record=record, cost_usd=verdicts.cost_usd)


def judge_prompt(grader: RoleGrader, result: JsonValue, diff: str | None) -> str:
    """Meets TD-42 and TD-423-1."""
    prompt = (
        f"<grader>\n{grader.statement}\n</grader>\n\n"
        f"<result>\n{json.dumps(result, indent=2)}\n</result>\n"
    )
    if diff is not None:
        prompt += f"\n<diff>\n{diff}\n</diff>\n"
    return prompt


async def ask_judges(query: Query, instructions: str, prompt: str) -> Verdicts:
    judged = await asyncio.gather(
        *(ask_judge(query, instructions, prompt) for _ in range(JUDGES_PER_GRADER))
    )
    return Verdicts(
        verdicts=[j.verdict for j in judged],
        cost_usd=sum(j.cost_usd for j in judged),
    )


def judge_options(instructions: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=JUDGE_MODEL,
        system_prompt=instructions,
        # Meets TD-41. Claude Code adds the tool the judge hands back its verdict with.
        tools=[],
        # No settings file and no CLAUDE.md, so nothing but the prompt reaches the
        # judge.
        setting_sources=[],
        output_format={
            "type": "json_schema",
            "schema": JudgeVerdict.model_json_schema(),
        },
        # The text the judge reads, such as the role's result or a file the session
        # wrote, can hold an @path, which would otherwise make Claude Code read that
        # file into the prompt.
        verbatim_prompts=True,
        # Otherwise Claude Code puts its memory in the system prompt.
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
        # Meets TR-741-1.
        max_buffer_size=factory_config().claude_code.message_limit_bytes,
    )


async def ask_judge(query: Query, instructions: str, prompt: str) -> Judged:
    """One judge's verdict. A judge that hands back no verdict counts as a fail, with
    the reason it gave none."""
    result_message = None
    sdk_error = None
    try:
        async for message in query(prompt=prompt, options=judge_options(instructions)):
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
