import asyncio
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError, ResultMessage
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from software_factory.git.command import git
from software_factory.loop.code_comments import (
    CodeComment,
    doc_check_pattern,
    doc_check_text,
    find_comments,
)
from software_factory.roles.definition import read_prompt
from software_factory.roles.quality_reviewer import without_top_comment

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
ADDED_LINES = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")
NEW_FILE = re.compile(r"^\+\+\+ b/(.*)$")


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

    # None for a call that handed back no answer that fits CommentAnswer, which counts
    # as a call that doesn't flag the comment.
    answers: list[CommentAnswer | None]
    cost_usd: float

    @property
    def flags(self) -> list[bool]:
        return [answer is not None and answer.flags for answer in self.answers]

    @property
    def flagged(self) -> bool:
        return sum(self.flags) >= FLAGS_NEEDED

    @property
    def breaks(self) -> str:
        return next(a.breaks for a in self.answers if a is not None and a.flags)


@dataclass(frozen=True)
class FlaggedComment:
    path: str
    # The comment's first and last line in its file, counted from 1.
    start: int
    end: int
    # The comment as its file holds it.
    text: str
    breaks: str


async def check_comments(
    query: Query, repo: Path, base: str, head: str
) -> list[FlaggedComment]:
    """Each comment the diff from `base` to `head` adds or changes that the comment
    check flags, with the spec items in the docs at `head`."""
    comments = await changed_comments(repo, base, head)
    items = await spec_items_at(repo, head)
    calls = asyncio.Semaphore(CALLS_AT_ONCE)
    checks = await asyncio.gather(
        *(check_comment(query, comment, items, calls) for comment in comments)
    )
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
    for path, lines in (await added_lines(repo, base, head)).items():
        text = await git("show", f"{head}:{path}", cwd=repo)
        changed += [
            comment
            for comment in find_comments(path, text)
            if lines & set(range(comment.start, comment.end + 1))
        ]
    return changed


async def added_lines(repo: Path, base: str, head: str) -> dict[str, set[int]]:
    """The lines the diff adds or changes, by file, as their numbers at `head`."""
    diff = await git(
        *("-c", "core.quotePath=false", "diff", "--unified=0", "--find-renames"),
        *("--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/"),
        base,
        head,
        "--",
        cwd=repo,
    )
    added: dict[str, set[int]] = {}
    path = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            new_file = NEW_FILE.match(line)
            path = new_file[1] if new_file else None
        elif path is not None and (hunk := ADDED_LINES.match(line)):
            first, count = int(hunk[1]), int(hunk[2] or "1")
            added.setdefault(path, set()).update(range(first, first + count))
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
    next item or heading."""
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


async def check_comment(
    query: Query,
    comment: CodeComment,
    items: dict[str, str],
    calls: asyncio.Semaphore,
) -> CommentChecks:
    """The answers of the calls on `comment`, which make at most as many calls at once
    as `calls` lets through."""
    prompt = call_prompt(comment, items)

    async def ask_one() -> tuple[CommentAnswer | None, float]:
        async with calls:
            return await ask(query, prompt)

    asked = await asyncio.gather(*(ask_one() for _ in range(CALLS_PER_COMMENT)))
    return CommentChecks(
        answers=[answer for answer, _ in asked],
        cost_usd=sum(cost for _, cost in asked),
    )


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
        system_prompt=without_top_comment(read_prompt("comment-check.md")),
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


async def ask(query: Query, prompt: str) -> tuple[CommentAnswer | None, float]:
    """One call's answer, if it fits CommentAnswer (TR-14), and what the call cost."""
    result = None
    try:
        async for message in query(prompt=prompt, options=call_options()):
            if isinstance(message, ResultMessage):
                result = message
    except ClaudeSDKError:
        return None, 0.0
    if result is None:
        return None, 0.0
    cost = result.total_cost_usd or 0.0
    if result.is_error or result.structured_output is None:
        return None, cost
    try:
        return CommentAnswer.model_validate(result.structured_output), cost
    except ValidationError:
        return None, cost
