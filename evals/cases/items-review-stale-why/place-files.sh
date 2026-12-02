#!/usr/bin/env bash
# Builds the repo the reviewer works in: main from files/base, and the branch booking-limits from
# files/change.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
source "$here/../../add-claude-md.sh" "$@"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Add the functional spec and the booking limit notes"
git checkout -q -b booking-limits
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Add the 8 am start and the admins' booking limit, from the notes"
