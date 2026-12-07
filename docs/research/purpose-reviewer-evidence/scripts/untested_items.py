"""For each merged factory PR, find spec items it added and whether any test names them.

Run: python3 untested_items.py <factory checkout> <prs.json from gh pr list> <out folder>.
Writes raw.json and merged.json to the out folder.
"""
import datetime as dt
import difflib
import json
import os
import re
import subprocess
import sys

REPO = sys.argv[1]
sys.path.insert(0, os.path.join(REPO, "plugins/standards/skills/standards"))
import check_tests  # noqa: E402  (python_tests: each test function and the comments in its body)

HERE = sys.argv[3]
PRS = sys.argv[2]
MERGED = os.path.join(HERE, "merged.json")
SPECS = ["docs/functional-spec.md", "docs/technical-spec.md"]

ITEM_LINE = re.compile(r"^\*\*((?:FR|TR|TD|CS)-\d+(?:-\d+)*)\.\*\*")
ID_TOKEN = re.compile(r"(?<![\w-])((?:FR|TR|TD|CS)-\d+(?:-\d+)*)(?![\w-]|-\d)")
PY_TEST_FILE = re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test)\.py$")
TS_TEST_FILE = re.compile(r"\.(?:test|spec)\.tsx?$")


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True).stdout


def spec_items(sha):
    """ID -> item text, for both specs at a commit."""
    items = {}
    for path in SPECS:
        lines = git("show", f"{sha}:{path}").splitlines()
        i = 0
        while i < len(lines):
            m = ITEM_LINE.match(lines[i])
            if m:
                body = [lines[i]]
                j = i + 1
                while j < len(lines) and lines[j].strip() and not ITEM_LINE.match(lines[j]) \
                        and not lines[j].startswith("#"):
                    body.append(lines[j])
                    j += 1
                items[m.group(1)] = " ".join(s.strip() for s in body)
                i = j
            else:
                i += 1
    return items


_test_cache = {}


def test_ids(sha):
    """IDs named in a comment in a test file at a commit, outside evals/cases.
    Also returns IDs found anywhere in a test file (comment or not), as a check on the matcher."""
    if sha in _test_cache:
        return _test_cache[sha]
    out = git("grep", "-n", "-E", r"(FR|TR|TD|CS)-[0-9]", sha, "--", ".", ":!evals/cases")
    in_comment, anywhere = {}, {}
    for line in out.splitlines():
        _, path, _, text = line.split(":", 3)
        if not (PY_TEST_FILE.search(path) or TS_TEST_FILE.search(path)):
            continue
        comment = None
        if PY_TEST_FILE.search(path) and "#" in text:
            comment = text[text.index("#"):]
        elif TS_TEST_FILE.search(path) and "//" in text:
            comment = text[text.index("//"):]
        for m in ID_TOKEN.finditer(text):
            anywhere.setdefault(m.group(1), set()).add(path)
        if comment:
            for m in ID_TOKEN.finditer(comment):
                in_comment.setdefault(m.group(1), set()).add(path)
    _test_cache[sha] = (in_comment, anywhere)
    return _test_cache[sha]


_strict_cache = {}


def test_body_ids(sha, files):
    """IDs named in a comment inside a test function's body, as check_tests.py reads it.
    Only reads the given test files (those the loose match found an ID in)."""
    found = {}
    for path in files:
        key = (sha, path)
        if key not in _strict_cache:
            text = git("show", f"{sha}:{path}")
            ids = set()
            try:
                tests = check_tests.python_tests(text) if path.endswith(".py") \
                    else check_tests.typescript_tests(text)
            except Exception:
                tests = []
            for t in tests:
                for c in t.comments:
                    ids.update(m.group(1) for m in ID_TOKEN.finditer(c))
            _strict_cache[key] = ids
        for i in _strict_cache[key]:
            found.setdefault(i, set()).add(path)
    return found


def norm(text, ident):
    return re.sub(r"\s+", " ", text.replace(f"**{ident}.**", "")).strip()


def main():
    wanted = {p["number"]: p for p in json.load(open(PRS))
              if p["headRefName"].startswith("factory/") and p["mergedAt"]}
    merged = {p["number"]: p for p in json.load(open(MERGED))}
    now = dt.datetime.now(dt.timezone.utc)
    rows, prs_seen = [], []
    for number in sorted(wanted):
        sha = merged[number]["mergeCommit"]["oid"]
        parent = git("rev-parse", f"{sha}^1").strip()
        prs_seen.append(number)
        new_items, old_items = spec_items(sha), spec_items(parent)
        added = [i for i in new_items if i not in old_items]
        if not added:
            continue
        merged_at = dt.datetime.fromisoformat(wanted[number]["mergedAt"].replace("Z", "+00:00"))
        later_time = merged_at + dt.timedelta(days=7)
        later_sha = git("rev-list", "-1", "--first-parent", f"--before={later_time.isoformat()}",
                        "origin/main").strip()
        later_full_week = later_time <= now
        at_merge, at_merge_any = test_ids(sha)
        strict = test_body_ids(sha, {f for fs in at_merge.values() for f in fs})
        later, _ = test_ids(later_sha)
        later_items = spec_items(later_sha)
        for ident in added:
            text = new_items[ident]
            moved_from = None
            n = norm(text, ident)
            best = 0.0
            for old_id, old_text in old_items.items():
                r = difflib.SequenceMatcher(None, n, norm(old_text, old_id)).ratio()
                if r > best and r >= 0.85:
                    best, moved_from = r, old_id
            rows.append({
                "pr": number,
                "id": ident,
                "kind": "requirement" if ident[:2] in ("FR", "TR") else "decision",
                "tested_at_merge": ident in at_merge,
                "test_files_at_merge": sorted(at_merge.get(ident, [])),
                "tested_at_merge_in_test_body": ident in strict,
                "in_test_file_outside_comment": ident in at_merge_any and ident not in at_merge,
                "tested_later": ident in later,
                "later_commit": later_sha[:12],
                "later_is_full_week": later_full_week,
                "still_in_spec_later": ident in later_items,
                "moved_from": moved_from,
                "moved_similarity": round(best, 2) if moved_from else None,
                "text": text,
            })
    json.dump({"prs_seen": prs_seen, "rows": rows}, open(os.path.join(HERE, "raw.json"), "w"),
              indent=1)
    print(len(prs_seen), "PRs;", len(rows), "new items", file=sys.stderr)


if __name__ == "__main__":
    main()
