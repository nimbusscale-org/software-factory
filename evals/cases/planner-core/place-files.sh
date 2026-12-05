#!/usr/bin/env bash
# Builds the repo the planner finishes a draft blueprint in. main, the PR's base branch, has the
# trips tool, the exchange rate PR #7 added, and the later commit that took it out. The PR's head
# branch, forecast-blueprint, adds the draft blueprint, and is left checked out.
set -eu
files=$(dirname "$0")/files
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$files/start/." .
git add -A
git commit -q -m "Start the trips tool"
cp -R "$files/rates/." .
git add -A
git commit -q -F - <<'EOF'
Show the exchange rate in show (#7)

show prints the rate from US dollars to the city's currency, from frankfurter.app. Each rate is
kept in .trips-cache/rates.json for a day, and show prints the kept rate when the service can't be
reached, so it works offline.
EOF
cp -R "$files/start/." .
cp -R "$files/now/." .
git add -A
git commit -q -F - <<'EOF'
Take out the exchange rate and its cache

The user copies trips.json alone between their computers, so the rate cache went stale on one of
them, and show printed an old rate as if it were today's. TR-2 says the tool writes no file but
trips.json. FR-7 says what show prints when a line from an outside service can't be had, without
a kept answer.
EOF
git checkout -q -b forecast-blueprint
cp -R "$files/draft/." .
git add -A
git commit -q -m "Draft the forecast blueprint"
