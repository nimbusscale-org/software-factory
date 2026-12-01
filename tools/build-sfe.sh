#!/usr/bin/env bash
# Builds the SFE's image from a commit of this repo, and tags it with its factory version and as
# latest. Run it from anywhere in the checkout:
#
#   bash tools/build-sfe.sh [<commit>]
#
# The commit is HEAD by default. Building HEAD refuses a checkout with changes not committed, since
# the factory version names a commit and the build leaves the changes out.
set -euo pipefail

cd "$(dirname "$0")/.."

commit="${1:-HEAD}"
if [[ "$commit" == HEAD && -n "$(git status --porcelain)" ]]; then
  echo "The checkout has changes not committed. Commit them, or try them with run-sfe.sh --factory." >&2
  exit 1
fi

full_commit="$(git rev-parse "$commit^{commit}")"
version="${full_commit:0:12}"
# The build gets the commit's files from git, so no file git doesn't track, such as .env, is in it.
git archive --format=tar "$full_commit" \
  | docker build \
      --build-arg "FACTORY_VERSION=$version" \
      --build-arg "SFE_UID=$(id -u)" \
      --tag "software-factory-sfe:$version" \
      --tag software-factory-sfe:latest \
      -
echo "Built software-factory-sfe:$version"
