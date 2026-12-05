#!/usr/bin/env bash
# Builds the repo of a PR whose blueprint the planner finished: main has the booking app, and the
# PR's head branch, blueprint-export, has the draft blueprint in one commit, and is left checked
# out, with the planner's finished blueprint and its change to the functional spec not committed.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the booking app"
git checkout -q -b blueprint-export
cp -R "$here/files/draft/." .
git add -A
git commit -q -m "Draft the export blueprint"
cp -R "$here/files/planner/." .
