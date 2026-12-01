#!/usr/bin/env bash
# Runs the tests that call Claude in an SFE, with this checkout mounted at /factory. They need the
# image, which tools/build-sfe.sh builds.
#
#   bash tools/test-in-sfe.sh [pytest arguments]
#
# With no arguments it runs every test marked claude. run-sfe.sh says where the tokens come from.
# Set FACTORY_TEST_MODEL to run the roles in the tests of a whole run on that model, such as
# claude-haiku-5-5, in place of Opus. Set FACTORY_CONTAINER_TESTS to 1 to run the container tests,
# which need an SFE built from the change, in place of skipping them. They carry no marker, so
# `bash tools/test-in-sfe.sh /factory/src` runs them, with every other test not marked claude.
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
if (($# == 0)); then
  set -- -m claude /factory/src
fi
# No cache, since /factory is read-only.
exec bash "$repo_root/tools/run-sfe.sh" --factory "$repo_root" --env FACTORY_TEST_MODEL \
  --env FACTORY_CONTAINER_TESTS \
  --entrypoint /opt/sfe/venv/bin/pytest \
  -p no:cacheprovider --rootdir /factory "$@"
