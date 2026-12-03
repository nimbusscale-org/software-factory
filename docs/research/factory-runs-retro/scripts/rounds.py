"""Lists each factory run's model replies and cost, by its build and by its rounds.

Usage: python3 rounds.py <runs folder> <first> <last> > rounds.json

Takes every run folder whose name sorts from <first> to <last>, such as 20261202T05 and
20261203T16, leaving out the review command's runs. Reads agents.jsonl for each agent
start's cost, and the transcripts for its model replies. A model reply is one message
from the model, which can hold several tool calls. The turn cap counts these.

The implementer's cost_usd in agents.jsonl adds up over its resumes, so each start's cost
is the difference from the one before. Its turns don't add up. The build is the
implementer's first start. A round is both reviews and the implementer's answer to them.
"""

import glob
import json
import os
import sys


def starts_in(transcript: str) -> list[tuple[int, int]]:
    """Each start's model replies and tool calls, in the order the session made them."""
    starts: list[dict] = []
    current = None
    with open(transcript, encoding="utf-8") as lines:
        for line in lines:
            entry = json.loads(line)
            if entry.get("type") == "user" and not entry.get("isSidechain"):
                content = entry["message"].get("content")
                prompt = isinstance(content, str) or (
                    isinstance(content, list)
                    and not any(
                        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
                    )
                )
                if prompt and not entry.get("isMeta"):
                    current = {"ids": set(), "calls": 0}
                    starts.append(current)
            if entry.get("type") == "assistant" and current is not None:
                current["ids"].add(entry["message"].get("id"))
                current["calls"] += sum(
                    1 for b in entry["message"].get("content", []) if b.get("type") == "tool_use"
                )
    return [(len(s["ids"]), s["calls"]) for s in starts if s["ids"]]


def transcript_of(folder: str, session_id: str) -> str | None:
    found = glob.glob(f"{folder}/transcripts/**/{session_id}.jsonl", recursive=True)
    return found[0] if found else None


def run_record(folder: str) -> dict:
    with open(f"{folder}/agents.jsonl", encoding="utf-8") as lines:
        entries = [json.loads(line) for line in lines]
    implementer_starts = starts_in(transcript_of(folder, entries[0]["session_id"]) or "")
    next_start = 0
    before = 0.0
    build: dict = {}
    rounds: list[dict] = []
    current: dict | None = None
    for entry in entries:
        if entry["agent"] == "implementer":
            replies = implementer_starts[next_start][0] if next_start < len(implementer_starts) else None
            next_start += 1
            cost = entry["cost_usd"] - before
            before = entry["cost_usd"]
            if not entry["resumed"]:
                build = {"replies": replies, "num_turns": entry["turns"], "cost": round(cost, 2)}
            elif current is not None:
                current["fix"] = {"replies": replies, "cost": round(cost, 2)}
            continue
        if current is None or "fix" in current:
            current = {"reviews": {}, "review_cost": 0.0}
            rounds.append(current)
        transcript = transcript_of(folder, entry["session_id"])
        replies = starts_in(transcript)[0][0] if transcript else None
        current["reviews"][entry["agent"]] = replies
        current["review_cost"] = round(current["review_cost"] + entry["cost_usd"], 2)
    for each in rounds:
        each["cost"] = round(each["review_cost"] + each.get("fix", {}).get("cost", 0.0), 2)
    total = build.get("cost", 0.0) + sum(each["cost"] for each in rounds)
    return {
        "run_folder": os.path.basename(folder),
        "issue": os.path.basename(folder).rsplit("-", 1)[1],
        "build": build,
        "rounds": rounds,
        "total": round(total, 2),
    }


def main(runs: str, first: str, last: str) -> None:
    records = []
    for folder in sorted(glob.glob(os.path.join(runs, "*"))):
        name = os.path.basename(folder)
        if not first <= name < last or "-review-" in name or not os.path.exists(f"{folder}/agents.jsonl"):
            continue
        if not any("implementer" in line for line in open(f"{folder}/agents.jsonl")):
            continue
        records.append(run_record(folder))
    json.dump(records, sys.stdout, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
