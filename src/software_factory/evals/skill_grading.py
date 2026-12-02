"""Deciding whether a skill run's graders hold (TR-42)."""

import asyncio
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING
from xml.sax.saxutils import quoteattr

from software_factory.evals.graders import (
    FileFocus,
    RegexGrader,
    SkillLlmGrader,
    ToolUsedGrader,
)
from software_factory.evals.judge import SKILL_JUDGE_INSTRUCTIONS, ask_judges
from software_factory.evals.summary import SkillGraderRecord

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic import JsonValue

    from software_factory.evals.graders import Focus, SkillGrader
    from software_factory.roles.run import Query


@dataclass(frozen=True)
class ToolCall:
    tool: str
    tool_input: dict[str, JsonValue]


@dataclass(frozen=True)
class SkillRunOutcome:
    """What a skill run left to grade."""

    tool_calls: tuple[ToolCall, ...]
    # None when the session sent no last message.
    last_message: str | None
    # The eval case's repo, after the session ended.
    repo: Path


@dataclass(frozen=True)
class DecidedGrader:
    record: SkillGraderRecord
    # What the grader's judges cost together, 0 when no judge was asked.
    judge_cost_usd: float


@dataclass(frozen=True)
class GradedSkillRun:
    graders: list[SkillGraderRecord]
    # The text of each file a grader read, by its path in the eval case's repo, or
    # None when the session left no file there.
    files: dict[str, str | None]
    judge_cost_usd: float

    @property
    def passed(self) -> bool:
        return all(g.held for g in self.graders)


async def grade_skill_run(
    query: Query, graders: tuple[SkillGrader, ...], outcome: SkillRunOutcome
) -> GradedSkillRun:
    paths = dict.fromkeys(
        focus.path
        for grader in graders
        if isinstance(focus := grader_focus(grader), FileFocus)
    )
    files = {path: read_file(outcome.repo, path) for path in paths}
    decided = await asyncio.gather(
        *(decide_grader(query, grader, outcome, files) for grader in graders)
    )
    return GradedSkillRun(
        graders=[d.record for d in decided],
        files=files,
        judge_cost_usd=sum((d.judge_cost_usd for d in decided), 0.0),
    )


async def decide_grader(
    query: Query,
    grader: SkillGrader,
    outcome: SkillRunOutcome,
    files: Mapping[str, str | None],
) -> DecidedGrader:
    """`files` holds the text of the file the grader names, as `read_file` gives it."""
    match grader:
        case ToolUsedGrader():
            return DecidedGrader(tool_used(grader, outcome.tool_calls), 0.0)
        case RegexGrader():
            text = target_text(grader.target, outcome, files)
            return DecidedGrader(regex(grader, text), 0.0)
        case SkillLlmGrader():
            text = target_text(grader.focus, outcome, files)
            return await judged(query, grader, text)


def grader_focus(grader: SkillGrader) -> Focus | None:
    match grader:
        case ToolUsedGrader():
            return None
        case RegexGrader():
            return grader.target
        case SkillLlmGrader():
            return grader.focus


def tool_used(
    grader: ToolUsedGrader, tool_calls: tuple[ToolCall, ...]
) -> SkillGraderRecord:
    """Meets TD-53."""
    count = sum(
        1
        for call in tool_calls
        if call.tool == grader.tool
        and (
            grader.input_match is None
            # Compact, as Claude Code's transcripts write a tool's input, so a pattern
            # copied from a transcript matches. Not ASCII only, so a pattern can match
            # the input's own letters.
            or grader.input_match.search(
                json.dumps(call.tool_input, ensure_ascii=False, separators=(",", ":"))
            )
        )
    )
    held = count >= grader.min and (grader.max is None or count <= grader.max)
    times = "time" if count == 1 else "times"
    matching = (
        ""
        if grader.input_match is None
        else f" with an input that matches {grader.input_match.pattern!r}"
    )
    return code_check(
        grader,
        grader.statement,
        held=held,
        reason=(
            f"{grader.tool} was called {count} {times}{matching}, and the grader needs"
            f" {count_needed(grader)}."
        ),
    )


def count_needed(grader: ToolUsedGrader) -> str:
    if grader.max is None:
        return f"at least {grader.min}"
    if grader.max == grader.min:
        return f"exactly {grader.min}"
    return f"from {grader.min} to {grader.max}"


def regex(grader: RegexGrader, text: str | None) -> SkillGraderRecord:
    """Meets TD-53."""
    wording = grader.pattern.pattern
    if text is None:
        return code_check(grader, wording, held=False, reason=missing(grader.target))
    found = grader.pattern.search(text) is not None
    held = found == (grader.match == "contains")
    where = target_name(grader.target)
    reason = (
        f"The pattern is found in {where}."
        if found
        else f"The pattern isn't found in {where}."
    )
    return code_check(grader, wording, held=held, reason=reason)


async def judged(
    query: Query, grader: SkillLlmGrader, text: str | None
) -> DecidedGrader:
    if text is None:
        record = code_check(
            grader, grader.statement, held=False, reason=missing(grader.focus)
        )
        return DecidedGrader(record, 0.0)
    verdicts = await ask_judges(
        query, SKILL_JUDGE_INSTRUCTIONS, judge_prompt(grader, text)
    )
    record = SkillGraderRecord(
        file=grader.file,
        wording=grader.statement,
        held=verdicts.held,
        judges=verdicts.verdicts,
        check_reason=None,
    )
    return DecidedGrader(record, verdicts.cost_usd)


def judge_prompt(grader: SkillLlmGrader, text: str) -> str:
    """Meets TD-52."""
    grader_part = f"<grader>\n{grader.statement}\n</grader>\n\n"
    if isinstance(grader.focus, FileFocus):
        path = quoteattr(grader.focus.path)
        return f"{grader_part}<file path={path}>\n{text}\n</file>\n"
    return f"{grader_part}<last_message>\n{text}\n</last_message>\n"


def target_text(
    focus: Focus, outcome: SkillRunOutcome, files: Mapping[str, str | None]
) -> str | None:
    if isinstance(focus, FileFocus):
        return files[focus.path]
    return outcome.last_message


def read_file(repo: Path, path: str) -> str | None:
    """The file's text, or None when the session left no file at `path` in `repo`."""
    file = repo / path
    # A symlink the session left can point outside the repo, and a judge sees only a
    # file in the eval case's repo (TD-52).
    if not file.is_file() or not file.resolve().is_relative_to(repo.resolve()):
        return None
    # A file the session wrote in another encoding is still graded, rather than
    # stopping the eval case.
    return file.read_text(encoding="utf-8", errors="replace")


def target_name(focus: Focus) -> str:
    if isinstance(focus, FileFocus):
        return focus.path
    return "the last message"


def missing(focus: Focus) -> str:
    if isinstance(focus, FileFocus):
        return f"The session left no file at {focus.path} in the eval case's repo."
    return "The session sent no last message."


def code_check(
    grader: SkillGrader, wording: str, *, held: bool, reason: str
) -> SkillGraderRecord:
    return SkillGraderRecord(
        file=grader.file, wording=wording, held=held, judges=[], check_reason=reason
    )
