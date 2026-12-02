#!/usr/bin/env bash
# Builds the repo the reviewer reviews in its second round: main has the booking app before the
# work, and the branch free-rooms has the acceptance test, the implementer's first round of work,
# and its answer to the first round's findings, in three commits.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the booking app"
git checkout -q -b free-rooms
cp -R "$here/files/acceptance/." .
git add -A
git commit -q -m "Add the acceptance test"
cp -R "$here/files/round-1/." .
git add -A
git commit -q -m "Add the book_room and free_rooms tools"
cp -R "$here/files/round-2/." .
git add -A
git commit -q -m "Count a booking that ends inside the slot"
