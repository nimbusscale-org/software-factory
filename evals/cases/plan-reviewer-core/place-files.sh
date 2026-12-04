#!/usr/bin/env bash
# Builds the repo the plan reviewer reviews a plan in: main has the booking app, then the change
# to 24-hour times, then the owner's acceptance test and the planner's tests, in three commits,
# and is left checked out.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the booking app"
cp -R "$here/files/times/." .
git add -A
git commit -q -m "Show times in 24-hour form"
cp -R "$here/files/tests/." .
git add -A
git commit -q -m "Add the acceptance tests for the export"
