#!/usr/bin/env bash
# Builds the repo the plan reviewer reviews a blueprint in: main has the shelf app, the PR's head
# branch blueprint-overdue-reminders has the draft blueprint in one commit, and is left checked
# out, with the planner's finished blueprint and its change to the functional spec in the working
# tree, not committed.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the shelf app"
git checkout -q -b blueprint-overdue-reminders
cp -R "$here/files/draft/." .
git add -A
git commit -q -m "Draft the overdue reminders blueprint"
cp -R "$here/files/planner/." .
