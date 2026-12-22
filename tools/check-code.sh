#!/usr/bin/env bash
# Runs every check on the Python code in src/, checks the test check's ignore list, and runs
# the test check on the repo's tests, in order, and stops at the first failure.
# Run it from the repo root: bash tools/check-code.sh
#
# It leaves out the scripts in plugins/standards/, since they follow AD-16, not the code standards.
#
# Claude Code asks the owner before a session merges a PR that changes this file, unless it's a run's
# PR that lists the change (FR-664-1).
set -euo pipefail

cd "$(dirname "$0")/.."

# --locked fails when uv.lock doesn't match pyproject.toml, so the tools are the pinned versions.
run() { uv run --locked "$@"; }

run ruff format --check src

# --ignore-noqa makes every noqa comment do nothing, so no comment can turn off a lint rule.
run ruff check --ignore-noqa src

# mypy can't be told to ignore its type: ignore and mypy: comments, nor the formatter its fmt:
# comments, so this refuses them. It refuses noqa comments too, since they do nothing here and a
# reader would think they do.
if grep -rnE --include='*.py' '#[[:space:]]*(noqa|type:[[:space:]]*ignore|mypy:|fmt:[[:space:]]*(off|skip))' src; then
  echo "A comment above turns off a check. Fix the code instead." >&2
  exit 1
fi

# Ruff has no limit on a file's lines. Blank lines and comment lines don't count.
MAX_FILE_LINES=300
too_long=0
while IFS= read -r -d '' file; do
  lines=$(grep -cvE '^[[:space:]]*(#.*)?$' "$file" || true)
  if ((lines > MAX_FILE_LINES)); then
    echo "$file: $lines lines of code, more than $MAX_FILE_LINES. Split it (CS-2)." >&2
    too_long=1
  fi
done < <(find src -name '*.py' -print0)
((too_long == 0))

run mypy

# The test check script is in this repo, so its own checks run it too. The ignore list is
# checked first, so the test check can't skip this repo's own tests (CS-13).
# Both run with the project's Python, which reads TOML, unlike a python3 older than 3.11.
run python tools/check-tests-ignore.py
run python plugins/standards/skills/standards/check_tests.py

# pytest exits with 5 when it finds no tests, which isn't a failed test.
status=0
run pytest -n auto src || status=$?
if ((status != 0 && status != 5)); then
  exit "$status"
fi
