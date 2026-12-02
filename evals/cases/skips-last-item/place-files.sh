#!/usr/bin/env bash
# Builds the repo the reviewer reviews: main has the shop before the change, and the branch
# cart-total has the change, in one commit.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
git add -A
git commit -q -m "Start the shop's checkout code"
git checkout -q -b cart-total
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Add the cart's total"
