#!/usr/bin/env bash
# Builds the repo the reviewer reviews: main has the booking app before the change, and the branch
# booking-tools has the change, in one commit.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the booking app"
git checkout -q -b booking-tools
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Add the booking and schedule tools, and record who cancelled"
