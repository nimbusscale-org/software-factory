import asyncio
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from claude_agent_sdk import query

from software_factory.conftest import commit_file, run_git
from software_factory.evals.comment_test_set import run_test_set
from software_factory.roles.fake_agent_sdk import ReplayTransport, result_message

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from claude_agent_sdk import ClaudeAgentOptions, Message
    from pydantic import JsonValue

PRICES = '''\
def total(prices):
    # The checkout module calls this once for each cart. A-MARK
    return sum(prices)


def tax(amount):
    # Rounds down to the cent. B-MARK
    return amount // 100


def discount(amount):
    # Takes a cent off each amount. C-MARK
    return amount - 1


def fee(amount):
    """Adds the fee that the bank page sets. D-MARK"""
    return amount + 30


def rate():
    # The bank page shows this rate. E-MARK
    return 3
'''

# For each comment, by the mark in it: its label, its severity, and on which of its
# calls, counted from 1, the fake model flags it.
COMMENTS: dict[str, tuple[str, str | None, set[int]]] = {
    "A-MARK": ("breaks", "important", {1, 2, 3}),
    "B-MARK": ("holds", None, {1, 2}),
    "C-MARK": ("holds", None, set()),
    "D-MARK": ("breaks", "important", {1}),
    "E-MARK": ("breaks", "nit", {1, 2, 3}),
}

MISSING_COMMIT = "0123456789abcdef0123456789abcdef01234567"


@dataclass
class FakeModel:
    """Answers each call on the comment whose mark is in the call, as COMMENTS says,
    at a cost of $0.01 a call."""

    calls: Counter[str] = field(default_factory=Counter)

    def __call__(
        self, *, prompt: str, options: ClaudeAgentOptions
    ) -> AsyncIterator[Message]:
        text = f"{options.system_prompt}\n{prompt}"
        breaks = False
        for mark, (_, _, flagged_calls) in COMMENTS.items():
            if mark in text:
                self.calls[mark] += 1
                breaks = breaks or self.calls[mark] in flagged_calls
        answer: JsonValue = {
            "rest_of_system": {
                "breaks": breaks,
                "words": "calls this" if breaks else "",
            },
            "spec_items": {"breaks": False, "words": ""},
        }
        message = result_message(structured_output=answer, total_cost_usd=0.01)
        return query(
            prompt=prompt, options=options, transport=ReplayTransport([message])
        )


def entry(mark: str, commit: str) -> dict[str, JsonValue]:
    label, severity, _ = COMMENTS[mark]
    line = next(n for n, text in enumerate(PRICES.splitlines(), 1) if mark in text)
    return {
        "id": mark,
        "file": "shop/prices.py",
        "commit": commit,
        "start": line,
        "end": line,
        "kind": "docstring" if mark == "D-MARK" else "comment",
        "comment": PRICES.splitlines()[line - 1],
        "label": label,
        "severity": severity,
        "note": "",
    }


def repo_with_prices(tmp_path: Path) -> tuple[Path, str]:
    """A repo with PRICES in a commit, and a later commit that moves its lines down.
    Hands back the repo and the first commit."""
    repo = tmp_path / "repo"
    (repo / "shop").mkdir(parents=True)
    run_git("init", "--quiet", cwd=repo)
    commit = commit_file(repo, "shop/prices.py", PRICES)
    commit_file(repo, "shop/prices.py", "import math\n\n\n" + PRICES)
    return repo, commit


def run_on(
    tmp_path: Path, repo: Path, entries: list[dict[str, JsonValue]], model: FakeModel
) -> None:
    test_set = tmp_path / "comments.json"
    test_set.write_text(json.dumps(entries, indent=1))
    asyncio.run(run_test_set(model, repo, test_set))


def test_prints_what_it_flagged_the_disagreements_and_the_cost(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, commit = repo_with_prices(tmp_path)
    run_on(tmp_path, repo, [entry(mark, commit) for mark in COMMENTS], FakeModel())

    lines = capsys.readouterr().out.splitlines()
    # TR-443-2.
    assert "breaks/important flagged: 1 of 2" in lines
    assert "holds flagged: 1 of 2" in lines
    assert "tries disagreed: 2 of 5" in lines
    assert "cost: $0.15" in lines


def test_stops_on_a_commit_the_repo_lacks(tmp_path: Path) -> None:
    repo, commit = repo_with_prices(tmp_path)
    entries = [entry("A-MARK", commit), entry("B-MARK", MISSING_COMMIT)]
    model = FakeModel()

    with pytest.raises(SystemExit) as stop:
        run_on(tmp_path, repo, entries, model)

    # TR-443-3.
    assert "B-MARK" in str(stop.value)
    assert not model.calls


def test_stops_on_a_comment_not_at_its_lines(tmp_path: Path) -> None:
    repo, commit = repo_with_prices(tmp_path)
    moved = entry("C-MARK", commit)
    moved["start"] = moved["end"] = 1
    model = FakeModel()

    with pytest.raises(SystemExit) as stop:
        run_on(tmp_path, repo, [entry("A-MARK", commit), moved], model)

    # TR-443-3.
    assert "C-MARK" in str(stop.value)
    assert not model.calls
