"""Write an issue, its parent and the parent's sub-issues as they read at a cutoff time."""
import json, subprocess, sys
from datetime import datetime, timedelta

n, commit_time, out = int(sys.argv[1]), sys.argv[2], sys.argv[3]
cutoff = datetime.fromisoformat(commit_time) + timedelta(minutes=5)

Q = """query($n:Int!){repository(owner:"nimbusscale-org",name:"software-factory"){issue(number:$n){
number title createdAt body parent{number} subIssues(first:50){nodes{number}}
userContentEdits(first:100){nodes{editedAt diff}}}}}"""

def fetch(num):
    r = subprocess.run(["gh","api","graphql","-f",f"query={Q}","-F",f"n={num}"],capture_output=True,text=True,check=True)
    return json.loads(r.stdout)["data"]["repository"]["issue"]

def at_cutoff(issue):
    if datetime.fromisoformat(issue["createdAt"]) > cutoff:
        return None
    edits = [e for e in issue["userContentEdits"]["nodes"] if e["diff"] is not None]
    if not edits:
        return issue["body"]
    before = [e for e in edits if datetime.fromisoformat(e["editedAt"]) <= cutoff]
    return max(before, key=lambda e: e["editedAt"])["diff"] if before else None

me = fetch(n)
parent = fetch(me["parent"]["number"]) if me["parent"] else None
family = [me] + ([parent] if parent else [])
if parent:
    family += [fetch(s["number"]) for s in parent["subIssues"]["nodes"] if s["number"] != n]
parts = []
for i, issue in enumerate(family):
    body = at_cutoff(issue)
    if body is None:
        continue
    role = "your issue" if i == 0 else "its parent" if i == 1 else "a sub-issue of the parent"
    parts.append(f'<issue number="{issue["number"]}" role="{role}">\n# {issue["title"]}\n\n{body}\n</issue>')
    print(f'#{issue["number"]} ({role}): {len(body)} chars', file=sys.stderr)
open(out, "w").write("\n\n".join(parts) + "\n")
