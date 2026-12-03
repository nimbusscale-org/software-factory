#!/usr/bin/env bash
# Builds the repo the fact checker checks: main has the notes tool before the change, and the
# branch summaries has the change, in one commit.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the notes tool"
git checkout -q -b summaries
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Add note summaries, retire the tags blueprint, and explain the build target"
