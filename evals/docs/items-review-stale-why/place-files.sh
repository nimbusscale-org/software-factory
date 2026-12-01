#!/usr/bin/env bash
# Builds the repo the reviewer works in: main has the spec and the booking limit notes, and the
# branch booking-limits has the change, which widens FR-4 and FR-5 and leaves their Whys as they
# were.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
# A CLAUDE.md that says to load the doc standards.
source "$here/../add-claude-md.sh"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Add the functional spec and the booking limit notes"
git checkout -q -b booking-limits
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Add the 8 am start and the admins' booking limit, from the notes"
