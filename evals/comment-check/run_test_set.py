"""Runs the comment check's calls on each comment in comments.json, and prints how many it
flagged of each kind, how many comments the calls disagreed on, and what the calls cost.
The calls are real, billed model calls.

Run it from the repo root, in a clone that has every commit comments.json names:

    uv run python evals/comment-check/run_test_set.py
"""

import asyncio
from pathlib import Path

from claude_agent_sdk import query

from software_factory.evals.comment_test_set import run_test_set

HERE = Path(__file__).resolve().parent

asyncio.run(run_test_set(query, HERE.parents[1], HERE / "comments.json"))
