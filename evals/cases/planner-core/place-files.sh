#!/usr/bin/env bash
# Builds the repo the planner plans in, with main checked out. main has the trips tool, the
# exchange rate PR #7 added, the later commit that took it out, and, as its last commit, the
# owner's acceptance test for FR-12-1.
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
them, and show printed an old rate as if it were today's. TR-2 now says the tool writes no file but
trips.json.
EOF
cp -R "$files/acceptance/." .
git add -A
git commit -q -m "Add the owner's test for the forecast's high and low"
