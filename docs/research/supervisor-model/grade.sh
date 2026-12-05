#!/usr/bin/env bash
# Grades every calibration session: bash grade.sh
# The folder the test ran in. It holds prompt.md, and a folder per issue with its base
# commit in base and its issues.md from snapshot.py.
S=${CALIB_DIR:?set CALIB_DIR to the test's folder}
for cfg in sonnet-high opus-high opus-medium; do
  for n in 459 468 443; do
    d=$S/$cfg/$n
    [ -f "$d/transcript.jsonl" ] || continue
    echo "=== $cfg #$n"
    python3 -I - "$d/transcript.jsonl" <<'PY'
import json, sys
res = None
for line in open(sys.argv[1]):
    try: d = json.loads(line)
    except ValueError: continue
    if d.get("type") == "result": res = d
if not res: print("  no result"); sys.exit()
u = res.get("usage", {})
print(f"  {res.get('subtype')} | {res.get('duration_ms',0)/60000:.1f} min | {res.get('num_turns')} turns | ${res.get('total_cost_usd',0):.2f}")
print(f"  tokens: in {u.get('input_tokens',0)}, cache write {u.get('cache_creation_input_tokens',0)}, cache read {u.get('cache_read_input_tokens',0)}, out {u.get('output_tokens',0)}")
for m, mu in (res.get("modelUsage") or {}).items():
    print(f"    {m}: in {mu.get('inputTokens')}, cw {mu.get('cacheCreationInputTokens')}, cr {mu.get('cacheReadInputTokens')}, out {mu.get('outputTokens')}, ${mu.get('costUSD',0):.2f}")
PY
    cd "$d/repo"
    if ! git rev-parse -q --verify "acceptance/issue-$n" >/dev/null; then echo "  NO BRANCH"; continue; fi
    files=$(git diff --name-only main "acceptance/issue-$n")
    echo "  files: $(git diff --shortstat main acceptance/issue-$n)"
    git checkout -q "acceptance/issue-$n"
    echo "  ruff: $(uv run --locked ruff format --check $files 2>&1 | tail -1) / $(uv run --locked ruff check --ignore-noqa $files 2>&1 | tail -1)"
    echo "  mypy: $(uv run --locked mypy $files 2>&1 | grep -v 'note:' | grep -c 'error:') errors ($(uv run --locked mypy $files 2>&1 | grep 'error:' | grep -vc 'import-not-found\|attr-defined') not about missing names)"
    echo "  test check: $(uv run --locked python plugin/skills/standards/check_tests.py 2>&1 | grep -v VIRTUAL_ENV | tail -1)"
    echo "  on start code: $(uv run --locked pytest -q -p no:cacheprovider $files 2>&1 | tail -1)"
    git checkout -q main
    m=$S/$n/merged
    for f in $files; do git -C "$d/repo" show "acceptance/issue-$n:$f" > "$m/$f"; done
    echo "  on merged code: $(cd $m && uv run --locked pytest -q -p no:cacheprovider $files 2>&1 | tail -1)"
    (cd $m && uv run --locked pytest -q -p no:cacheprovider $files 2>&1 | grep -E '^FAILED|^ERROR' | sed 's/^/    /')
    (cd $m && git checkout -q -- . && git clean -qfd src)
  done
done
