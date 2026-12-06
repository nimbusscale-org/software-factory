import asyncio
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKError,
    RateLimitEvent,
    ResultMessage,
)
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from software_factory.git.command import git
from software_factory.loop.code_comments import (
    CodeComment,
    doc_check_pattern,
    doc_check_text,
    find_comments,
    has_comments,
)
from software_factory.roles.definition import read_prompt
from software_factory.roles.usage_limit import UsageLimit, limit_sentence, reached_limit

if TYPE_CHECKING:
    from pathlib import Path

    from software_factory.roles.run import Query

# Meets TD-443-1.
COMMENT_CHECK_MODEL = "claude-sonnet-5-5"
# Meets TD-443-2.
CALLS_PER_COMMENT = 3
FLAGS_NEEDED = 2
# Each call runs a Claude Code process of its own.
CALLS_AT_ONCE = 8

IDS = doc_check_text("IDS")
CITED_ID = re.compile(rf"\b{IDS}\b")
ITEM_START = re.compile(rf"^[ \t>]*\*\*({IDS})\.\*\*")
FENCE = doc_check_pattern("FENCE")
HEADING = doc_check_pattern("HEADING")
SPEC_HEADING = doc_check_pattern("SPEC_HEADING")
# A hunk's header. Git starts each other line of a hunk with "+", "-", " " or "\", so a
# line of code never matches.
ADDED_LINES = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


class RuleAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    breaks: bool = Field(description="Whether the comment breaks the rule.")
    words: str = Field(
        description='The words of the comment that break the rule, or "" when it '
        "keeps the rule."
    )


class CommentAnswer(BaseModel):
    """One call's answer on a comment, and the schema the call hands it back in."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    # Meets FR-443-1.
    rest_of_system: RuleAnswer = Field(
        description="Rule 1: the comment states no fact about the rest of the system."
    )
    # Meets FR-443-2.
    spec_items: RuleAnswer = Field(
        description="Rule 2: each spec item the comment cites says what the comment "
        "says of it."
    )

    @property
    def flags(self) -> bool:
        return self.rest_of_system.breaks or self.spec_items.breaks

    @property
    def breaks(self) -> str:
        """Each rule the comment breaks, with the words that break it."""
        parts = []
        if self.rest_of_system.breaks:
            parts.append(
                "It states a fact about the rest of the system: "
                f"{self.rest_of_system.words}"
            )
        if self.spec_items.breaks:
            parts.append(
                "It says of a spec item it cites what the item's text doesn't say: "
                f"{self.spec_items.words}"
            )
        return "\n".join(parts)


@dataclass(frozen=True)
class CommentChecks:
    """The calls' answers on one comment."""

    answers: list[CommentAnswer]
    cost_usd: float

    @property
    def flags(self) -> list[bool]:
        return [answer.flags for answer in self.answers]

    @property
    def flagged(self) -> bool:
        return sum(self.flags) >= FLAGS_NEEDED

    @property
    def breaks(self) -> str:
        return next(answer.breaks for answer in self.answers if answer.flags)


class CommentCheckError(Exception):
    """A call of the comment check failed. `usage_limit` is the usage limit the call
    ended on, or None when it didn't end on one."""

    def __init__(self, message: str, *, usage_limit: UsageLimit | None = None) -> None:
        super().__init__(message)
        self.usage_limit = usage_limit


@dataclass(frozen=True)
class FlaggedComment:
    path: str
    # The comment's first and last line in its file, counted from 1.
    start: int
    end: int
    # The comment as its file holds it.
    text: str
    breaks: str


@dataclass(frozen=True)
class CommentCheckJob:
    """What the comment check hands back, as a job of the run."""

    flagged: list[FlaggedComment]


COMMENT_CHECK_JOB = TypeAdapter(CommentCheckJob)


async def check_comments(
    query: Query, repo: Path, base: str, head: str
) -> list[FlaggedComment]:
    """Each comment the diff from `base` to `head` adds or changes that the comment
    check flags, with the spec items in the docs at `head`."""
    comments = await changed_comments(repo, base, head)
    items = await spec_items_at(repo, head)
    checks = await check_all(query, [(comment, items) for comment in comments])
    return [
        FlaggedComment(
            path=comment.path,
            start=comment.start,
            end=comment.end,
            text=comment.text,
            breaks=check.breaks,
        )
        for comment, check in zip(comments, checks, strict=True)
        if check.flagged
    ]


async def changed_comments(repo: Path, base: str, head: str) -> list[CodeComment]:
    changed: list[CodeComment] = []
    for paths in await changed_files(repo, base, head):
        lines = await added_lines(repo, base, head, paths)
        text = await git("show", f"{head}:{paths[-1]}", cwd=repo)
        changed += [
            comment
            for comment in find_comments(paths[-1], text)
            if lines & set(range(comment.start, comment.end + 1))
        ]
    return changed


async def changed_files(repo: Path, base: str, head: str) -> list[tuple[str, ...]]:
    """Each file the diff adds or changes that `has_comments` takes, as its path at
    `head`, after its path at `base` when the diff renames it."""
    listed = await git(
        *("diff", "--name-status", "-z", "--find-renames", "--diff-filter=AMRT"),
        *(base, head, "--"),
        cwd=repo,
    )
    fields = listed.split("\0")
    files: list[tuple[str, ...]] = []
    while len(fields) > 1:
        count = 2 if fields[0].startswith("R") else 1
        paths, fields = tuple(fields[1 : 1 + count]), fields[1 + count :]
        if has_comments(paths[-1]):
            files.append(paths)
    return files


async def added_lines(
    repo: Path, base: str, head: str, paths: tuple[str, ...]
) -> set[int]:
    """The lines the diff adds or changes in one file, as their numbers at `head`."""
    diff = await git(
        *("diff", "--unified=0", "--find-renames", "--no-color", "--no-ext-diff"),
        *(base, head, "--", *paths),
        cwd=repo,
        # Otherwise git reads a path such as `[id].py` as a pattern, which can match
        # another file in the diff too.
        extra_env={"GIT_LITERAL_PATHSPECS": "1"},
    )
    added: set[int] = set()
    for hunk in ADDED_LINES.finditer(diff):
        first, count = int(hunk[1]), int(hunk[2] or "1")
        added.update(range(first, first + count))
    return added


async def spec_items_at(repo: Path, commit: str) -> dict[str, str]:
    """The text of each spec item in the specs under `docs/` at `commit`, by its ID."""
    paths = await git(
        "ls-tree", "-r", "-z", "--name-only", commit, "--", "docs", cwd=repo
    )
    items: dict[str, str] = {}
    for path in paths.split("\0"):
        if path.endswith(".md"):
            text = await git("show", f"{commit}:{path}", cwd=repo)
            if SPEC_HEADING.search(text):
                items.update(spec_item_texts(text))
    return items


def spec_item_texts(text: str) -> dict[str, str]:
    """Each item's own paragraph, with the lines under it, such as its Why, up to the
    next item, heading or code fence."""
    items: dict[str, str] = {}
    item_id, lines = "", list[str]()
    fence = False

    def flush() -> None:
        nonlocal item_id
        if item_id:
            items[item_id] = "\n".join(lines).strip()
            item_id = ""

    for line in text.splitlines():
        if FENCE.match(line):
            flush()
            fence = not fence
        elif fence:
            continue
        elif HEADING.match(line):
            flush()
        elif start := ITEM_START.match(line):
            flush()
            item_id, lines = start[1], [line]
        elif item_id:
            lines.append(line)
    flush()
    return items


async def check_all(
    query: Query, comments: list[tuple[CodeComment, dict[str, str]]]
) -> list[CommentChecks]:
    """The answers of the calls on each comment, given with the spec items its call
    can cite. The first call that fails cancels the rest, so none of them goes on to be
    billed for an answer no one reads."""
    calls = asyncio.Semaphore(CALLS_AT_ONCE)

    async def ask_one(prompt: str) -> tuple[CommentAnswer, float]:
        async with calls:
            return await ask(query, prompt)

    try:
        async with asyncio.TaskGroup() as group:
            asked = [
                [group.create_task(ask_one(prompt)) for _ in range(CALLS_PER_COMMENT)]
                for prompt in (call_prompt(c, items) for c, items in comments)
            ]
    except ExceptionGroup as failed:
        raise failed.exceptions[0] from failed
    return [
        CommentChecks(
            answers=[task.result()[0] for task in tasks],
            cost_usd=sum(task.result()[1] for task in tasks),
        )
        for tasks in asked
    ]


def call_prompt(comment: CodeComment, items: dict[str, str]) -> str:
    """Meets TR-443-1."""
    cited = dict.fromkeys(m[0] for m in CITED_ID.finditer(comment.text))
    prompt = (
        f"<file>{comment.path}</file>\n\n"
        f"<comment>\n{comment.text}\n</comment>\n\n"
        f"<code>\n{comment.context}\n</code>\n"
    )
    for item_id in cited:
        if item_id in items:
            prompt += f'\n<spec_item id="{item_id}">\n{items[item_id]}\n</spec_item>\n'
    return prompt


def call_options() -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        model=COMMENT_CHECK_MODEL,
        thinking={"type": "disabled"},
        system_prompt=read_prompt("comment-check.md"),
        # Meets TR-443-1. Claude Code adds the tool the call hands back its answer with.
        tools=[],
        # No settings file and no CLAUDE.md, so nothing but the prompt reaches the call
        # (TR-443-1).
        setting_sources=[],
        output_format={
            "type": "json_schema",
            "schema": CommentAnswer.model_json_schema(),
        },
        # The comment and its code can hold an @path, which would otherwise make Claude
        # Code read that file into the prompt.
        verbatim_prompts=True,
        # Otherwise Claude Code puts its memory in the system prompt.
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
    )


async def ask(query: Query, prompt: str) -> tuple[CommentAnswer, float]:
    """One call's answer, checked against CommentAnswer (TR-14), and what the call
    cost."""
    result = None
    # The usage limit the call's last rate limit event says it reached, or None.
    limit = None
    try:
        async for streamed in query(prompt=prompt, options=call_options()):
            if isinstance(streamed, ResultMessage):
                result = streamed
            elif isinstance(streamed, RateLimitEvent):
                limit = reached_limit(streamed)
    except ClaudeSDKError as error:
        message = f"A call of the comment check failed: {error}"
        raise ended_with_error(message, limit) from error
    if result is None:
        message = "A call of the comment check sent no result."
        raise ended_with_error(message, limit)
    if result.is_error or result.structured_output is None:
        errors = "; ".join(result.errors or []) or "no error given"
        message = f"A call of the comment check ended with {result.subtype}: {errors}"
        raise ended_with_error(message, limit if result.is_error else None)
    try:
        answer = CommentAnswer.model_validate(result.structured_output)
    except ValidationError as error:
        message = (
            f"A call of the comment check gave an answer that doesn't fit: {error}"
        )
        raise CommentCheckError(message) from error
    return answer, result.total_cost_usd or 0.0


def ended_with_error(message: str, limit: UsageLimit | None) -> CommentCheckError:
    """The error of a call that ended with an error, which names the usage limit the
    call reached, when it reached one (FR-381-11)."""
    if limit is None:
        return CommentCheckError(message)
    return CommentCheckError(f"{message} {limit_sentence(limit)}", usage_limit=limit)
