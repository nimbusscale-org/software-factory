import asyncio
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

from software_factory.conftest import commit_file, run_git
from software_factory.loop.code_comments import find_comments
from software_factory.loop.comment_check import (
    CALLS_PER_COMMENT,
    CommentCheckError,
    check_comments,
)
from software_factory.roles.fake_agent_sdk import (
    ReplayTransport,
    Timing,
    result_message,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.git.command import CommitId
    from software_factory.loop.comment_check import FlaggedComment

FLAGS: JsonValue = {
    "rest_of_system": {"breaks": True, "words": "calls this"},
    "spec_items": {"breaks": False, "words": ""},
}

BEFORE = "def f():\n    s = 1\n    return s\n\n\ndef g():\n    return 2\n"
AFTER = (
    'def f():\n    s = """\n++ b/notes\n"""\n    return s\n\n\n'
    "def g():\n    # Calls the cart.\n    return 2\n"
)


def flagging_all(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
    message = result_message(structured_output=FLAGS, total_cost_usd=0.01)
    return query(prompt=prompt, options=options, transport=ReplayTransport([message]))


def failing(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
    transport = ReplayTransport([], exit_code=1)
    return query(prompt=prompt, options=options, transport=transport)


def repo_with(tmp_path: Path, files: dict[str, str]) -> tuple[Path, CommitId, CommitId]:
    run_git("init", "--quiet", cwd=tmp_path)
    base = commit_file(tmp_path, "README", "A shop.\n")
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    head = commit_file(tmp_path, "README", "A shop.\n\nIt sells fruit.\n")
    return tmp_path, base, head


def flagged_in(tmp_path: Path, files: dict[str, str]) -> list[FlaggedComment]:
    repo, base, head = repo_with(tmp_path, files)
    return asyncio.run(check_comments(flagging_all, repo, base, head)).flagged


def test_reads_a_file_whose_path_has_a_space(tmp_path: Path) -> None:
    flagged = flagged_in(
        tmp_path, {"my prices.py": "def f():\n    # Calls the cart.\n    return 1\n"}
    )

    # Bug: git's diff puts a tab after a path with a space, and the check took the tab
    # as part of the path, so reading the file failed.
    assert [(c.path, c.start) for c in flagged] == [("my prices.py", 2)]


def test_reads_each_hunk_after_an_added_line_that_starts_with_plus_signs(
    tmp_path: Path,
) -> None:
    run_git("init", "--quiet", cwd=tmp_path)
    base = commit_file(tmp_path, "prices.py", BEFORE)
    head = commit_file(tmp_path, "prices.py", AFTER)

    flagged = asyncio.run(check_comments(flagging_all, tmp_path, base, head)).flagged

    # Bug: an added line `++ b/notes` showed as `+++ b/notes` in the diff, and was
    # read as the header of a file named notes, which took the next hunk.
    assert [(c.path, c.start) for c in flagged] == [("prices.py", 9)]


def test_a_failed_call_stops_the_check(tmp_path: Path) -> None:
    repo, base, head = repo_with(
        tmp_path, {"prices.py": "def f():\n    # Calls the cart.\n    return 1\n"}
    )

    # Bug: a call that failed counted as one that didn't flag the comment, so a check
    # whose calls all failed looked like a diff whose comments all keep the rules.
    with pytest.raises(CommentCheckError, match="failed"):
        asyncio.run(check_comments(failing, repo, base, head))


def test_a_private_field_and_a_generator_method_arent_comments() -> None:
    text = "class A {\n  #items: string[] = [];\n  *ids() {\n    // Real.\n  }\n}\n"

    # Bug: a TypeScript line that starts with `#` or `*` was taken for a comment.
    assert [(c.start, c.end) for c in find_comments("a.ts", text)] == [(4, 4)]


def test_a_form_feed_doesnt_move_the_lines_after_it() -> None:
    text = "x = 1\n\x0c\ndef f():\n    # Note.\n    return 1\n"

    # Bug: lines split at a form feed too, so each comment after one was a line
    # further down than git counts it.
    assert [c.start for c in find_comments("prices.py", text)] == [4]


def test_a_block_comment_without_stars_is_one_comment() -> None:
    text = "function f() {\n  /*\n    Calls the cart.\n  */\n  return 1;\n}\n"

    # Bug: the lines of a `/* ... */` comment that don't start with `*` were left
    # out, which split the comment in two and lost its text.
    assert [(c.start, c.end) for c in find_comments("a.ts", text)] == [(2, 4)]


def test_a_lone_carriage_return_doesnt_move_the_lines_after_it() -> None:
    text = 'x = 1  # a\rb\ndef f():\n    """Doc."""\n    # Note.\n    return 1\n'

    # Bug: Python ends a line at a lone carriage return and git doesn't, so each
    # docstring and comment after one was a line further down than git counts it.
    assert [(c.start, c.end) for c in find_comments("a.py", text)] == [(3, 3), (4, 4)]


def test_a_path_with_brackets_takes_only_its_own_lines(tmp_path: Path) -> None:
    run_git("init", "--quiet", cwd=tmp_path)
    page = "def f():\n    # Calls the cart.\n    return {}\n"
    base = commit_file(tmp_path, "[id].py", page.format(1))
    (tmp_path / "[id].py").write_text(page.format(2))
    head = commit_file(tmp_path, "i.py", "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\n")

    flagged = asyncio.run(check_comments(flagging_all, tmp_path, base, head)).flagged

    # Bug: git read `[id].py` as a pattern that matches `i.py` too, so the lines
    # added to `i.py` counted as changes to the comment in `[id].py`.
    assert flagged == []


def test_a_failed_call_cancels_the_calls_left(tmp_path: Path) -> None:
    files = {
        f"p{n}.py": "def f():\n    # Calls the cart.\n    return 1\n" for n in range(6)
    }
    repo, base, head = repo_with(tmp_path, files)
    started: list[str] = []
    answer = result_message(structured_output=FLAGS, total_cost_usd=0.01)

    async def check_then_answer_the_rest() -> None:
        answered = asyncio.Event()

        def first_fails(
            *, prompt: str, options: ClaudeAgentOptions
        ) -> AsyncIterator[Message]:
            started.append(prompt)
            transport = ReplayTransport([answer], timing=Timing(waits_for=answered))
            if len(started) == 1:
                transport = ReplayTransport([], exit_code=1)
            return query(prompt=prompt, options=options, transport=transport)

        with pytest.raises(CommentCheckError):
            await check_comments(first_fails, repo, base, head)
        answered.set()
        await asyncio.sleep(0.2)

    asyncio.run(check_then_answer_the_rest())

    # Bug: the calls left went on after the first one failed, and were billed for
    # answers no one read.
    assert len(started) < len(files) * CALLS_PER_COMMENT
