#!/usr/bin/env bash
# Builds the repo the fix validator checks: main has the departures board the findings are about,
# and the branch answer has the implementer's answer to them, in one commit.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Add the departures board"
git checkout -q -b answer
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Answer the review's findings"
