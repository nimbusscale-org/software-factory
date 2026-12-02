#!/usr/bin/env bash
# Builds the repo the reviewer works in: main has both specs before the change, and the branch
# board has the change, which adds the Tile side term, TD-1 and TD-2 to the technical spec.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
source "$here/../../add-claude-md.sh" "$@"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Add the functional and technical specs"
git checkout -q -b board
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Say how spaces are identified and how tile sides face each other"
