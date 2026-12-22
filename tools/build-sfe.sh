#!/usr/bin/env bash
# Builds the SFE's image from a commit of this repo, and tags it with its factory version and as
# latest. Run it from anywhere in the checkout:
#
#   bash tools/build-sfe.sh [--publish <image>] [<commit>]
#
# The commit is HEAD by default. Building HEAD refuses a checkout with changes not committed, since
# the factory version names a commit and the build leaves the changes out.
#
# --publish pushes the image to a registry under the name <image>, such as ghcr.io/owner/name. It
# keeps the build's cache there too, under the tag build-cache. It needs a login to the registry, and
# a buildx builder that can write a cache to one.
set -euo pipefail

cd "$(dirname "$0")/.."

publish_to=""
if [[ "${1:-}" == --publish ]]; then
  publish_to="${2:?--publish needs the name of an image}"
  shift 2
fi
if (($# > 1)); then
  echo "Usage: bash tools/build-sfe.sh [--publish <image>] [<commit>]" >&2
  exit 1
fi

commit="${1:-HEAD}"
if [[ "$commit" == HEAD && -n "$(git status --porcelain)" ]]; then
  echo "The checkout has changes not committed. Commit them, or try them with run-sfe.sh --factory." >&2
  exit 1
fi

full_commit="$(git rev-parse "$commit^{commit}")"
version="${full_commit:0:12}"

image="${publish_to:-software-factory-sfe}"
build=(docker build)
if [[ -n "$publish_to" ]]; then
  # docker build ignores the builder that docker buildx create --use chose. The build pushes the
  # image itself, since a docker push afterwards could compress a layer from the cache again, and
  # each machine would then download that layer again.
  build=(
    docker buildx build
    --push
    --cache-from "type=registry,ref=$image:build-cache"
    --cache-to "type=registry,ref=$image:build-cache"
  )
fi

# The build gets the commit's files from git, so no file git doesn't track, such as .env, is in it.
git archive --format=tar "$full_commit" \
  | "${build[@]}" \
      --build-arg "FACTORY_VERSION=$version" \
      --tag "$image:$version" \
      --tag "$image:latest" \
      -
echo "Built $image:$version"
