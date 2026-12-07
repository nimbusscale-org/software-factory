"""Lists, for each merged factory PR, the signals that a problem got past its run.

Usage: python3 signals.py <runs folder> <out file>

A factory PR is one whose branch starts with `factory/`. For each merged one it writes:

- the issues it closes and their run folders under <runs folder>,
- each commit pushed after the PR opened, other than a merge (merges that changed content were
  checked by hand with `git show --cc`),
- each later issue, issue comment or PR that mentions the PR or one of its issues.

The prompt the PRs were then read with is `prompt.md`, next to this folder. Needs `gh` signed in.
"""

import glob
import json
import os
import re
import subprocess
import sys

REPO = "nimbusscale-org/software-factory"


def gh(*args: str) -> object:
    out = subprocess.run(["gh", *args, "-R", REPO], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def main(runs: str, out: str) -> None:
    prs = gh("pr", "list", "--state", "all", "--limit", "1000", "--json",
             "number,title,headRefName,state,createdAt,mergedAt,closingIssuesReferences,body")
    issues = gh("issue", "list", "--state", "all", "--limit", "1000", "--json",
                "number,title,createdAt,body,comments")
    texts = [(i["number"], i["createdAt"], i["body"] or "") for i in issues]
    texts += [(i["number"], c["createdAt"], c["body"]) for i in issues for c in i["comments"]]
    texts += [(p["number"], p["createdAt"], p["body"] or "") for p in prs]

    packets = []
    for p in sorted(prs, key=lambda p: p["number"]):
        if not p["headRefName"].startswith("factory/") or p["state"] != "MERGED":
            continue
        closes = [i["number"] for i in p["closingIssuesReferences"]]
        commits = gh("pr", "view", str(p["number"]), "--json", "commits")["commits"]
        late = [{"sha": c["oid"][:10], "date": c["committedDate"], "headline": c["messageHeadline"]}
                for c in commits
                if c["committedDate"] > p["createdAt"]
                and not c["messageHeadline"].lower().startswith("merge")]
        ids = "|".join(str(n) for n in [p["number"], *closes])
        mention = re.compile(rf"#({ids})\b")
        later = [n for n, when, body in texts
                 if when > p["mergedAt"] and n not in [p["number"], *closes] and mention.search(body)]
        folders = [f for i in closes
                   for f in sorted(glob.glob(os.path.join(runs, f"*-{REPO.replace('/', '-')}-{i}")))
                   if "-review-" not in f and "-plan-" not in f]
        packets.append({"pr": p["number"], "issues": closes, "title": p["title"],
                        "pr_created": p["createdAt"], "merged": p["mergedAt"],
                        "run_folders": folders, "commits_after_pr_opened": late,
                        "later_mentions": sorted(set(later))})
    with open(out, "w") as f:
        json.dump(packets, f, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:])
