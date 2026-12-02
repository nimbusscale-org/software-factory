#!/usr/bin/env bash
# Builds the repo the agent works in: main holds the notes tool and its two specs.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
source "$here/../../add-claude-md.sh" "$@"
cp -R "$here/files/." .
git add -A
git commit -q -m "Add the notes tool and its specs"
