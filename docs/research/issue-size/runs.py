"""Lists each factory run that opened a PR, with its issue's size, its cost, its time, the context
its implementer used and what its reviewers found.

Usage: python3 runs.py <runs folder> <Claude Code projects folder> > runs.csv

Reads each run folder, and the transcripts of the run supervisors and the acceptance test writers.
Asks GitHub for each run's PR through `gh`, which has to be signed in.
"""

import csv
import datetime
import glob
import json
import os
import re
import subprocess
import sys

MODEL = "claude-opus-5-6"
# Dollars for a million tokens, worked out from the costs in agents.jsonl.
INPUT, OUTPUT, CACHE_READ, CACHE_WRITE_5M, CACHE_WRITE_1H = 4, 20, 0.2, 5, 8
RUN_FOLDER = re.compile(r"(\d{8}T\d{6}Z)-nimbusscale-org-(software-factory|dust-law)-(\d+)$")
SPEC_ID = re.compile(r"\b(?:FR|TR|TD|AD|CS)-\d+(?:-\d+)?")
COLUMNS = [
    "run", "repo", "issue", "words", "why_words", "design_words", "do_words", "criteria_words",
    "do_steps", "spec_items", "files", "lines_added", "first_start_replies",
    "context_after_first_start", "highest_context", "compacted", "first_start_cost", "run_cost",
    "supervisor_cost", "test_writer_cost", "important_findings", "answers_accepted",
    "answers_rejected", "minutes_to_pr", "minutes_to_merge", "pr", "pr_state",
]


def lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def time(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def section_words(body, name):
    found = re.search(rf"^## {name}\s*\n(.*?)(?=^## |\Z)", body, re.S | re.M | re.I)
    return len(found.group(1).split()) if found else 0


def issue_columns(body):
    do = re.search(r"^## Do\s*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    return {
        "words": len(body.split()),
        "why_words": section_words(body, "Why"),
        "design_words": section_words(body, "Design"),
        "do_words": section_words(body, "Do"),
        "criteria_words": section_words(body, "Acceptance criteria"),
        "do_steps": len(re.findall(r"^\d+\.", do.group(1), re.M)) if do else 0,
        "spec_items": len(set(SPEC_ID.findall(body))),
    }


def replies_usage(transcript):
    """The token use of each reply, in order. A reply can take several lines."""
    usage = {}
    for entry in transcript:
        if entry.get("type") == "assistant" and entry["message"].get("usage"):
            usage[entry["message"]["id"]] = entry["message"]["usage"]
    return list(usage.values())


def context(usage):
    return sum(usage.get(key) or 0 for key in (
        "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def context_columns(folder, first_start):
    found = glob.glob(f"{folder}/transcripts/*/{first_start['session_id']}.jsonl")
    transcript = lines(found[0]) if found else []
    contexts = [context(usage) for usage in replies_usage(transcript)]
    return {
        "context_after_first_start": max(contexts[:first_start["replies"]], default=""),
        "highest_context": max(contexts, default=""),
        "compacted": any(entry.get("subtype") == "compact_boundary" for entry in transcript),
    }


def finding_columns(reviews):
    marks = [finding.get("mark") for review in reviews if review.get("reviewer")
             for finding in review["result"].get("findings", [])]
    verdicts = [verdict["accepted"] for review in reviews
                if review.get("checker") == "fix validator"
                for verdict in review["result"].get("verdicts", [])]
    return {"important_findings": marks.count("important"),
            "answers_accepted": verdicts.count(True), "answers_rejected": verdicts.count(False)}


def subagent_costs(projects):
    """The cost of each run supervisor and acceptance test writer, by its kind, repo and issue."""
    costs = {}
    for meta in glob.glob(f"{projects}/*/*/subagents/*.meta.json"):
        with open(meta, encoding="utf-8") as file:
            about = json.load(file)
        kind = about["agentType"].split(":")[-1]
        issue = re.search(r"\d+", about.get("description") or "")
        if kind not in ("run-supervisor", "acceptance-test-writer") or not issue:
            continue
        dust_law = "dust-law" in meta or "Dust Law" in about["description"]
        total = 0
        for use in replies_usage(lines(meta.replace(".meta.json", ".jsonl"))):
            written = use.get("cache_creation_input_tokens") or 0
            hour = (use.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
            total += (use.get("input_tokens", 0) * INPUT + use.get("output_tokens", 0) * OUTPUT
                      + (use.get("cache_read_input_tokens") or 0) * CACHE_READ
                      + (written - hour) * CACHE_WRITE_5M + hour * CACHE_WRITE_1H) / 1e6
        key = (kind, "dust-law" if dust_law else "software-factory", issue.group())
        costs[key] = costs.get(key, 0) + total
    return costs


def pr_columns(repo, number, started):
    out = subprocess.run(
        ["gh", "pr", "view", number, "-R", f"nimbusscale-org/{repo}", "--json",
         "additions,changedFiles,createdAt,mergedAt,state"],
        capture_output=True, text=True, check=True).stdout
    pr = json.loads(out)
    minutes = {name: round((time(pr[key]) - started).total_seconds() / 60) if pr[key] else ""
               for name, key in (("minutes_to_pr", "createdAt"), ("minutes_to_merge", "mergedAt"))}
    return {"pr": number, "pr_state": pr["state"], "files": pr["changedFiles"],
            "lines_added": pr["additions"], **minutes}


def main(runs, projects):
    out = csv.DictWriter(sys.stdout, COLUMNS, lineterminator="\n")
    out.writeheader()
    costs = subagent_costs(projects)
    for folder in sorted(glob.glob(f"{runs}/*")):
        name = RUN_FOLDER.search(os.path.basename(folder))
        agents = lines(f"{folder}/agents.jsonl")
        starts = [agent for agent in agents if agent["agent"] == "implementer"]
        end = f"{folder}/run-end.json"
        if not name or not starts or MODEL not in (starts[0]["models"] or {}):
            continue
        if not os.path.exists(end):
            continue
        with open(end, encoding="utf-8") as file:
            pull_request = json.load(file)["pull_request"]
        if not pull_request:
            continue
        started, repo, issue = name.groups()
        admission = next(job for job in lines(f"{folder}/jobs.jsonl")
                         if job.get("kind") == "admission" and job["line"] == "finish")
        # A session's last line has its total cost.
        sessions = {agent["session_id"]: agent["cost_usd"] or 0 for agent in agents}
        out.writerow({
            "run": os.path.basename(folder), "repo": repo, "issue": issue,
            **issue_columns(admission["handed_back"]["issue"]["body"]),
            **context_columns(folder, starts[0]),
            **finding_columns(lines(f"{folder}/reviews.jsonl")),
            **pr_columns(repo, pull_request.split("/")[-1], time(
                datetime.datetime.strptime(started, "%Y%m%dT%H%M%SZ").isoformat() + "Z")),
            "first_start_replies": starts[0]["replies"],
            "first_start_cost": round(starts[0]["cost_usd"], 2),
            "run_cost": round(sum(sessions.values()), 2),
            "supervisor_cost": round(costs.get(("run-supervisor", repo, issue), 0), 2),
            "test_writer_cost": round(costs.get(("acceptance-test-writer", repo, issue), 0), 2),
        })


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
