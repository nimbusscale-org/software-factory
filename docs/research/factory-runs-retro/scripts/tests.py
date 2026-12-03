"""Counts the tests each run's PR added, the acceptance tests apart, and the ones naming no rule.

Usage, from the repo root, with gh signed in: python3 tests.py > tests.json
The issue-to-PR map below is the runs this study covered.
"""
import json, re, subprocess, sys
REPO = "."
def git(*a): return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True).stdout
def gh(*a): return subprocess.run(["gh", *a], capture_output=True, text=True, cwd=REPO).stdout
PRS = {"285":286,"204":291,"281":292,"283":293,"299":308,"300":309,"305":307,"301":312,"302":315,"303":314,"304":316,"318":322,"319":321,"323":327,"326":328,"331":None}
RULE = re.compile(r"#\s*(?:(?:FR|TR|TD|CS|AD)-\d+|Bug:)")
TESTDEF = re.compile(r"^(\s*)(?:async\s+)?def\s+(test_\w+)")
out = []
for issue, pr in PRS.items():
    if pr is None:
        pr = json.loads(gh("pr", "list", "--state", "all", "--search", f"Closes #{issue}", "--json", "number", "-q", ".")) or []
        pr = pr[0]["number"] if pr else None
        if not pr: continue
    info = json.loads(gh("pr", "view", str(pr), "--json", "mergeCommit,commits"))
    mc = info["mergeCommit"]["oid"] if info.get("mergeCommit") else None
    if not mc: print(issue, "not merged"); continue
    acc = [c["oid"] for c in info["commits"] if c["messageHeadline"].startswith("Add the acceptance tests")]
    acc_files = set(json.loads(gh("api", f"repos/nimbusscale-org/software-factory/commits/{acc[0]}", "-q", "[.files[].filename]"))) if acc else set()
    base = mc + "^1"
    files = [f for f in git("diff", "--name-only", base, mc).split()]
    stats = dict(issue=issue, pr=pr, acc_files=len(acc_files), acc_tests=0, impl_tests=0, impl_tests_no_rule=[], impl_test_files=set(), deleted_tests=0, code_add=0)
    for f in files:
        is_test = re.search(r"(^|/)(test_[^/]+|conftest)\.py$", f)
        d = git("diff", "-U0", base, mc, "--", f)
        added = [l[1:] for l in d.splitlines() if l.startswith("+") and not l.startswith("+++")]
        removed = [l[1:] for l in d.splitlines() if l.startswith("-") and not l.startswith("---")]
        if not is_test:
            if f.endswith(".py"): stats["code_add"] += len(added)
            continue
        new_defs = [m.group(2) for l in added if (m := TESTDEF.match(l))]
        old_defs = [m.group(2) for l in removed if (m := TESTDEF.match(l))]
        new_only = [n for n in new_defs if n not in old_defs]
        stats["deleted_tests"] += len([n for n in old_defs if n not in new_defs])
        if f in acc_files:
            stats["acc_tests"] += len(new_only); continue
        if not new_only: continue
        stats["impl_test_files"].add(f)
        src = git("show", f"{mc}:{f}").splitlines()
        for name in new_only:
            stats["impl_tests"] += 1
            idx = next((i for i, l in enumerate(src) if TESTDEF.match(l) and TESTDEF.match(l).group(2) == name), None)
            if idx is None: continue
            ind = len(TESTDEF.match(src[idx]).group(1)); body = []
            for l in src[idx+1:]:
                if l.strip() and (len(l) - len(l.lstrip())) <= ind and not l.lstrip().startswith((")", "#")): break
                body.append(l)
            if not any(RULE.search(l) for l in body): stats["impl_tests_no_rule"].append(f"{f.split('/')[-1]}::{name}")
    stats["impl_test_files"] = len(stats["impl_test_files"])
    out.append(stats)
json.dump(out, sys.stdout, indent=1)
