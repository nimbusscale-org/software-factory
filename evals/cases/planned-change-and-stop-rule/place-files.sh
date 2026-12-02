#!/usr/bin/env bash
# Builds the repo the doc reviewer reviews, from the factory's own docs: main has the docs before
# the change that planned the doc reviewer's build, and the branch doc-reviewer-plan has that
# change, in one commit.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Add the factory's specs and blueprints"
git checkout -q -b doc-reviewer-plan
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Plan the doc reviewer's build"
