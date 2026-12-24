#!/usr/bin/env bash
# The Claude Code command the Agent SDK runs for each role, as its cli_path. It starts the Claude
# Code that FACTORY_CLAUDE_CODE names, as the role user that FACTORY_ROLE_USER names, through
# as-role.sh, with the arguments the SDK gives it.
#
# Besides the few variables every command run through as-role.sh gets, Claude Code gets only those of
# this script's environment whose names start with CLAUDE_, such as its token and the Agent SDK's
# settings for it, so it gets no GitHub token (AD-7).
set -euo pipefail

names="$(compgen -e | grep '^CLAUDE_' | paste -sd , -)" || true
exec bash "$(dirname "$0")/as-role.sh" --keep-env "$names" "$FACTORY_ROLE_USER" \
  "$FACTORY_CLAUDE_CODE" "$@"
