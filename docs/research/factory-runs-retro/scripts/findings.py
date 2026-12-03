"""Pulls the reviewers' findings and the implementer's decisions out of the run folders.

Usage: python3 findings.py <runs folder> <first> <last> <out folder>

Takes every run folder whose name sorts from <first> to <last>, the review command's runs
included. Writes, to <out folder>:

- qr_findings.json, qr_dropped.json: the quality reviewer's findings and dropped candidates.
- dr_findings.json, dr_dropped.json: the same for the doc reviewer.
- final_decisions.json: the implementer's decisions on open points, from each run's last
  result, since each result hands back the whole list again. For an issue with two runs,
  pass a window that leaves out the one you don't want.

Each finding gets the run's kind ("run" or "review cmd"), its issue or PR number, its round
and the result list it came from.
"""

import glob
import json
import os
import sys


def main(runs: str, first: str, last: str, out: str) -> None:
    found: dict[str, list] = {k: [] for k in ("qr_findings", "qr_dropped", "dr_findings", "dr_dropped")}
    decisions: list = []
    for folder in sorted(glob.glob(os.path.join(runs, "*"))):
        name = os.path.basename(folder)
        if not first <= name < last:
            continue
        kind = "review cmd" if "-review-" in name else "run"
        number = name.rsplit("-", 1)[1]
        if os.path.exists(f"{folder}/reviews.jsonl"):
            with open(f"{folder}/reviews.jsonl", encoding="utf-8") as lines:
                for line in lines:
                    entry = json.loads(line)
                    who = {"quality reviewer": "qr", "doc reviewer": "dr"}.get(entry.get("reviewer"))
                    if who is None:
                        continue
                    where = {"kind": kind, "num": number, "round": entry["round_number"]}
                    for key, items in entry["result"].items():
                        if not isinstance(items, list):
                            continue
                        for item in items:
                            if key == "dropped":
                                found[f"{who}_dropped"].append({**where, **item})
                            else:
                                found[f"{who}_findings"].append({**where, "list": key, **item})
        if kind == "run" and os.path.exists(f"{folder}/agents.jsonl"):
            with open(f"{folder}/agents.jsonl", encoding="utf-8") as lines:
                results = [
                    e["result"]
                    for e in map(json.loads, lines)
                    if e["agent"] == "implementer" and isinstance(e.get("result"), dict)
                ]
            if results:
                first_texts = {d["text"] for d in results[0].get("decisions") or []}
                for d in results[-1].get("decisions") or []:
                    decisions.append({"issue": number, "from_fix": d["text"] not in first_texts, **d})
    for key, items in found.items():
        with open(os.path.join(out, f"{key}.json"), "w", encoding="utf-8") as f:
            json.dump(items, f, indent=1)
    with open(os.path.join(out, "final_decisions.json"), "w", encoding="utf-8") as f:
        json.dump(decisions, f, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:5])
