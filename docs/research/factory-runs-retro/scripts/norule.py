"""Lists each test function in the repo's Python test files that names no spec ID or bug.

Usage, from the repo root: python3 norule.py <git ref> > norule.json
"""
import re, subprocess, json, collections, sys
REPO = "."
REF = sys.argv[1]
def git(*a): return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True).stdout
RULE = re.compile(r"#\s*(?:(?:FR|TR|TD|CS|AD)-\d+|Bug:)")
TESTDEF = re.compile(r"^(\s*)(?:async\s+)?def\s+(test_\w+)")
files = [f for f in git("ls-tree", "-r", "--name-only", REF).split() if re.search(r"(^|/)test_[^/]+\.py$", f) and not f.startswith("evals/cases/")]
total = 0; norule = []; perfile = collections.Counter()
for f in files:
    src = git("show", f"{REF}:{f}").splitlines()
    for i, l in enumerate(src):
        m = TESTDEF.match(l)
        if not m or len(m.group(1)) > 4: continue
        # skip test text inside strings (indented > 4 inside f-strings is caught above mostly)
        ind = len(m.group(1)); body = []
        for x in src[i+1:]:
            if x.strip() and (len(x) - len(x.lstrip())) <= ind and not x.lstrip().startswith((")", "]", "}", "#", '"""')): break
            body.append(x)
        total += 1
        if not any(RULE.search(x) for x in body):
            norule.append((f, m.group(2))); perfile[f] += 1
json.dump(norule, sys.stdout, indent=1)
