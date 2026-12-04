#!/usr/bin/env bash
# Builds the repo the implementer works in: main has the member list before the change, and is
# checked out.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the member list"
