"""Lists the implementer's turns in each run folder, with the size of its issue and PR.

Usage: python3 turns.py <runs folder> > runs.csv

Reads each run folder's agents.jsonl, run.json and transcripts, and asks GitHub through
`gh` for the run's issue and for the first commit on the run's PR, which is the
implementer's first round.
"""

import csv
import glob
import json
import os
import re
import subprocess
import sys

COLUMNS = [
    "run_folder", "repo", "issue", "starts", "first_start_turns", "resume_turns",
    "first_start_ended", "calls_before_first_edit", "check_runs", "pr", "pr_first_commit_files",
    "pr_first_commit_additions", "pr_first_commit_deletions", "issue_body_chars",
    "issue_body_words", "issue_do_steps", "issue_spec_items",
]
WRITES = re.compile(r"write_text|cat >|sed -i|tee ")
SPEC_ID = re.compile(r"\b(?:FR|TR|TD|AD|CS)-\d+")


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False).stdout


def transcript_stats(path: str) -> tuple[int | None, int]:
    calls = 0
    first_edit = None
    checks = 0
    with open(path, encoding="utf-8") as lines:
        for line in lines:
            entry = json.loads(line)
            if entry.get("type") != "assistant":
                continue
            for block in entry["message"].get("content", []):
                if block.get("type") != "tool_use":
                    continue
                calls += 1
                command = block["input"].get("command", "")
                edits = block["name"] in ("Edit", "Write") or WRITES.search(command)
                if edits and first_edit is None:
                    first_edit = calls
                if "check-code" in command or "make check" in command:
                    checks += 1
    return first_edit, checks


def issue_stats(repo: str, issue: str) -> tuple[int, int, int, int]:
    body = gh("issue", "view", issue, "--repo", repo, "--json", "body", "-q", ".body")
    do = re.search(r"^## Do\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    steps = len(re.findall(r"^\d+\.", do.group(1), re.M)) if do else 0
    return len(body), len(body.split()), steps, len(set(SPEC_ID.findall(body)))


def pr_stats(repo: str, branch: str) -> tuple[str, int | str, int | str, int | str]:
    found = gh("pr", "list", "--repo", repo, "--state", "all", "--head", branch, "--json",
               "number,commits", "-q", ".[0] | \"\\(.number) \\(.commits[0].oid)\"").split()
    if len(found) != 2 or found[0] == "null":
        return "", "", "", ""
    number, sha = found
    files = json.loads(gh("api", f"repos/{repo}/commits/{sha}", "-q", ".files") or "[]")
    return (number, len(files), sum(f["additions"] for f in files),
            sum(f["deletions"] for f in files))


def main(runs: str) -> None:
    out = csv.writer(sys.stdout)
    out.writerow(COLUMNS)
    for folder in sorted(glob.glob(os.path.join(runs, "*"))):
        agent_list = os.path.join(folder, "agents.jsonl")
        if not os.path.exists(agent_list):
            continue
        with open(agent_list, encoding="utf-8") as lines:
            starts = [e for e in map(json.loads, lines) if e["agent"] == "implementer"]
        if not starts:
            continue
        with open(os.path.join(folder, "run.json"), encoding="utf-8") as run_file:
            repo, issue = json.load(run_file)["arguments"][:2]
        first = starts[0]
        paths = glob.glob(f"{folder}/transcripts/**/{first['session_id']}.jsonl", recursive=True)
        first_edit, checks = transcript_stats(paths[0]) if paths else (None, 0)
        branch = ""
        for name in os.listdir(os.path.join(folder, "transcripts")):
            match = re.search(r"factory-issue-(\d+-\d{8}-\d{6})$", name)
            if match:
                branch = f"factory/issue-{match.group(1)}"
        out.writerow([
            os.path.basename(folder), repo, issue, len(starts), first["turns"],
            " ".join(str(e["turns"]) for e in starts[1:]), first["ended"], first_edit, checks,
            *pr_stats(repo, branch), *issue_stats(repo, issue),
        ])


if __name__ == "__main__":
    main(sys.argv[1])
