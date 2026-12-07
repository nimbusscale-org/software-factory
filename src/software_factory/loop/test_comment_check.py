import asyncio
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from claude_agent_sdk import query

from software_factory.conftest import commit_file, run_git
from software_factory.loop.comment_check import check_comments
from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

    from software_factory.loop.comment_check import FlaggedComment

SPEC = """\
# Technical spec

## T-SEC-1. The cart

**TR-1.** The cart shall add each price to its total.
"""

PRICES = '''\
import functools


@functools.cache
def total(prices):
    # Meets TR-1. The checkout module calls this once for each cart. FLAG-MARK
    result = 0
    for price in prices:
        result += price
    return result


def tax(amount):
    """Rounds down to the cent. The receipt prints what this returns. DOC-MARK"""
    return amount // 100


def discount(amount):
    # Takes a cent off each amount. ONE-OF-THREE-MARK
    return amount - 1
'''

CART = """\
export function count(items: string[]): number {
  // Counts each item once. The cart page shows what this returns. TS-MARK
  return items.length;
}
"""

# For each comment, by the mark in it: the words that break the rule, and on which of
# its calls, counted from 1, the fake model flags it.
FLAGS = {
    "FLAG-MARK": ("The checkout module calls this once for each cart.", {1, 2, 3}),
    "DOC-MARK": ("The receipt prints what this returns.", {1, 2, 3}),
    "TS-MARK": ("The cart page shows what this returns.", {1, 2}),
    "ONE-OF-THREE-MARK": ("Takes a cent off each amount.", {1}),
}


@dataclass
class FakeModel:
    """Answers each call on the comment whose mark is in the call, as FLAGS says, and
    keeps each call's text and options."""

    calls: Counter[str] = field(default_factory=Counter)
    texts: list[str] = field(default_factory=list)
    options: list[ClaudeAgentOptions] = field(default_factory=list)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        text = f"{options.system_prompt}\n{prompt}"
        self.texts.append(text)
        self.options.append(options)
        breaks, words = False, ""
        for mark, (flagged_words, flagged_calls) in FLAGS.items():
            if mark in text:
                self.calls[mark] += 1
                if self.calls[mark] in flagged_calls:
                    breaks, words = True, flagged_words
        answer: JsonValue = {
            "rest_of_system": {"breaks": breaks, "words": words},
            "spec_items": {"breaks": False, "words": ""},
        }
        message = result_message(structured_output=answer, total_cost_usd=0.01)
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )


def checked_repo(tmp_path: Path, model: FakeModel) -> list[FlaggedComment]:
    """Runs the comment check on a commit that adds PRICES and CART to a repo that
    holds SPEC."""
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git("init", "--quiet", cwd=repo)
    (repo / "docs").mkdir()
    base = commit_file(repo, "docs/technical-spec.md", SPEC)
    (repo / "shop").mkdir()
    (repo / "web").mkdir()
    (repo / "shop" / "prices.py").write_text(PRICES)
    head = commit_file(repo, "web/cart.ts", CART)
    return asyncio.run(check_comments(model, repo, base, head)).flagged


def mark_of(comment: FlaggedComment) -> str:
    return next(mark for mark in FLAGS if mark in comment.text)


def line_of(text: str, mark: str) -> int:
    return next(n for n, line in enumerate(text.splitlines(), 1) if mark in line)


def test_hands_back_each_comment_most_calls_flag(tmp_path: Path) -> None:
    flagged = checked_repo(tmp_path, FakeModel())

    # FR-443-1, TD-443-2.
    assert sorted((c.path, mark_of(c)) for c in flagged) == [
        ("shop/prices.py", "DOC-MARK"),
        ("shop/prices.py", "FLAG-MARK"),
        ("web/cart.ts", "TS-MARK"),
    ]
    # FR-443-1: each comment it flags comes with the words that break the rule, and
    # where the comment is.
    for comment in flagged:
        assert FLAGS[mark_of(comment)][0] in comment.breaks
    flag = next(c for c in flagged if mark_of(c) == "FLAG-MARK")
    assert flag.start == flag.end == line_of(PRICES, "FLAG-MARK")


def test_calls_the_model_3_times_on_each_comment(tmp_path: Path) -> None:
    model = FakeModel()
    checked_repo(tmp_path, model)

    # TD-443-2.
    assert model.calls == dict.fromkeys(FLAGS, 3)


def test_calls_sonnet(tmp_path: Path) -> None:
    model = FakeModel()
    checked_repo(tmp_path, model)

    # TD-443-1.
    assert model.options
    assert all("sonnet" in str(options.model) for options in model.options)


def test_call_has_the_comment_its_file_its_code_and_its_spec_items(
    tmp_path: Path,
) -> None:
    model = FakeModel()
    checked_repo(tmp_path, model)

    # TR-443-1: a comment in a Python function gets the whole function, from its first
    # decorator.
    for text in (t for t in model.texts if "FLAG-MARK" in t):
        assert "shop/prices.py" in text
        assert "@functools.cache" in text
        assert "    return result" in text
        assert "The cart shall add each price to its total." in text
        assert "def tax" not in text
        assert "DOC-MARK" not in text
    for text in (t for t in model.texts if "TS-MARK" in t):
        assert "web/cart.ts" in text
        assert "export function count" in text
