#!/usr/bin/env bash
# One calibration session: bash run-one.sh <config> <model> <effort> <issue>
set -uo pipefail
# The folder the test ran in. It holds prompt.md, and a folder per issue with its base
# commit in base and its issues.md from snapshot.py.
S=${CALIB_DIR:?set CALIB_DIR to the test's folder}
cfg=$1 model=$2 effort=$3 n=$4
d="$S/$cfg/$n"
mkdir -p "$d/repo"
base=$(cat "$S/$n/base")
git -C "${FACTORY_REPO:?set FACTORY_REPO to a clone of the factory}" archive "$base" | tar -x -C "$d/repo"
cd "$d/repo"
git init -q -b main && git add -A && git -c user.name=calib -c user.email=calib@example.invalid commit -q -m "main at $base"
uv sync --locked -q
python3 -I - "$S/prompt.md" "$S/$n/issues.md" "$n" > "$d/prompt.md" <<'PY'
import sys
t = open(sys.argv[1]).read().replace("ISSUES_HERE", "\0").replace("ISSUE", sys.argv[3])
print(t.replace("\0", open(sys.argv[2]).read()))
PY
claude -p "$(cat "$d/prompt.md")" \
  --model "$model" --effort "$effort" \
  --permission-mode acceptEdits \
  --allowedTools "Read" "Write" "Edit" "Glob" "Grep" "TodoWrite" "TaskCreate" "TaskUpdate" "TaskList" \
    "Bash(uv run *)" "Bash(git *)" "Bash(ls *)" "Bash(cat *)" "Bash(grep *)" "Bash(find *)" "Bash(sed *)" \
    "Bash(head *)" "Bash(tail *)" "Bash(wc *)" "Bash(python *)" "Bash(python3 *)" "Bash(bash tools/check-code.sh*)" \
  --disallowedTools "Bash(git push*)" "Bash(git remote*)" "Bash(gh *)" "WebFetch" "WebSearch" \
  --output-format stream-json --verbose --no-session-persistence \
  > "$d/transcript.jsonl" 2> "$d/stderr.txt"
echo "$cfg #$n exit $?"
