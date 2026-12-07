"""Prints the tables in README.md from the runs' folders.

Usage: python3 compare.py A=<run folder> B=<run folder> ...
"""

import collections
import json
import sys
from pathlib import Path


def agent_lines(folder: Path) -> list[dict]:
    with (folder / "agents.jsonl").open() as lines:
        return [json.loads(line) for line in lines]


def session_totals(lines: list[dict]) -> dict[str, dict]:
    # A resumed session's line holds the session's totals so far, so its last line holds
    # the whole session's.
    last = {}
    for line in lines:
        last[line["session_id"]] = line
    return last


def cost_by_agent(lines: list[dict]) -> dict[str, float]:
    costs: dict[str, float] = collections.defaultdict(float)
    for line in session_totals(lines).values():
        costs[line["agent"]] += line["cost_usd"]
    return costs


def implementer(lines: list[dict]) -> dict:
    starts = [line for line in lines if line["agent"] == "implementer"]
    tokens: dict[str, int] = collections.Counter()
    for line in session_totals(starts).values():
        for model in line["models"].values():
            for kind in (
                "output_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            ):
                tokens[kind] += model[kind]
    first = starts[0]
    return {
        "first start replies": first["replies"],
        "first start minutes": round(first["duration_ms"] / 60000, 1),
        "starts and resumes": len(starts),
        "replies": sum(line["replies"] for line in starts),
        "turns": sum(line["turns"] for line in starts),
        "minutes": round(sum(line["duration_ms"] for line in starts) / 60000, 1),
        "output tokens": tokens["output_tokens"],
        "cache reads": tokens["cache_read_input_tokens"],
        "cache writes": tokens["cache_creation_input_tokens"],
    }


def tool_calls(folder: Path) -> dict[str, int]:
    """The implementer's tool calls by tool, from its transcript."""
    calls: dict[str, int] = collections.Counter()
    for transcript in folder.glob("transcripts/*working-copies*/*.jsonl"):
        with transcript.open() as messages:
            for line in messages:
                message = json.loads(line)
                if message.get("type") != "assistant":
                    continue
                for block in message["message"].get("content", []):
                    if block.get("type") == "tool_use":
                        calls[block["name"]] += 1
                    elif block.get("type") == "thinking":
                        calls["(thinking blocks)"] += 1
    return calls


def findings(folder: Path) -> dict[str, int]:
    """The round's findings by mark, and the fix validator's verdicts."""
    counts: dict[str, int] = collections.Counter()
    with (folder / "reviews.jsonl").open() as lines:
        for line in lines:
            review = json.loads(line)
            result = review["result"]
            for finding in result.get("findings", []):
                counts[f"{review.get('reviewer')}: {finding['mark']}"] += 1
            for verdict in result.get("verdicts", []) or []:
                counts[
                    "fix validator: "
                    + ("accepted" if verdict["accepted"] else "not accepted")
                ] += 1
            for settled in result.get("settled", []) or []:
                counts[f"fact checker: settled as {settled['mark']}"] += 1
    return counts


def table(
    title: str, rows: dict[str, dict], labels: list[str], money: bool = False
) -> None:
    keys = sorted({key for row in rows.values() for key in row})
    print(f"\n### {title}\n")
    print("| | " + " | ".join(labels) + " |")
    print("|---|" + "---|" * len(labels))
    for key in keys:
        cells = []
        for label in labels:
            value = rows[label].get(key, 0)
            cells.append(f"${value:.2f}" if money else f"{value:,}")
        print(f"| {key} | " + " | ".join(cells) + " |")


def main() -> None:
    runs = dict(argument.split("=", 1) for argument in sys.argv[1:])
    labels = list(runs)
    folders = {label: Path(path).expanduser() for label, path in runs.items()}
    lines = {label: agent_lines(folder) for label, folder in folders.items()}
    costs = {label: dict(cost_by_agent(lines[label])) for label in labels}
    for label in labels:
        costs[label]["total"] = sum(costs[label].values())
    table("Cost by agent", costs, labels, money=True)
    table(
        "The implementer",
        {label: implementer(lines[label]) for label in labels},
        labels,
    )
    table(
        "The implementer's tool calls",
        {label: dict(tool_calls(folders[label])) for label in labels},
        labels,
    )
    table(
        "The round", {label: dict(findings(folders[label])) for label in labels}, labels
    )


if __name__ == "__main__":
    main()
