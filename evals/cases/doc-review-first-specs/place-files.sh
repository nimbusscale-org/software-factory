#!/usr/bin/env bash
# Builds the repo the doc reviewer reviews, from a real change to the factory's own docs: main has
# the docs before the change, and the branch issue-70-loop-specs has the change, in one commit,
# which writes the first functional and technical specs.
set -eu
here=$(dirname "$0")
git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.com"
cp -R "$here/files/base/." .
cat > software-factory.toml <<'TOML'
[check_docs]
ignore = ["docs/blueprints/factory-spec-notes.md"]
TOML
git add -A
git commit -q -m "Docs before the first specs"
git checkout -q -b issue-70-loop-specs
cp -R "$here/files/change/." .
git add -A
git commit -q -m "Write the first functional and technical specs, for the implementation loop"
